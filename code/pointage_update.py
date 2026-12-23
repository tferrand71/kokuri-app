# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""
pointage_update.py - Mise à jour automatique (désactivée par défaut, voir Réglages).

Seul endroit du logiciel qui se connecte à Internet. Une fois par jour au plus, il demande à GitHub la dernière version
publiée ; s'il y en a une nouvelle, il télécharge l'installateur, vérifie son empreinte, l'installe et relance l'appli.
Rien n'est envoyé sur l'utilisateur ni ses pointages.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

VERSION = "2.5"
API = "https://api.github.com/repositories/1507271865/releases/latest"     # dépôt désigné par son numéro : suit un renommage
SITE = "https://github.com/"                                               # seules adresses ouvertes ou téléchargées
ASSET, MAX_SIZE = "Kokuri.msi", 200_000_000

log = logging.getLogger("pointage")
_retry = datetime.min                   # prochain essai possible après un échec


def _key(version: str) -> tuple[int, ...]:
    if not re.fullmatch(r"v?\d+(\.\d+){0,3}", version):
        raise ValueError(f"version inattendue : {version[:40]!r}")
    n = [int(x) for x in version.lstrip("v").split(".")]
    return tuple(n + [0] * (4 - len(n)))


def _open(url: str, timeout: int):
    import urllib.request
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Kokuri"}), timeout=timeout)


def fetch_latest() -> dict:
    """Dernière version publiée : numéro, page, installateur et son empreinte SHA-256 (vides s'ils manquent)."""
    with _open(API, 8) as r:
        rel = json.loads(r.read(1_000_000))
    a = next((a for a in rel["assets"] if a["name"] == ASSET), {})
    return {"version": rel["tag_name"].lstrip("v"), "page": rel["html_url"], "msi": a.get("browser_download_url", ""),
            "sha256": (a.get("digest") or "").removeprefix("sha256:")}


def available(cfg: dict) -> dict | None:
    """Nouvelle version déjà repérée, None s'il n'y en a pas."""
    new = cfg.get("update_latest") or {}
    try:
        ok = cfg.get("update_check") and new["page"].startswith(SITE) and _key(new["version"]) > _key(VERSION)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    return new if ok else None


def check(st, now: datetime, fetch=None) -> None:
    """Cherche la dernière version, au plus une fois par jour et si l'option est active."""
    global _retry
    with st.lock:
        if not st.cfg.get("update_check") or st.cfg.get("update_checked") == now.date().isoformat() or now < _retry:
            return
    _retry = now + timedelta(hours=1)
    try:
        new = (fetch or fetch_latest)()
        _key(new["version"])
    except Exception as ex:             # hors ligne, proxy, réponse inattendue : silence, nouvel essai dans l'heure
        log.warning("Recherche de mise à jour impossible : %s", ex)
        return
    with st.lock:
        st.cfg.update(update_checked=now.date().isoformat(), update_latest=new)
        st.save_config()


def once(st, key: str, value: str) -> bool:
    """Vrai la première fois seulement (retenu dans les réglages)."""
    with st.lock:
        if st.cfg.get(key) == value:
            return False
        st.cfg[key] = value
        st.save_config()
        return True


def safe_moment(st, now: datetime) -> bool:
    """Se relancer maintenant ne change aucun pointage : session ouverte, arrivée pointée, pas de pause en cours."""
    with st.lock:
        rec = st.get(now.date())
        return not st.locked and bool(rec["arrivee"]) and not (rec["pause"] and not rec["reprise"])


def download(new: dict, folder: Path, opener=_open) -> Path:
    """Installateur téléchargé et vérifié. Lève ValueError si l'adresse ou l'empreinte ne va pas."""
    if not new["msi"].startswith(SITE) or not re.fullmatch(r"[0-9a-f]{64}", new["sha256"]):
        raise ValueError("installateur sans adresse ou sans empreinte valable")
    _key(new["version"])                # sert de nom de fichier
    path = folder / f"Kokuri-{new['version']}.msi"
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == new["sha256"]:
        return path
    clean(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with opener(new["msi"], 30) as r:
        data = r.read(MAX_SIZE + 1)
    if hashlib.sha256(data).hexdigest() != new["sha256"]:
        raise ValueError("empreinte différente de celle publiée")
    path.write_bytes(data)
    return path


def clean(folder: Path) -> None:
    shutil.rmtree(folder, ignore_errors=True)


def install(msi: Path, relaunch: str, autostart: bool) -> None:
    """Lance l'installation silencieuse. L'appli doit quitter aussitôt : ses fichiers vont être remplacés. Elle est relancée
    ensuite, même si l'installation échoue (Windows remet alors l'ancienne version)."""
    cmd = (f'ping -n 6 127.0.0.1 >nul & start "" /wait msiexec.exe /i "{msi}" /qn /norestart REBOOT=ReallySuppress '
           f'AUTOSTART="{1 if autostart else ""}" /l* "{msi.with_name("installation.log")}" & start "" {relaunch}')
    subprocess.Popen(f'cmd.exe /d /s /c "{cmd}"', cwd=tempfile.gettempdir(), creationflags=subprocess.CREATE_NO_WINDOW,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
