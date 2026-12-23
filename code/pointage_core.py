# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""
pointage_core.py - Logique métier du pointage (aucune dépendance Windows).

- Stockage JSON dans %APPDATA%\\Kokuri (data.json, config.json)
- Règles de pointage automatique (verrouillage / déverrouillage / fin de session)
- Calculs : temps travaillé, soldes jour / semaine / mois, export CSV
"""
from __future__ import annotations

import copy
import csv
import json
import logging
import os
import shutil
import threading
from datetime import date, datetime, time, timedelta
from pathlib import Path

APP_NAME, OLD_NAMES = "Kokuri", ("Tempo", "Pointage")      # dossier de données actuel, et ses noms d'avant (récent d'abord)
TIME_FMT = "%H:%M:%S"
SLOTS = ("arrivee", "pause", "reprise", "depart")
DAY_TYPES = {"bureau": "Bureau", "cours": "En cours", "formation": "Formation", "conge": "Congé"}
SLOT_CHEERS = {                 # messages de notification par défaut ; {h} = heure (modifiables dans Réglages)
    "arrivee": "Arrivée pointée à {h}. Bonne journée !",
    "pause": "Pause pointée à {h}.",
    "reprise": "Reprise pointée à {h}.",
    "depart": "Départ pointé à {h}. Bonne soirée !",
}
SLOT_LABELS = {
    "arrivee": "Arrivée",
    "pause": "Départ pause midi",
    "reprise": "Reprise",
    "depart": "Départ",
}

DEFAULT_CONFIG = {
    "pause_start": "11:30",      # début de la plage "pause midi"
    "pause_end": "13:30",        # fin de la plage "pause midi"
    "depart_after": "16:30",     # un verrouillage après cette heure = départ
    "weekly_hours": 39,          # base hebdo -> 7h48 / jour sur 5 jours
    "balance_offset_minutes": 0, # solde initial (report d'avant l'utilisation de l'appli)
    "day_start": "08:00",        # journée type (affichage)
    "day_end": "17:00",
    "min_pause_minutes": 10,     # un verrouillage plus court n'est pas une pause
    "extra_pause_minutes": 0,    # verrouillage hors pause midi au moins aussi long = pause déduite (0 = jamais)
    "work_days": [0, 1, 2, 3, 4],  # lundi..vendredi
    "smic_hourly": 12.51,            # SMIC horaire brut en vigueur
    "smic_updated": "2026-01-01",    # date de dernière vérification du SMIC (rappel annuel)
    "pay_percent": 100,              # % du SMIC perçu (ex. apprenti/alternant)
    "monthly_salary": 0,             # salaire brut mensuel de base ; 0 = calcul au SMIC
    "pay_changes": [],               # évolutions prévues : [{"from": "2027-01-01", "salary": 2600}] (ou smic, percent)
    "legal_weekly_hours": 35,        # seuil légal : au-delà = heures majorées
    "overtime_majoration_percent": 25,  # majoration des heures entre le seuil légal et la base contractuelle
    **{"cheer_" + k: v for k, v in SLOT_CHEERS.items()},   # messages de notification
    "accent": "#3b82f6",             # couleur d'accent de l'interface
    "update_check": False,           # mise à jour automatique par Internet (pointage_update), à activer soi-même
}

log = logging.getLogger("pointage")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def app_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".local" / "share")
    p = Path(base) / APP_NAME
    old = next((d for n in OLD_NAMES if (d := Path(base) / n).is_dir()), None)
    if old and not p.exists():
        try:
            old.rename(p)                       # tout le dossier d'un coup : données, réglages, sauvegardes
        except OSError:
            return old                          # dossier occupé : on garde l'ancien, nouvel essai au prochain lancement
    p.mkdir(parents=True, exist_ok=True)
    return p


def session_logon_time():
    """Heure d'ouverture de la session Windows courante (None si indisponible)."""
    try:
        import ctypes
        from ctypes import wintypes as w
        class WTSINFOW(ctypes.Structure):
            _fields_ = [("State", w.DWORD), ("SessionId", w.DWORD)] + \
                [(n, w.DWORD) for n in ("InB", "OutB", "InF", "OutF", "InC", "OutC")] + \
                [("WinStationName", w.WCHAR * 32), ("Domain", w.WCHAR * 17), ("UserName", w.WCHAR * 21),
                 ("ConnectTime", ctypes.c_int64), ("DisconnectTime", ctypes.c_int64),
                 ("LastInputTime", ctypes.c_int64), ("LogonTime", ctypes.c_int64), ("CurrentTime", ctypes.c_int64)]
        buf, n = ctypes.c_void_p(), w.DWORD()
        wts = ctypes.windll.wtsapi32
        wts.WTSQuerySessionInformationW.argtypes = [w.HANDLE, w.DWORD, w.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(w.DWORD)]
        if not wts.WTSQuerySessionInformationW(None, 0xFFFFFFFF, 24, ctypes.byref(buf), ctypes.byref(n)):
            return None
        try:
            t = ctypes.cast(buf, ctypes.POINTER(WTSINFOW)).contents.LogonTime
        finally:
            wts.WTSFreeMemory(buf)
        return datetime.fromtimestamp((t - 116444736000000000) / 1e7) if t else None  # FILETIME -> local
    except Exception:
        return None


