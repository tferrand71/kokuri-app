# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""Tests de l'API de Pointage (modèle de vue, actions).
Lance : py test_api.py   (ou : pytest test_api.py)
"""
import hashlib
import io
import json
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
import shutil
import atexit
from datetime import date, datetime, time
from pathlib import Path

import pointage_api as api
import pointage_update as maj
from pointage_core import Store

JEUDI = date(2026, 12, 10)
_TMPS = []
atexit.register(lambda: [shutil.rmtree(t, ignore_errors=True) for t in _TMPS])


def fresh() -> Store:
    _TMPS.append(tempfile.mkdtemp())
    return Store(_TMPS[-1])


def at(h, m=0):
    return datetime(2026, 12, 10, h, m)


def raises(fn, *a):
    try:
        fn(*a)
    except api.ApiError as ex:
        return str(ex)
    raise AssertionError("ApiError attendue")


# ---- modèle de vue ---------------------------------------------------------- #
def test_snapshot_journee_en_cours():
    st = fresh()
    st.on_start(at(8))
    s = api.snapshot(st, at(10, 30))
    assert s["status"]["key"] == "poste"
    assert s["worked"]["seconds"] == 9000 and (s["worked"]["h"], s["worked"]["m"]) == (2, 30)
    assert s["target"]["text"] == "7h48" and s["progress"] == 32 and not s["over"]
    assert s["slots"]["arrivee"]["value"] == "08:00" and s["slots"]["depart"]["value"] == ""
    json.dumps(s)                                 # sérialisable tel quel


def test_snapshot_objectif_atteint():
    st = fresh()
    st.on_start(at(8))
    s = api.snapshot(st, at(17))
    assert s["over"] and s["progress"] == 100 and s["info"]["tone"] == "over"


def test_snapshot_jour_hors_presence():
    st = fresh()
    st.set_type(JEUDI, "conge")
    s = api.snapshot(st, at(10))
    assert s["status"] == {"key": "conge", "label": "Congé"} and s["target"]["seconds"] == 0


def test_history_filtre_par_mois():
    st = fresh()
    st.set_day(date(2026, 11, 5), {"arrivee": __import__("datetime").time(8)})
    st.set_day(JEUDI, {"arrivee": __import__("datetime").time(8)})
    allr = api.history(st, None, at(12))
    nov = api.history(st, "2026-11", at(12))
    assert len(allr["rows"]) == 2 and len(nov["rows"]) == 1
    assert [m["key"] for m in allr["months"]] == ["2026-12", "2026-11"]
    assert nov["summary"]["title"] == "Novembre 2026"
    assert "mois" in raises(api.history, st, "n'importe quoi", at(12)).lower()


# ---- actions ---------------------------------------------------------------- #
def test_punch_demande_confirmation_si_deja_pointe():
    st = fresh()
    st.on_start(at(8))
    r = api.punch(st, {"slot": "arrivee"}, at(9))
    assert r == {"exists": "08:00", "label": "Arrivée"}
    assert st.get(JEUDI)["arrivee"] == "08:00:00"           # rien n'a changé
    assert api.punch(st, {"slot": "arrivee", "force": True}, at(9)) == {"ok": True}
    assert st.get(JEUDI)["arrivee"] == "09:00:00"
    raises(api.punch, st, {"slot": "nimporte"}, at(9))


def test_save_day_valide_et_ordonne():
    st = fresh()
    ok = api.save_day(st, {"date": "10/12/2026", "type": "bureau",
                           "slots": {"arrivee": "08:00", "pause": "12:00", "reprise": "13:00", "depart": "17:00"},
                           "pauses": "15:00-15:20"})
    assert ok == {"ok": True}
    rec = st.get(JEUDI)
    assert rec["depart"] == "17:00:00" and rec["pauses"] == [["15:00:00", "15:20:00"]]
    assert "ordre" in raises(api.save_day, st, {"date": "10/12/2026", "slots": {"arrivee": "09:00", "pause": "08:00"}})
    raises(api.save_day, st, {"date": "pas une date", "slots": {}})
    raises(api.save_day, st, {"date": "10/12/2026", "slots": {}, "pauses": "16:00-15:00"})
    raises(api.save_day, st, {"date": "10/12/2026", "type": "vacances", "slots": {}})


def test_paste_confirmation_puis_ecrasement_et_annulation():
    st = fresh()
    api.save_day(st, {"date": "01/12/2026", "slots": {"arrivee": "08:00", "depart": "16:00"}})
    api.save_day(st, {"date": "02/12/2026", "slots": {"arrivee": "09:00", "depart": "17:00"}})
    p = {"source": "01/12/2026", "start": "02/12/2026", "end": "04/12/2026"}
    assert api.paste(st, p) == {"needs_confirm": 1}         # le 02 serait écrasé
    assert st.get(date(2026, 12, 2))["arrivee"] == "09:00:00"
    assert api.paste(st, {**p, "confirm": True}) == {"count": 3}
    assert st.get(date(2026, 12, 4))["depart"] == "16:00:00"
    assert api.undo(st) == {"ok": True} and st.get(date(2026, 12, 4))["arrivee"] is None
    raises(api.paste, st, {**p, "start": "05/12/2026", "end": "04/12/2026"})


def test_settings_valide_avant_d_appliquer():
    st = fresh()
    before = dict(st.cfg)
    raises(api.settings_set, st, {"values": {"pause_start": "10:00", "weekly_hours": "abc"}})
    assert st.cfg == before                                  # rien d'appliqué
    api.settings_set(st, {"values": {"weekly_hours": "37,5", "balance_offset_minutes": "+2:30"}})
    assert st.cfg["weekly_hours"] == 37.5 and st.cfg["balance_offset_minutes"] == 150
    f = {x["key"]: x["value"] for x in api.settings_get(st)["fields"]}
    assert f["weekly_hours"] == "37.5" and f["balance_offset_minutes"] == "+2:30"
    api.settings_set(st, {"values": {"monthly_salary": "2 345,50"}})
    assert st.cfg["monthly_salary"] == 2345.5
    api.settings_set(st, {"values": {"monthly_salary": ""}})
    assert st.cfg["monthly_salary"] == 0
    raises(api.settings_set, st, {"values": {"monthly_salary": "-5"}})
    api.settings_set(st, {"values": {"smic_hourly": "13"}})
    assert st.cfg["smic_updated"] == date.today().isoformat()


def test_export_csv():
    st = fresh()
    api.save_day(st, {"date": "10/12/2026", "slots": {"arrivee": "08:00", "depart": "17:00"}})
    data = api.export_csv(st, "2026-12", at(20)).decode("utf-8-sig")
    assert "2026-12-10" in data and "TOTAL" in data


def test_import_csv_aller_retour():
    a, b = fresh(), fresh()
    api.save_day(a, {"date": "10/12/2026", "slots": {"arrivee": "08:00", "pause": "12:00", "reprise": "13:00",
                                                     "depart": "17:00"}, "pauses": "15:00-15:40"})
    api.save_day(a, {"date": "11/12/2026", "type": "conge", "slots": {}})
    data = api.export_csv(a, None, at(20)).decode("utf-8-sig")
    assert api.import_csv(b, {"csv": data})["count"] == 2        # la ligne TOTAL est ignorée
    r = b.get(date(2026, 12, 10))
    assert (r["arrivee"], r["depart"], r["pauses"]) == ("08:00:00", "17:00:00", [["15:00:00", "15:40:00"]])
    assert b.get(date(2026, 12, 11))["type"] == "conge"
    assert api.import_csv(b, {"csv": data}) == {"needs_confirm": 1, "count": 2}   # 10/12 déjà pointé
    assert api.import_csv(b, {"csv": data, "confirm": True})["count"] == 2
    raises(api.import_csv, b, {"csv": "n'importe quoi"})
    bad = "Date;Statut;Arrivée;Départ pause;Reprise;Départ;Autres pauses\n2026-12-01;Bureau;17:00;;;08:00;\n"
    assert "désordre" in raises(api.import_csv, b, {"csv": bad})


def test_heure_invalide_message_clair():
    assert "Heure invalide" in raises(api.save_day, fresh(), {"date": "10/12/2026", "slots": {"arrivee": "25:00"}})


def test_import_ics_jours_de_cours():
    st = fresh()
    api.save_day(st, {"date": "07/12/2026", "slots": {"arrivee": "08:00", "depart": "17:00"}})
    ics = ("BEGIN:VCALENDAR\nBEGIN:VTIMEZONE\nBEGIN:STANDARD\nDTSTART:19701025T030000\nEND:STANDARD\nEND:VTIMEZONE\n"
           "BEGIN:VEVENT\nDTSTART:20261207T073000Z\nEND:VEVENT\n"
           "BEGIN:VEVENT\nDTSTART;TZID=Europe/Paris:20261208T083000\nEND:VEVENT\nBEGIN:VEVENT\nDTSTART:20261208T123000Z\n"
           "END:VEVENT\nBEGIN:VEVENT\nDTSTART;VALUE=DATE:20261225\nEND:VEVENT\nEND:VCALENDAR\n")
    assert api.import_csv(st, {"csv": ics})["count"] == 1          # le 07 (pointé bureau) est laissé tel quel
    assert st.all_days() == [date(2026, 12, 8), date(2026, 12, 7)]   # ni le fuseau (1970) ni la journée entière
    assert st.get(date(2026, 12, 8))["type"] == "cours" and st.get(date(2026, 12, 7))["type"] == "bureau"
    assert api.undo(st)["ok"] and st.all_days() == [date(2026, 12, 7)]
    raises(api.import_csv, st, {"csv": "BEGIN:VCALENDAR\nEND:VCALENDAR\n"})


def test_poser_conges():
    st = fresh()
    r = api.leave(st, {"start": "2026-12-21", "end": "2026-12-27"})       # lun-dim, Noël = vendredi 25 férié
    assert r["count"] == 4 and st.get(date(2026, 12, 22))["type"] == "conge"
    assert st.get(date(2026, 12, 25))["type"] == "bureau" and st.get(date(2026, 12, 26))["type"] == "bureau"
    assert st._paid_hours(date(2026, 12, 22), at(20)) == st.daily_seconds()   # payé comme au bureau
    raises(api.leave, st, {"start": "2026-12-26", "end": "2026-12-27"})


def test_evolutions_de_salaire():
    st = fresh()
    st.cfg.update(weekly_hours=35, monthly_salary=2500)
    txt = "01/03/2027 salaire=2600 ; 01/06/2027 salaire=0 smic=13 pct=90"
    api.settings_set(st, {"values": {"pay_changes": txt}})
    h = 35 * 52 / 12
    for d, attendu in ((date(2027, 2, 28), 2500 / h), (date(2027, 3, 1), 2600 / h), (date(2027, 6, 1), 13 * .9)):
        assert abs(st.hourly_rate(d) - attendu) < 1e-9, d
    f = next(f for f in api.settings_get(st)["fields"] if f["key"] == "pay_changes")
    assert api._changes_parse(f["value"]) == st.cfg["pay_changes"] and f["value"].startswith("01/03/2027 salaire=2600")
    for faux in ("01/03/2027", "01/03/2027 prime=3", "32/01/2027 smic=12", "01/03/2027 smic=abc"):
        raises(api.settings_set, st, {"values": {"pay_changes": faux}})
    assert len(st.cfg["pay_changes"]) == 2


def test_mise_a_jour_desactivee_par_defaut():
    def interdit():
        raise AssertionError("connexion alors que l'option est désactivée")
    st = fresh()
    maj._retry = datetime.min
    assert st.cfg["update_check"] is False and maj.check(st, at(9), interdit) is None
    assert maj._retry == datetime.min and api.settings_get(st)["update"] is None


def test_mise_a_jour_recherche():
    st, appels = fresh(), []
    def rep(ver, page="https://github.com/x"):
        return lambda: (appels.append(ver), {"version": ver, "page": page, "msi": "", "sha256": ""})[1]
    def panne():
        appels.append("panne")
        raise OSError("hors ligne")
    dispo = lambda: (api.settings_get(st)["update"] or {}).get("version")
    maj._retry = datetime.min
    api.settings_set(st, {"values": {"update_check": "1"}})
    maj.check(st, at(9), panne)
    maj.check(st, at(9, 30), panne)
    assert len(appels) == 1 and dispo() is None                 # un essai par heure
    maj.check(st, at(11), rep("99.0"))
    maj.check(st, at(15), rep("99.0"))
    assert len(appels) == 2 and dispo() == "99.0"               # une seule fois par jour
    for j, r in ((11, rep(maj.VERSION)), (12, rep("100", "file:///c:/x.exe"))):
        maj.check(st, datetime(2026, 12, j, 9), r)
        assert dispo() is None
    maj.check(st, datetime(2026, 12, 13, 9), rep("..\\x"))
    assert dispo() is None and maj._key("2.10") > maj._key("2.9") and maj._key("v2.4") == maj._key("2.4.0")
    api.settings_set(st, {"values": {"update_check": "0"}})
    st.cfg["update_latest"] = rep("99.0")()
    assert dispo() is None                                      # option coupée : plus rien


def test_mise_a_jour_telechargement_verifie():
    data, dossier, lus = b"installateur", fresh().dir / "maj", []
    bon = {"version": "99.0", "msi": "https://github.com/x/Kokuri.msi", "sha256": hashlib.sha256(data).hexdigest()}
    ouvre = lambda url, timeout: (lus.append(url), io.BytesIO(data))[1]
    p = maj.download(bon, dossier, ouvre)
    assert p.read_bytes() == data and maj.download(bon, dossier, ouvre) == p and len(lus) == 1        # pas retéléchargé
    for faux in ({"sha256": "0" * 64}, {"sha256": ""}, {"msi": "https://ailleurs.example/Kokuri.msi"}, {"version": "../x"}):
        try:
            maj.download({**bon, **faux}, dossier, ouvre)
        except ValueError:
            continue
        raise AssertionError(faux)
    maj.clean(dossier)
    assert not dossier.exists()


def test_mise_a_jour_au_bon_moment():
    st = fresh()
    assert not maj.safe_moment(st, at(8))                       # arrivée pas encore pointée
    st.on_start(at(8))
    assert maj.safe_moment(st, at(9))
    st.on_lock(at(12))
    assert not maj.safe_moment(st, at(12, 30))                  # verrouillé, pause en cours
    st.on_unlock(at(13))
    avant = st.get(JEUDI)
    assert maj.safe_moment(st, at(14))
    st2 = Store(st.dir)                                         # relance après l'installation
    st2.on_start(at(14, 1))
    assert st2.get(JEUDI) == avant


def test_export_excel():
    """Les résultats écrits dans le classeur sont ceux de Kokuri, au mois comme sur tout l'historique."""
    st, now = fresh(), datetime(2026, 12, 23, 12)
    st.set_day(date(2026, 11, 30), {"arrivee": time(8), "pause": time(12), "reprise": time(13), "depart": time(17)})
    st.set_day(date(2026, 12, 10), {"arrivee": time(8), "depart": time(17)}, pauses=[(time(15), time(15, 20))])
    st.set_type(date(2026, 12, 11), "conge")
    st.set_day(date(2026, 12, 23), {"arrivee": time(9)})
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}

    def feuille(data, n=1):
        z = zipfile.ZipFile(io.BytesIO(data))
        strings = ["".join(x.itertext()) for x in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns)]
        return {c.get("r"): strings[int(v.text)] if c.get("t") == "s" else v.text
                for c in ET.fromstring(z.read(f"xl/worksheets/sheet{n}.xml")).iterfind(".//m:c", ns)
                if (v := c.find("m:v", ns)) is not None}

    d, (w, t) = feuille(api.export_xlsx(st, "2026-12", now)), st.period(st.month_days(date(2026, 12, 1)), now)
    assert d["B2"] == "Décembre 2026" and abs(float(d["B6"]) * 86400 - w) < 1 and abs(float(d["D6"]) * 86400 - t) < 1
    assert d["F6"] == api.fmt_signed(w - t).replace("h", ":") and d["J6"] == "1 congé" and "Pause non pointée" in d.values()
    s = feuille(api.export_xlsx(st, None, now))
    assert (s["B9"], s["B10"], s["B11"]) == ("Novembre 2026", "Décembre 2026", "Total")
    assert abs(float(s["D11"]) * 86400 - w - 8 * 3600) < 1 and s["D6"] == api.fmt_signed(st.balance(now)[0]).replace("h", ":")
    assert feuille(api.export_xlsx(Store(tempfile.mkdtemp()), None, now))["B9"] == "Décembre 2026"      # historique vide
    try:
        api.export_xlsx(st, "2026-13")
        raise AssertionError("mois accepté")
    except api.ApiError:
        pass


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print("OK  ", name)
        except Exception as ex:                 # noqa: BLE001
            failed += 1
            print("FAIL", name, "->", repr(ex))
    print(f"\n{len(tests) - failed}/{len(tests)} tests OK")
    sys.exit(1 if failed else 0)
