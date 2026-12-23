# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""Tests de l'API de Pointage (modèle de vue, actions).
Lance : py test_api.py   (ou : pytest test_api.py)
"""
import json
import sys
import tempfile
import shutil
import atexit
from datetime import date, datetime
from pathlib import Path

import pointage_api as api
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