def parse_time(text: str) -> time:
    """Accepte '8:05', '08:05:30', '8h05', '8h'."""
    s = text.strip().lower().replace("h", ":")
    parts = [p for p in s.split(":")]
    while parts and parts[-1] == "":
        parts.pop()
    if not 1 <= len(parts) <= 3:
        raise ValueError(f"Heure invalide : {text!r}")
    try:
        return time(*(int(p) for p in parts))
    except ValueError:
        raise ValueError(f"Heure invalide : {text!r}") from None


def parse_date(text: str) -> date:
    s = text.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Date invalide : {text!r}")


def parse_duration_minutes(text: str) -> int:
    """'7:48' / '7h48' / '7.8' -> minutes."""
    s = text.strip().lower().replace("h", ":").replace(",", ".")
    if ":" in s:
        h, _, m = s.partition(":")
        return int(h) * 60 + int(m or 0)
    return round(float(s) * 60)


def parse_signed_minutes(text: str) -> int:
    """'+2:30' / '-1h15' / '0' -> minutes (signé)."""
    s = text.strip()
    neg = s.startswith("-")
    s = s.lstrip("+-").strip()
    m = parse_duration_minutes(s or "0")
    return -m if neg else m


def fmt_signed_minutes(m: int) -> str:
    return ("-" if m < 0 else "+") + f"{abs(m) // 60}:{abs(m) % 60:02d}"


