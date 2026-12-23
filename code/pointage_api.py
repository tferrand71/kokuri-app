# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""
pointage_api.py - Pointage : modèle de vue et actions de l'interface.

Aucune dépendance Tk ni Windows : chaque fonction prend le Store et un dict, et renvoie
un dict. Les erreurs de saisie lèvent ApiError, dont le message est affiché tel quel.
"""
from __future__ import annotations

import re
import tempfile
from datetime import date, datetime, timedelta
import csv
import io
from pathlib import Path

from pointage_core import (DAY_TYPES, SLOTS, Store, fmt_dur, fmt_hms, fmt_pauses,
                           fmt_signed, fmt_signed_minutes, parse_date, parse_pauses,
                           parse_signed_minutes, parse_time)
from pointage_update import VERSION, available

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]

# Identité de l'appli, lue par la fenêtre (pointage_ui.py)
APP_TITLE, APP_ID = "Kokuri", "Pointage"          # nom affiché, identifiant interne (démarrage auto)
THEME = {"bg": "#0f1115", "card": "#171a21", "card2": "#1d212a", "field": "#0c0e12", "line": "#2a2f3a",
         "fg": "#e8eaf0", "muted": "#8b92a5", "good": "#4ade80", "accent": "#3b82f6"}
WORDS = {"punch": "Pointer", "status": "Statut", "edit": "Modifier", "balance": "Solde", "goal": "Objectif"}


# Libellés affichés (les clés et les données restent inchangées, CSV en clair).
SLOT_NAMES = {"arrivee": "Arrivée", "pause": "Pause", "reprise": "Reprise", "depart": "Départ"}


class ApiError(ValueError):
    """Saisie invalide : le message est affiché tel quel à l'utilisateur."""


def _sign(seconds: float) -> int:
    return 1 if seconds >= 0 else -1


def _eur(x: float) -> str:
    return f"{x:,.2f} €".replace(",", " ").replace(".", ",")


def _slots(rec: dict) -> dict:
    return {s: {"label": SLOT_NAMES[s], "value": (rec[s] or "")[:5],
                "manual": bool(rec[s]) and rec["src"].get(s) == "manuel",
                "auto": bool(rec[s]) and rec["src"].get(s) != "manuel"} for s in SLOTS}


def _status(st: Store, rec: dict, typ: str) -> tuple[str, str]:
    if typ != "bureau":
        return typ, DAY_TYPES[typ]
    if not rec["arrivee"]:
        return "attente", "En attente"
    if st.locked and rec["depart"]:
        return "termine", "Terminé"
    if st.locked:
        return "verrouille", "Verrouillé"
    if rec["pause"] and not rec["reprise"]:
        return "pause", "En pause"
    return "poste", "Au travail"


def snapshot(st: Store, now: datetime | None = None) -> dict:
    """Tout ce qu'affiche l'écran « Aujourd'hui »."""
    now = now or datetime.now()
    today = now.date()
    rec = st.get(today)
    typ = rec["type"]
    worked, target = st.day_worked(today, now), st.target(today)
    key, label = _status(st, rec, typ)

    if target > 0:
        diff = worked - target
        if diff < 0:
            eta = ""
            if not st.locked and not (rec["pause"] and not rec["reprise"]):
                eta = f" · fin estimée {(now - timedelta(seconds=diff)):%H:%M}"
            info = {"text": f"{int(100 * worked / target)} % · reste {fmt_dur(diff)}{eta}", "tone": "normal"}
        else:
            info = {"text": f"Objectif atteint · +{fmt_dur(diff)} d'heures sup aujourd'hui", "tone": "over"}
    elif typ != "bureau":
        info = {"text": "Jour hors présence (exclu des statistiques)", "tone": "muted"}
    else:
        info = {"text": "Jour férié" if st.is_holiday(today) else "Jour non ouvré", "tone": "muted"}

    wk = st.week_days(today)
    wk_w, wk_t = st.period(wk, now)
    mo = st.month_days(today)
    mo_w, mo_t = st.period(mo, now)
    live, before = st.balance(now)
    pr = st.presence(mo)
    c = st.cfg
    return {
        "date": today.isoformat(),
        "status": {"key": key, "label": label},
        "day_type": typ,
        "slots": _slots(rec),
        "pauses": fmt_pauses(rec["pauses"]),
        "worked": {"seconds": worked, "text": fmt_hms(worked),
                   "h": worked // 3600, "m": worked % 3600 // 60, "s": worked % 60},
        "target": {"seconds": target, "text": fmt_dur(target) if target else ""},
        "progress": min(100, round(100 * worked / target)) if target > 0 else 0,
        "over": target > 0 and worked > target,
        "info": info,
        "week": {"worked": fmt_dur(wk_w), "target": fmt_dur(sum(st.target(d) for d in wk)),
                 "balance": fmt_signed(wk_w - wk_t), "sign": _sign(wk_w - wk_t)},
        "month": {"name": MOIS[today.month - 1], "worked": fmt_dur(mo_w), "target": fmt_dur(mo_t),
                  "balance": fmt_signed(mo_w - mo_t), "sign": _sign(mo_w - mo_t),
                  "gain": _eur(st.earnings(mo, now))},
        "balance": {"live": fmt_signed(live), "sign": _sign(live), "before": fmt_signed(before),
                    "label": "heures sup" if live >= 0 else "déficit"},
        "presence": {"labels": DAY_TYPES, "counts": pr},
        "notes": st.anomalies(today, now),
        "config": {"day_start": c["day_start"], "day_end": c["day_end"],
                   "weekly_hours": float(c["weekly_hours"])},
        "types": DAY_TYPES,
        "slot_labels": SLOT_NAMES,
        "accent": c.get("accent", ""),
    }


def history(st: Store, month: str | None = None, now: datetime | None = None) -> dict:
    """Liste des jours (tous, ou un mois « AAAA-MM ») + récapitulatif."""
    now = now or datetime.now()
    days = st.all_days()
    firsts = sorted({d.replace(day=1) for d in days}, reverse=True)
    months = [{"key": f"{f.year}-{f.month:02d}", "label": f"{MOIS[f.month - 1].capitalize()} {f.year}"}
              for f in firsts]
    sel = _month(month)
    rows = []
    for d in days:
        if sel and (d.year, d.month) != (sel.year, sel.month):
            continue
        rec = st.get(d)
        worked = st.day_worked(d, now)
        bal = worked - st.target(d)
        rows.append({
            "date": d.isoformat(), "type": rec["type"], "type_label": DAY_TYPES[rec["type"]],
            "slots": {s: (rec[s] or "")[:5] for s in SLOTS}, "pauses": fmt_pauses(rec["pauses"]),
            "worked": fmt_dur(worked) if rec["arrivee"] else "",
            "balance": fmt_signed(bal) if st.counted(d) else "", "sign": _sign(bal),
            "notes": st.anomalies(d, now)})
    if sel:
        mo = st.month_days(sel)
        w, t = st.period(mo, now)
        pr = st.presence(mo)
        summary = {"title": f"{MOIS[sel.month - 1].capitalize()} {sel.year}", "worked": fmt_dur(w),
                   "target": fmt_dur(t), "balance": fmt_signed(w - t), "sign": _sign(w - t),
                   "gain": _eur(st.earnings(mo, now)), "presence": pr}
    else:
        today = now.date()
        w, t = st.period(st.week_days(today), now)
        m, mt = st.period(st.month_days(today), now)
        live, _ = st.balance(now)
        summary = {"title": "Vue d'ensemble", "week": fmt_signed(w - t), "month": fmt_signed(m - mt),
                   "balance": fmt_signed(live), "sign": _sign(live)}
    return {"months": months, "rows": rows, "summary": summary, "can_undo": bool(st._undo)}


# --------------------------------------------------------------------------- #
# Actions
# --------------------------------------------------------------------------- #
def _date(p: dict, key: str = "date") -> date:
    try:
        return parse_date(str(p.get(key, "")))
    except ValueError as ex:
        raise ApiError(str(ex)) from None


def punch(st: Store, p: dict, now: datetime | None = None) -> dict:
    """Pointage manuel. Si le créneau est déjà rempli, demande confirmation (force=true)."""
    now = now or datetime.now()
    slot = p.get("slot")
    if slot not in SLOTS:
        raise ApiError("Créneau inconnu.")
    cur = st.get(now.date())[slot]
    if cur and not p.get("force"):
        return {"exists": cur[:5], "label": SLOT_NAMES[slot]}
    st.set_slot(now.date(), slot, now, "manuel")
    return {"ok": True}


def save_day(st: Store, p: dict) -> dict:
    """Correction manuelle d'un jour : {date, type, slots: {arrivee: 'HH:MM'|''}, pauses: '...'}."""
    d = _date(p)
    typ = p.get("type", "bureau")
    if typ not in DAY_TYPES:
        raise ApiError("Statut inconnu.")
    try:
        vals = {s: (parse_time(str(v)) if str(v).strip() else None)
                for s, v in (p.get("slots") or {}).items() if s in SLOTS}
        pauses = parse_pauses(str(p.get("pauses", "")))
    except ValueError as ex:
        raise ApiError(str(ex)) from None
    seq = [vals[s] for s in SLOTS if vals.get(s)]
    if seq != sorted(seq):
        raise ApiError("Les horaires doivent être dans l'ordre : arrivée < pause < reprise < départ.")
    st.set_day(d, vals, typ, pauses)
    return {"ok": True}


def set_type(st: Store, p: dict, now: datetime | None = None) -> dict:
    typ = p.get("type")
    if typ not in DAY_TYPES:
        raise ApiError("Statut inconnu.")
    today = (now or datetime.now()).date()
    if p.get("week"):
        st.set_week_type(today, typ)
    st.set_type(today, typ)
    return {"ok": True}


def delete_day(st: Store, p: dict) -> dict:
    st.delete_day(_date(p))
    return {"ok": True}


def undo(st: Store, p: dict | None = None) -> dict:
    return {"ok": st.undo()}


def paste(st: Store, p: dict) -> dict:
    """Copie le jour `source` sur la période start..end. Demande confirmation si des jours pointés
    seraient écrasés (confirm=true pour passer outre)."""
    src, d0, d1 = _date(p, "source"), _date(p, "start"), _date(p, "end")
    if d1 < d0:
        raise ApiError("La date de fin doit être après la date de début.")
    rec = st.get(src)
    values = {s: (parse_time(rec[s][:5]) if rec[s] else None) for s in SLOTS}
    pauses = [(parse_time(a), parse_time(b)) for a, b in rec["pauses"]]
    days = [d0 + timedelta(days=i) for i in range((d1 - d0).days + 1)]
    if p.get("workdays_only", True):
        days = [d for d in days if d.weekday() in st.cfg["work_days"]]
    over = [d for d in days if st.get(d)["arrivee"]]
    if over and not p.get("confirm"):
        return {"needs_confirm": len(over)}
    st.snapshot()
    for d in days:
        st.set_day(d, values, rec["type"], pauses)
    return {"count": len(days)}


def leave(st: Store, p: dict) -> dict:
    """Pose des congés sur start..end (jours ouvrés, hors fériés et jours déjà pointés au bureau).
    Payés comme une journée de bureau (heures contractuelles), voir Store._paid_hours."""
    d0, d1 = _date(p, "start"), _date(p, "end")
    if d1 < d0:
        raise ApiError("La date de fin doit être après la date de début.")
    days = [d0 + timedelta(days=i) for i in range((d1 - d0).days + 1)]
    days = [d for d in days if d.weekday() in st.cfg["work_days"] and not st.is_holiday(d) and not st.counted(d)]
    if not days:
        raise ApiError("Aucun jour ouvré à poser sur cette période.")
    st.snapshot()
    for d in days:
        st.set_type(d, "conge")
    return {"count": len(days)}


def import_csv(st: Store, p: dict) -> dict:
    """Importe un CSV exporté par Pointage / ShadowTick (colonnes Date, Statut, 4 pointages, Autres pauses).
    Les jours déjà pointés ne sont écrasés qu'avec confirm=true (« Annuler » permet de revenir en arrière)."""
    text = str(p.get("csv", "")).lstrip("\ufeff")
    if text.startswith("BEGIN:VCALENDAR"):
        return import_ics(st, text)
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    if not rows or [c.strip().lower() for c in rows[0][:1]] != ["date"]:
        raise ApiError("Fichier non reconnu : un export CSV de Kokuri est attendu.")
    types = {v.lower(): k for k, v in DAY_TYPES.items()} | {k: k for k in DAY_TYPES}
    todo, errors = [], []
    for n, r in enumerate(rows[1:], 2):
        if not r or not r[0].strip() or r[0].strip().upper() == "TOTAL":
            continue
        try:
            d = date.fromisoformat(r[0].strip())
            cell = lambda i: r[i].strip() if i < len(r) else ""
            typ = types.get(cell(1).lower(), "bureau")
            vals = {s: (parse_time(cell(2 + i)) if cell(2 + i) else None) for i, s in enumerate(SLOTS)}
            seq = [v for v in vals.values() if v]
            if seq != sorted(seq):
                raise ValueError("horaires dans le désordre")
            todo.append((d, vals, typ, parse_pauses(cell(6))))
        except ValueError as ex:
            errors.append(f"ligne {n} : {ex}")
    if not todo:
        raise ApiError("Aucun jour importable. " + (errors[0] if errors else ""))
    over = [d for d, *_ in todo if st.get(d)["arrivee"]]
    if over and not p.get("confirm"):
        return {"needs_confirm": len(over), "count": len(todo)}
    st.snapshot()
    for d, vals, typ, pauses in todo:
        st.set_day(d, vals, typ, pauses)
    return {"count": len(todo), "skipped": len(errors), "errors": errors[:3]}


def import_ics(st: Store, text: str) -> dict:
    """Emploi du temps .ics (Hyperplanning…) : chaque jour avec au moins un cours passe en « En cours ».
    Les jours déjà pointés au bureau sont laissés tels quels."""
    # ponytail: événements « journée entière » (fériés) ignorés ; date UTC du DTSTART = date locale (cours entre 6h et 20h UTC) ; pas de gestion des fuseaux
    text = re.sub(r"^BEGIN:VTIMEZONE.*?^END:VTIMEZONE", "", text, flags=re.M | re.S)   # ses DTSTART (1970…) ne sont pas des cours
    days = {date.fromisoformat(f"{m[:4]}-{m[4:6]}-{m[6:]}")
            for m in re.findall(r"^DTSTART[^:\r\n]*:(\d{8})T", text, re.M)}
    todo = sorted(d for d in days if not st.counted(d))
    if not todo:
        raise ApiError("Aucun jour de cours importable dans ce fichier.")
    st.snapshot()
    for d in todo:
        st.set_type(d, "cours")
    return {"count": len(todo), "skipped": len(days) - len(todo), "errors": ["déjà pointé au bureau"]}


# --- Paramètres (une table : clé, libellé, groupe, type de champ, conversions) ------------- #
def _hhmm(v: str) -> str:
    return parse_time(v).strftime("%H:%M")


def _num(v: str) -> float:
    return float(str(v).replace(",", "."))


def _salary(v: str) -> float:
    n = _num(re.sub(r"\s", "", str(v)) or 0)           # vide = 0 ; « 2 300 » accepté
    if not 0 <= n < 1_000_000:
        raise ValueError("salaire mensuel attendu, ou vide pour le SMIC")
    return n


def _changes_parse(v: str) -> list:
    """« 01/01/2027 salaire=2600 ; 01/06/2027 smic=12,8 pct=100 » -> liste de dicts."""
    out = []
    for part in filter(None, (p.strip() for p in v.split(";"))):
        day, *tok = part.split()
        ch = {"from": parse_date(day).isoformat()}
        for t in tok:
            k, _, val = t.partition("=")
            if k not in PAY_KEYS or not val:
                raise ValueError(f"« {t} » (attendu salaire=…, smic=… ou pct=…)")
            ch[PAY_KEYS[k]] = _salary(val)
        if len(ch) == 1:
            raise ValueError(f"« {part} » : il manque salaire=…, smic=… ou pct=…")
        out.append(ch)
    return sorted(out, key=lambda c: c["from"])


PAY_KEYS = {"salaire": "salary", "smic": "smic", "pct": "percent"}


def _changes_fmt(v) -> str:
    return " ; ".join(" ".join([f"{date.fromisoformat(c['from']):%d/%m/%Y}"]
                               + [f"{k}={_money(c[x])}" for k, x in PAY_KEYS.items() if x in c]) for c in v or [])


def _g(v) -> str:
    return f"{float(v):g}"


def _color(v: str) -> str:
    v = v.strip()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        raise ValueError("couleur attendue au format #RRGGBB")
    return v.lower()


def _msg(v: str) -> str:
    v = v.strip()[:200]
    if v.count("{") != v.count("{h}") or v.count("}") != v.count("{h}"):
        raise ValueError("seul {h} est autorisé entre accolades")
    return v


def _money(v) -> str:
    return f"{float(v):.2f}".removesuffix(".00")


SETTINGS = [  # (clé, libellé, groupe, type de champ, texte -> valeur, valeur -> texte)
    ("pause_start", "Début de la plage pause midi", "Pointage automatique", "time", _hhmm, str),
    ("pause_end", "Fin de la plage pause midi", "Pointage automatique", "time", _hhmm, str),
    ("depart_after", "Un verrouillage après cette heure = départ", "Pointage automatique", "time", _hhmm, str),
    ("min_pause_minutes", "Verrouillage minimal d'une pause (min)", "Pointage automatique", "int", int, str),
    ("extra_pause_minutes", "Pause hors midi déduite dès (min, 0 = jamais)", "Pointage automatique", "int", int, str),
    ("weekly_hours", "Base hebdomadaire (heures)", "Temps de travail", "number", _num, _g),
    ("day_start", "Journée type : début", "Temps de travail", "time", _hhmm, str),
    ("day_end", "Journée type : fin", "Temps de travail", "time", _hhmm, str),
    ("balance_offset_minutes", "Solde initial reporté (ex. +2:30)", "Temps de travail", "signed",
     parse_signed_minutes, lambda m: fmt_signed_minutes(int(m))),
    ("monthly_salary", "Salaire brut mensuel (€), vide = calcul au SMIC", "Rémunération", "number", _salary,
     lambda v: _money(v) if v else ""),
    ("pay_changes", "Évolutions prévues, ex. 01/03/2027 salaire=2600 (ou smic=, pct= ; séparées par « ; »)", "Rémunération",
     "text", _changes_parse, _changes_fmt),
    ("smic_hourly", "SMIC horaire brut (€)", "Rémunération", "number", _num, _g),
    ("pay_percent", "% du SMIC perçu", "Rémunération", "number", _num, _g),
    ("legal_weekly_hours", "Seuil légal hebdomadaire (heures)", "Rémunération", "number", _num, _g),
    ("overtime_majoration_percent", "Majoration des heures au-delà du seuil (%)", "Rémunération", "number",
     _num, _g),
    ("accent", "Couleur d'accent", "Personnalisation", "color", _color, str),
    ("cheer_arrivee", "Notification : arrivée ({h} = heure)", "Personnalisation", "text", _msg, str),
    ("cheer_pause", "Notification : pause", "Personnalisation", "text", _msg, str),
    ("cheer_reprise", "Notification : reprise", "Personnalisation", "text", _msg, str),
    ("cheer_depart", "Notification : départ", "Personnalisation", "text", _msg, str),
    ("update_check", "Mettre à jour automatiquement (une connexion par jour à GitHub)", "Mises à jour",
     "check", lambda v: v == "1", lambda v: "1" if v else "0"),
]


def settings_get(st: Store, p: dict | None = None) -> dict:
    c = st.cfg
    return {"fields": [{"key": k, "label": label, "group": g, "kind": kind, "value": fmt(c.get(k, 0))}
                       for k, label, g, kind, _, fmt in SETTINGS],
            "smic_updated": c.get("smic_updated", ""), "version": VERSION, "update": available(c)}


def settings_set(st: Store, p: dict) -> dict:
    vals = p.get("values") or {}
    try:                                    # tout valider avant d'appliquer quoi que ce soit
        new = {k: conv(str(vals[k])) for k, _, _, _, conv, _ in SETTINGS if k in vals}
    except (ValueError, TypeError) as ex:
        raise ApiError(f"Valeur invalide : {ex}") from None
    if "smic_hourly" in new and new["smic_hourly"] != st.cfg.get("smic_hourly"):
        new["smic_updated"] = date.today().isoformat()
    with st.lock:
        st.cfg.update(new)
        st.save_config()
    return {"ok": True}


def _month(month: str | None) -> date | None:
    """« AAAA-MM » -> premier jour du mois, None pour tout l'historique."""
    try:
        return date(*map(int, month.split("-")), 1) if month else None
    except (TypeError, ValueError):
        raise ApiError(f"Mois invalide : {month!r}") from None


def export_xlsx(st: Store, month: str | None = None, now: datetime | None = None, **colors) -> bytes:
    from pointage_excel import export_xlsx as build         # chargé seulement à l'export
    return build(st, _month(month), now, **colors)


def export_csv(st: Store, month: str | None = None, now: datetime | None = None) -> bytes:
    sel = _month(month)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "pointage.csv"
        st.export_csv(path, now, month=sel)
        return path.read_bytes()