def easter(year: int) -> date:
    """Dimanche de Pâques (algorithme grégorien anonyme)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


def holidays(year: int) -> set[date]:
    """Jours fériés français métropolitains."""
    p = easter(year)
    fixed = [(1, 1), (5, 1), (5, 8), (7, 14), (8, 15), (11, 1), (11, 11), (12, 25)]
    return {date(year, m, d) for m, d in fixed} | {p + timedelta(days=n) for n in (1, 39, 50)}


def _dt(d: date, s: str) -> datetime:
    return datetime.combine(d, datetime.strptime(s, TIME_FMT).time())


def fmt_dur(seconds: float) -> str:
    m = int(abs(seconds)) // 60
    return f"{m // 60}h{m % 60:02d}"


def fmt_hms(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 3600}h{(s % 3600) // 60:02d}m{s % 60:02d}s"


def fmt_signed(seconds: float) -> str:
    return ("+" if seconds >= 0 else "-") + fmt_dur(seconds)


def parse_pauses(text: str) -> list[tuple[time, time]]:
    """'15:02-15:50; 10h-10h20' -> [(time, time), ...] (vide = aucune)."""
    out = []
    for chunk in text.replace(",", ";").split(";"):
        if not chunk.strip():
            continue
        a, sep, b = chunk.partition("-")
        if not sep:
            raise ValueError(f"Pause invalide : {chunk.strip()!r} (format HH:MM-HH:MM)")
        ta, tb = parse_time(a), parse_time(b)
        if ta >= tb:
            raise ValueError(f"Pause invalide : {chunk.strip()!r} (début après la fin)")
        out.append((ta, tb))
    return out


def fmt_pauses(pauses: list) -> str:
    return "; ".join(f"{a[:5]}-{b[:5]}" for a, b in pauses)


def _worked(a, p, r, e, extras=()) -> int:
    """Secondes travaillées à partir des 4 datetimes (None si absent), moins les
    pauses supplémentaires `extras` [(début, fin), ...] qui chevauchent le travail."""
    if p and not r:        # pause en cours (ou reprise oubliée)
        segs = [(a, p)]
    elif p and r:
        segs = [(a, p), (r, e)]
    else:
        segs = [(a, e)]
    total = 0
    for x, y in segs:
        if not (x and y) or y <= x:
            continue
        cut = sum(max(0, (min(y, v) - max(x, u)).total_seconds()) for u, v in extras)
        total += int((y - x).total_seconds() - cut)
    return total


# --------------------------------------------------------------------------- #
# Store
# --------------------------------------------------------------------------- #
class Store:
    def __init__(self, directory: Path | str | None = None):
        self.dir = Path(directory) if directory else app_dir()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.cfg_path = self.dir / "config.json"
        self.data_path = self.dir / "data.json"
        self.seen_path = self.dir / "last_seen.txt"
        self.lock = threading.RLock()
        self.cfg = dict(DEFAULT_CONFIG)
        self.days: dict[str, dict] = {}
        self.locked = False                 # session verrouillée ?
        self.last_lock: datetime | None = None
        self.lock_kind: str | None = None   # "midi" | "depart" | None (pause hors midi éventuelle)
        self.notify = None                  # callback(str) : notification utilisateur (UI)
        self._undo: list[dict] = []         # instantanés avant opérations destructrices
        self._reminded: set = set()         # rappels déjà émis
        self.cur_day: date | None = None
        self._load()

    # ---- persistance ------------------------------------------------------- #
    def _load(self):
        if self.cfg_path.exists():
            try:
                self.cfg.update(json.loads(self.cfg_path.read_text("utf-8-sig")))
            except Exception:
                log.exception("config.json illisible, valeurs par défaut")
        else:
            self.save_config()
        if self.data_path.exists():
            try:
                self.days = json.loads(self.data_path.read_text("utf-8")).get("days", {})
            except Exception:
                bad = self.data_path.with_suffix(".corrupt.json")
                self.data_path.replace(bad)
                log.exception("data.json corrompu, sauvegardé en %s", bad)
                self.days = {}
        self._backup()

    def _backup(self, keep: int = 7):
        """Copie quotidienne de data.json dans backups/ (7 derniers jours conservés)."""
        try:
            if not self.data_path.exists():
                return
            bdir = self.dir / "backups"
            bdir.mkdir(exist_ok=True)
            dst = bdir / f"data-{date.today():%Y-%m-%d}.json"
            if not dst.exists():
                shutil.copy2(self.data_path, dst)
            for old in sorted(bdir.glob("data-*.json"))[:-keep]:
                old.unlink()
        except OSError:
            log.exception("sauvegarde quotidienne impossible")

    def snapshot(self):
        """Mémorise l'état avant une opération destructrice (voir undo)."""
        with self.lock:
            self._undo.append(copy.deepcopy(self.days))
            del self._undo[:-5]

    def undo(self) -> bool:
        with self.lock:
            if not self._undo:
                return False
            self.days = self._undo.pop()
            self._save()
            return True

    def _atomic_write(self, path: Path, text: str):
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)

    def _save(self):
        self._atomic_write(
            self.data_path,
            json.dumps({"days": self.days}, indent=1, ensure_ascii=False, sort_keys=True),
        )

    def save_config(self):
        with self.lock:
            self._atomic_write(self.cfg_path, json.dumps(self.cfg, indent=2))

    def last_seen(self) -> datetime | None:
        try:
            return datetime.fromisoformat(self.seen_path.read_text("utf-8").strip())
        except Exception:
            return None

    # ---- accès aux jours --------------------------------------------------- #
    def _rec(self, d: date, create: bool = False) -> dict | None:
        key = d.isoformat()
        rec = self.days.get(key)
        if rec is None and create:
            rec = {s: None for s in SLOTS}
            rec["src"] = {}
            rec["pauses"] = []              # pauses supplémentaires hors pause midi
            rec["type"] = "bureau"
            self.days[key] = rec
        return rec

    def get(self, d: date) -> dict:
        with self.lock:
            rec = self._rec(d)
            out = {s: (rec or {}).get(s) for s in SLOTS}
            out["src"] = dict((rec or {}).get("src", {}))
            out["type"] = (rec or {}).get("type", "bureau")
            out["pauses"] = [list(x) for x in (rec or {}).get("pauses", [])]
            return out

    def all_days(self) -> list[date]:
        with self.lock:
            return sorted((date.fromisoformat(k) for k in self.days), reverse=True)

    def _cheer(self, slot: str) -> str:
        txt = str(self.cfg.get("cheer_" + slot) or "")
        return txt if txt.count("{") == txt.count("{h}") and txt.count("}") == txt.count("{h}") else SLOT_CHEERS[slot]

    def set_slot(self, d: date, slot: str, when: datetime | None, src: str = "auto"):
        with self.lock:
            rec = self._rec(d, create=True)
            if when is None:
                rec[slot] = None
                rec["src"].pop(slot, None)
            else:
                rec[slot] = when.strftime(TIME_FMT)
                rec["src"][slot] = src
            self._save()
            log.info("%s %s = %s (%s)", d, slot, rec[slot], src)
        if when is not None and d == date.today() and self.notify:   # pas pour les rattrapages de jours passés
            self.notify(self._cheer(slot).format(h=when.strftime("%H:%M")))

    def set_day(self, d: date, values: dict[str, time | None], day_type: str | None = None,
                pauses: list[tuple[time, time]] | None = None):
        """Correction manuelle de tout un jour (pauses=None : pauses supplémentaires inchangées)."""
        with self.lock:
            rec = self._rec(d, create=True)
            if day_type in DAY_TYPES:
                rec["type"] = day_type
            if pauses is not None:
                rec["pauses"] = [[a.strftime(TIME_FMT), b.strftime(TIME_FMT)] for a, b in pauses]
            for slot in SLOTS:
                t = values.get(slot)
                new = t.strftime(TIME_FMT) if t else None
                if new != rec[slot]:
                    rec[slot] = new
                    if new:
                        rec["src"][slot] = "manuel"
                    else:
                        rec["src"].pop(slot, None)
            self._save()
            log.info("%s corrigé manuellement : %s", d, {s: rec[s] for s in SLOTS})

    def day_type(self, d: date) -> str:
        with self.lock:
            return (self._rec(d) or {}).get("type", "bureau")

    def set_type(self, d: date, day_type: str):
        """Statut du jour : bureau / cours / formation (hors stats de présence si != bureau)."""
        with self.lock:
            rec = self._rec(d, create=(day_type != "bureau"))
            if rec is None:
                return
            rec["type"] = day_type
            if day_type == "bureau" and not any(rec[s] for s in SLOTS):
                self.days.pop(d.isoformat(), None)
            self._save()
            log.info("%s statut = %s", d, day_type)

    def set_week_type(self, d: date, day_type: str):
        """Applique le statut aux jours ouvrés de la semaine, sauf ceux déjà pointés au bureau."""
        for x in self.week_days(d):
            if x.weekday() in self.cfg["work_days"] and not self.counted(x) \
                    and not self.is_holiday(x):
                self.set_type(x, day_type)

    def delete_day(self, d: date):
        with self.lock:
            self.snapshot()
            self.days.pop(d.isoformat(), None)
            self._save()

    # ---- helpers règles ---------------------------------------------------- #
    def _t(self, key: str) -> time:
        return parse_time(self.cfg[key])

    def _in_pause_window(self, t: time) -> bool:
        return self._t("pause_start") <= t <= self._t("pause_end")

    def _min_pause(self) -> timedelta:
        return timedelta(minutes=int(self.cfg["min_pause_minutes"]))

    def _latest(self, d: date, rec: dict) -> datetime | None:
        vals = [_dt(d, rec[s]) for s in SLOTS if rec.get(s)]
        return max(vals) if vals else None

    def _roll(self, now: datetime):
        """Changement de jour pendant que l'appli tourne : clôt la veille."""
        today = now.date()
        if self.cur_day is None:
            self.cur_day = today
            return
        if self.cur_day == today:
            return
        prev = self._rec(self.cur_day)
        if prev and prev["arrivee"] and not prev["depart"] and self.last_lock \
                and self.last_lock.date() == self.cur_day:
            latest = self._latest(self.cur_day, prev)
            if latest is None or self.last_lock >= latest:
                self.set_slot(self.cur_day, "depart", self.last_lock, "auto")
        self.cur_day = today

    # ---- événements -------------------------------------------------------- #
    def on_start(self, now: datetime):
        """Lancement de l'appli (= ouverture de session en pratique)."""
        with self.lock:
            self.cur_day = now.date()
            ls = self.last_seen()
            # Coupure brutale la veille (ou avant) : on récupère la dernière heure vue.
            if ls and ls.date() < now.date():
                prev = self._rec(ls.date())
                if prev and prev["arrivee"] and not prev["depart"]:
                    latest = self._latest(ls.date(), prev)
                    if latest is None or ls >= latest:
                        self.set_slot(ls.date(), "depart", ls, "auto")
            self.locked = False
            rec = self._rec(now.date())
            if not rec or not rec["arrivee"]:
                # Lancement tardif (file de démarrage Windows) : arrivée = ouverture de session.
                lt = session_logon_time()
                arr = lt if lt and lt.date() == now.date() and lt < now else now
                self.set_slot(now.date(), "arrivee", arr, "auto")
            elif rec["pause"] and not rec["reprise"]:
                if now - _dt(now.date(), rec["pause"]) >= self._min_pause():
                    self.set_slot(now.date(), "reprise", now, "auto")
                    if rec["depart"] and rec["src"].get("depart") == "auto":
                        self.set_slot(now.date(), "depart", None)
            self.heartbeat(now)

    def on_lock(self, now: datetime):
        with self.lock:
            self._roll(now)
            self.locked = True
            self.last_lock = now
            rec = self._rec(now.date())
            if not rec or not rec["arrivee"]:
                log.info("Verrouillage %s ignoré (pas d'arrivée ce jour)", now)
                return
            t = now.time()
            self.lock_kind = None
            if self._in_pause_window(t):
                self.lock_kind = "midi"
                if not rec["pause"]:
                    self.set_slot(now.date(), "pause", now, "auto")
            elif t >= self._t("depart_after"):
                self.lock_kind = "depart"
                self.set_slot(now.date(), "depart", now, "auto")

    def on_unlock(self, now: datetime):
        with self.lock:
            self._roll(now)
            was_locked, self.locked = self.locked, False
            rec = self._rec(now.date())
            if not rec or not rec["arrivee"]:
                self.set_slot(now.date(), "arrivee", now, "auto")   # 1er déverrouillage du jour
                return
            self._extra_pause(rec, now, was_locked)
            # Une seule pause/jour, mais elle s'étend du 1er verrouillage au dernier
            # déverrouillage tant qu'on reste dans la plage midi (plusieurs allers-retours
            # - ex. toilettes puis vrai déjeuner - comptent comme une seule coupure).
            # Retour de déjeuner tardif (après la plage midi) : la reprise est posée quand même.
            if rec["pause"] and (not rec["reprise"] or self._in_pause_window(now.time())):
                if now - _dt(now.date(), rec["pause"]) >= self._min_pause():
                    self.set_slot(now.date(), "reprise", now, "auto")
                elif not rec["reprise"] and rec["src"].get("pause") == "auto":
                    log.info("Verrouillage trop court, pause annulée")
                    self.set_slot(now.date(), "pause", None)

    def _extra_pause(self, rec: dict, now: datetime, was_locked: bool):
        """Long verrouillage hors pause midi et hors départ : pause supplémentaire déduite."""
        ll = self.last_lock
        if not (was_locked and self.lock_kind is None and ll and ll.date() == now.date()):
            return
        mini = int(self.cfg["extra_pause_minutes"])
        if mini <= 0 or now - ll < timedelta(minutes=mini):
            return
        pair = [ll.strftime(TIME_FMT), now.strftime(TIME_FMT)]
        rec.setdefault("pauses", []).append(pair)
        self._save()
        log.info("Pause supplémentaire %s -> %s", *pair)
        if self.notify:
            self.notify(f"Pause {pair[0][:5]}–{pair[1][:5]} déduite du temps de travail "
                        f"(modifiable via « Corriger »).")

    def on_end_session(self, now: datetime):
        """Fermeture de session / extinction."""
        with self.lock:
            self._roll(now)
            rec = self._rec(now.date())
            if not rec or not rec["arrivee"]:
                return
            if self._in_pause_window(now.time()) and not rec["pause"]:
                self.set_slot(now.date(), "pause", now, "auto")     # extinction pour déjeuner
            else:
                self.set_slot(now.date(), "depart", now, "auto")

    def heartbeat(self, now: datetime):
        with self.lock:
            self._roll(now)
            try:
                self.seen_path.write_text(now.isoformat(timespec="seconds"), "utf-8")
            except OSError:
                pass

    # ---- calculs ----------------------------------------------------------- #
    def day_worked(self, d: date, now: datetime) -> int:
        with self.lock:
            rec = self._rec(d)
            if not rec or not rec["arrivee"]:
                return 0
            a = _dt(d, rec["arrivee"])
            p = _dt(d, rec["pause"]) if rec["pause"] else None
            r = _dt(d, rec["reprise"]) if rec["reprise"] else None
            e = _dt(d, rec["depart"]) if rec["depart"] else None
            if d == now.date():
                manual_end = rec["src"].get("depart") == "manuel"
                if not self.locked and not (e and manual_end):
                    e = now                                   # session ouverte : temps réel
                elif self.locked and e is None and self.last_lock \
                        and self.last_lock.date() == d:
                    e = self.last_lock
            extras = [(_dt(d, u), _dt(d, v)) for u, v in rec.get("pauses", [])]
            return _worked(a, p, r, e, extras)

    def daily_seconds(self) -> int:
        n = max(1, len(self.cfg["work_days"]))
        return int(float(self.cfg["weekly_hours"]) * 3600 / n)       # 39h / 5 = 7h48

    def counted(self, d: date) -> bool:
        """Jour pris en compte dans les stats : pointé ET statut 'bureau'."""
        rec = self._rec(d)
        return bool(rec and rec["arrivee"] and rec.get("type", "bureau") == "bureau")

    def is_holiday(self, d: date) -> bool:
        return d in holidays(d.year)

    def target(self, d: date) -> int:
        if d.weekday() in self.cfg["work_days"] and self.day_type(d) == "bureau" \
                and not self.is_holiday(d):
            return self.daily_seconds()
        return 0

    def balance(self, now: datetime) -> tuple[int, int]:
        """(solde cumulé en direct, solde cumulé avant aujourd'hui) en secondes."""
        today = now.date()
        before = int(self.cfg.get("balance_offset_minutes", 0)) * 60
        with self.lock:
            for k in self.days:
                d = date.fromisoformat(k)
                if d < today and self.counted(d):
                    before += self.day_worked(d, now) - self.target(d)
            live = before
            if self.counted(today):
                live += self.day_worked(today, now) - self.target(today)
        return live, before

    def presence(self, days: list[date]) -> dict[str, int]:
        out = {t: 0 for t in DAY_TYPES}
        with self.lock:
            for d in days:
                t = self.day_type(d)
                if t == "bureau":
                    if self.counted(d):
                        out["bureau"] += 1
                elif d.weekday() in self.cfg["work_days"]:
                    out[t] += 1
        return out

    def period(self, days: list[date], now: datetime) -> tuple[int, int]:
        """(travaillé, objectif) sur les jours qui ont un pointage."""
        worked = target = 0
        with self.lock:
            for d in days:
                if self.counted(d):
                    worked += self.day_worked(d, now)
                    target += self.target(d)
        return worked, target

    def _paid_hours(self, d: date, now: datetime) -> int:
        """Heures à payer pour ce jour : heures réellement pointées si « Bureau »,
        heures contractuelles du jour si « En cours »/« Formation »/« Congé » ou férié
        non pointé (payé pareil, pas de pointage ces jours-là)."""
        typ = self.day_type(d)
        if typ == "bureau" and self.counted(d):
            return self.day_worked(d, now)
        if d.weekday() in self.cfg["work_days"] and (typ != "bureau" or self.is_holiday(d)):
            return self.daily_seconds()      # en cours / formation / congé / férié : payé pareil
        return 0

    def _pay_at(self, day: date) -> tuple[float, float, float]:
        """(SMIC horaire, % perçu, salaire mensuel) ce jour-là : réglages de base, puis évolutions prévues déjà en vigueur."""
        smic, pct, salary = (float(self.cfg.get(k) or 0) for k in ("smic_hourly", "pay_percent", "monthly_salary"))
        for ch in sorted(self.cfg.get("pay_changes") or [], key=lambda c: c["from"]):
            if date.fromisoformat(ch["from"]) <= day:
                smic, pct, salary = ch.get("smic", smic), ch.get("percent", pct), ch.get("salary", salary)
        return float(smic), float(pct), float(salary)

    def hourly_rate(self, day: date | None = None) -> float:
        """Taux horaire brut du jour : % du SMIC, ou salaire mensuel ramené à l'heure s'il est renseigné. Le salaire
        couvre toute la base hebdo : ses heures au-delà du seuil légal comptent avec leur majoration."""
        smic, pct, salary = self._pay_at(day or date.today())
        if salary <= 0:
            return smic * pct / 100
        base, legal = float(self.cfg["weekly_hours"]), float(self.cfg["legal_weekly_hours"])
        paid = min(base, legal) + max(0, base - legal) * (1 + float(self.cfg["overtime_majoration_percent"]) / 100)
        return salary * 12 / 52 / paid if paid > 0 else 0.0

    def earnings(self, days: list[date], now: datetime) -> float:
        """Gain brut (€) sur les jours donnés : hourly_rate(jour) x heures, avec
        majoration des heures hebdo au-delà du seuil légal (35h) jusqu'à la
        base contractuelle (weekly_hours, ex. 39h). Les jours « En cours »/
        « Formation » comptent pour leurs heures contractuelles (payés pareil,
        pas de pointage). Réparti semaine civile par semaine civile (même si
        elle déborde de la période demandée) pour que le seuil soit calculé
        sur le bon total hebdomadaire.
        ponytail: les heures au-delà de weekly_hours sont payées au même taux
        majoré (pas de 2e palier à +50%) — à ajuster si un jour ça s'applique.
        """
        majo = 1 + float(self.cfg["overtime_majoration_percent"]) / 100
        legal_cap = float(self.cfg["legal_weekly_hours"]) * 3600
        contract_cap = float(self.cfg["weekly_hours"]) * 3600
        wanted = set(days)
        weeks = {d - timedelta(days=d.weekday()) for d in wanted}
        total = 0.0
        with self.lock:
            for wk in weeks:
                running = 0.0
                for i in range(7):
                    day = wk + timedelta(days=i)
                    worked = self._paid_hours(day, now)
                    before, running = running, running + worked
                    if day not in wanted:
                        continue
                    base_s = max(0, min(running, legal_cap) - before)
                    majo_s = max(0, min(running, contract_cap) - max(before, legal_cap))
                    over_s = max(0, running - max(before, contract_cap))
                    total += (base_s + (majo_s + over_s) * majo) * self.hourly_rate(day) / 3600
        return total

    def reminders(self, now: datetime) -> list[str]:
        """Rappels à afficher maintenant (chacun une seule fois par jour / par an)."""
        msgs = []
        today = now.date()

        def once(key, msg):
            if key not in self._reminded:
                self._reminded.add(key)
                msgs.append(msg)

        with self.lock:
            rec = self._rec(today)
            if rec and rec["arrivee"] and not self.locked and self.day_type(today) == "bureau":
                tgt = self.target(today)
                if tgt and self.day_worked(today, now) >= tgt:
                    once((today, "goal"), f"Objectif de {fmt_dur(tgt)} atteint pour aujourd'hui.")
                if rec["pause"] and not rec["reprise"] and now.time() >= time(14, 0):
                    once((today, "reprise"), "Reprise non pointée après la pause : "
                                             "pointez-la ou corrigez-la.")
            try:
                upd = date.fromisoformat(str(self.cfg.get("smic_updated", "")))
            except ValueError:
                upd = date(1970, 1, 1)
            if upd.year < today.year and self._pay_at(today)[2] <= 0:
                once(("smic", today.year), f"Pensez à vérifier le SMIC horaire (dernière mise à jour "
                                           f"{upd:%d/%m/%Y}) dans Paramètres.")
        return msgs

    @staticmethod
    def week_days(d: date) -> list[date]:
        mon = d - timedelta(days=d.weekday())
        return [mon + timedelta(days=i) for i in range(7)]

    @staticmethod
    def month_days(d: date) -> list[date]:
        first = d.replace(day=1)
        nxt = (first + timedelta(days=32)).replace(day=1)
        return [first + timedelta(days=i) for i in range((nxt - first).days)]

    def anomalies(self, d: date, now: datetime) -> list[str]:
        with self.lock:
            rec = self._rec(d)
            if not rec or not rec["arrivee"] or rec.get("type", "bureau") != "bureau":
                return []
            out = []
            ended = bool(rec["depart"]) or d < now.date()
            if rec["pause"] and not rec["reprise"] and ended:
                out.append("reprise manquante")
            if d < now.date() and not rec["depart"]:
                out.append("départ manquant")
            if not rec["pause"] and ended and rec["depart"]:
                span = (_dt(d, rec["depart"]) - _dt(d, rec["arrivee"])).total_seconds()
                if span > 6 * 3600:
                    out.append("pause non pointée")
            return out

    def export_csv(self, path: Path | str, now: datetime | None = None, month: date | None = None):
        """Export CSV (tout l'historique, ou un seul mois si `month`) + ligne de totaux."""
        now = now or datetime.now()
        shown: list[date] = []
        with self.lock, open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Date", "Statut", "Arrivée", "Départ pause", "Reprise", "Départ",
                        "Autres pauses", "Travaillé", "Objectif", "Solde", "Remarques"])
            for d in sorted(self.all_days()):
                if month and (d.year, d.month) != (month.year, month.month):
                    continue
                rec = self.get(d)
                if not rec["arrivee"] and not rec["depart"] and rec["type"] == "bureau":
                    continue
                worked = self.day_worked(d, now)
                tgt = self.target(d)
                counted = self.counted(d)
                shown.append(d)
                w.writerow([d.isoformat(), DAY_TYPES[rec["type"]]]
                           + [(rec[s] or "")[:5] for s in SLOTS]
                           + [fmt_pauses(rec["pauses"]), fmt_dur(worked), fmt_dur(tgt),
                              fmt_signed(worked - tgt) if counted else "",
                              ", ".join(self.anomalies(d, now))])
            wk, tg = self.period(shown, now)
            gain = self.earnings(shown, now)
            w.writerow([])
            w.writerow(["TOTAL", "", "", "", "", "", "", fmt_dur(wk), fmt_dur(tg),
                        fmt_signed(wk - tg), f"Gain brut : {gain:.2f} €".replace(".", ",")])
