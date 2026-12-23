# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""Tests des règles de pointage (un test par règle).
Lance : py test_rules.py   (ou : pytest test_rules.py)
"""
import atexit
import shutil
import sys
import tempfile
from pathlib import Path
from unittest import mock
from datetime import date, datetime, time

from pointage_core import (Store, app_dir, easter, fmt_pauses, holidays, parse_pauses)

JEUDI = date(2026, 12, 10)


def at(h, m=0, d=JEUDI):
    return datetime(d.year, d.month, d.day, h, m)


_TMPS = []
atexit.register(lambda: [shutil.rmtree(t, ignore_errors=True) for t in _TMPS])


def tmpdir() -> Path:
    _TMPS.append(tempfile.mkdtemp())
    return Path(_TMPS[-1])


def fresh() -> Store:
    return Store(tmpdir())


def started(st, h=8):
    st.on_start(at(h))
    return st


# ---- pause midi ------------------------------------------------------------ #
def test_dossier_tempo_prioritaire_sur_pointage():
    base = tmpdir()
    for n in ("Pointage", "Tempo"):
        (base / n).mkdir()
        (base / n / "data.json").write_text(n)
    with mock.patch.dict("os.environ", APPDATA=str(base)):
        assert app_dir() == base / "Kokuri"
        assert (base / "Kokuri" / "data.json").read_text() == "Tempo" and (base / "Pointage").is_dir()


def test_ancien_dossier_de_donnees_repris():
    for ancien in ("Tempo", "Pointage"):
        _reprise(ancien)


def _reprise(ancien):
    base = tmpdir()
    old, new = base / ancien, base / "Kokuri"
    (old / "backups").mkdir(parents=True)
    (old / "data.json").write_text("{}")
    with mock.patch.dict("os.environ", APPDATA=str(base)):
        with mock.patch.object(Path, "rename", side_effect=PermissionError):
            assert app_dir() == old and (old / "data.json").exists()      # occupé : l'ancien reste utilisé
        assert app_dir() == new and not old.exists()
        assert (new / "data.json").exists() and (new / "backups").is_dir()
        old.mkdir()                                                       # les deux existent : le nouveau n'est pas écrasé
        assert app_dir() == new and (new / "data.json").exists()


def test_arrivee_a_l_ouverture_de_session():
    for logon, attendu in ((at(7, 52), "07:52:00"), (None, "08:00:00"), (at(9), "08:00:00"),
                           (datetime(2026, 12, 9, 8), "08:00:00")):          # inconnue, future ou de la veille : heure du lancement
        st = fresh()
        with mock.patch("pointage_core.session_logon_time", return_value=logon):
            st.on_start(at(8))
        assert st.get(JEUDI)["arrivee"] == attendu, logon


def test_pause_midi_normale():
    st = fresh()
    started(st)
    st.on_lock(at(12, 0))
    st.on_unlock(at(13, 0))
    rec = st.get(JEUDI)
    assert (rec["pause"], rec["reprise"]) == ("12:00:00", "13:00:00")


def test_retour_dejeuner_apres_la_plage_midi():
    st = fresh()
    """Régression : retour à 13h45 (plage = 11h30-13h30) -> la reprise doit être posée."""
    started(st)
    st.on_lock(at(12, 30))
    st.on_unlock(at(13, 45))
    assert st.get(JEUDI)["reprise"] == "13:45:00"
    st.on_lock(at(17, 30))
    # 8h00 -> 12h30 + 13h45 -> 17h30 = 4h30 + 3h45 = 8h15
    assert st.day_worked(JEUDI, at(18)) == 8 * 3600 + 15 * 60


def test_verrouillage_trop_court_annule_la_pause():
    st = fresh()
    started(st)
    st.on_lock(at(12, 0))
    st.on_unlock(at(12, 5))                      # < 10 min
    assert st.get(JEUDI)["pause"] is None


# ---- départ / jour suivant ------------------------------------------------- #
def test_depart_apres_16h30():
    st = fresh()
    started(st)
    st.on_lock(at(17, 0))
    assert st.get(JEUDI)["depart"] == "17:00:00"


def test_fin_de_session_hors_midi_est_un_depart():
    st = fresh()
    started(st)
    st.on_end_session(at(15, 0))
    assert st.get(JEUDI)["depart"] == "15:00:00"


def test_coupure_brutale_recupere_last_seen():
    st = fresh()
    started(st)
    st.heartbeat(at(16, 10))
    st2 = Store(st.dir)                           # redémarrage le lendemain
    st2.on_start(at(8, 5, date(2026, 12, 11)))
    assert st2.get(JEUDI)["depart"] == "16:10:00"


def test_changement_de_jour_cloture_la_veille():
    st = fresh()
    started(st)
    st.on_lock(at(15, 0))                         # verrouillé, jamais déverrouillé
    st.heartbeat(at(8, 0, date(2026, 12, 11)))
    assert st.get(JEUDI)["depart"] == "15:00:00"


# ---- pauses supplémentaires ------------------------------------------------ #
def test_pause_hors_midi_desactivee_par_defaut():
    st = fresh()
    started(st)
    st.on_lock(at(15, 0))
    st.on_unlock(at(15, 45))
    assert st.get(JEUDI)["pauses"] == []


def test_longue_pause_hors_midi_deduite_et_notifiee():
    st = fresh()
    st.cfg["extra_pause_minutes"] = 30
    started(st)
    msgs = []
    st.notify = msgs.append
    st.on_lock(at(15, 0))
    st.on_unlock(at(15, 45))                      # 45 min >= 30
    assert st.get(JEUDI)["pauses"] == [["15:00:00", "15:45:00"]]
    assert len(msgs) == 1
    st.on_lock(at(17, 30))
    assert st.day_worked(JEUDI, at(18)) == (9 * 3600 + 30 * 60) - 45 * 60 - 0


def test_courte_pause_hors_midi_ignoree():
    st = fresh()
    st.cfg["extra_pause_minutes"] = 30
    started(st)
    st.on_lock(at(15, 0))
    st.on_unlock(at(15, 10))
    assert st.get(JEUDI)["pauses"] == []


def test_double_deverrouillage_ne_duplique_pas_la_pause():
    st = fresh()
    st.cfg["extra_pause_minutes"] = 30
    started(st)
    st.on_lock(at(15, 0))
    st.on_unlock(at(15, 45))
    st.on_unlock(at(15, 46))                      # ex. réveil de veille puis déverrouillage
    assert len(st.get(JEUDI)["pauses"]) == 1


def test_pauses_parse_et_format():
    p = parse_pauses("15:02-15:50; 10h-10h20")
    assert p == [(time(15, 2), time(15, 50)), (time(10), time(10, 20))]
    assert fmt_pauses([["15:02:00", "15:50:00"]]) == "15:02-15:50"
    try:
        parse_pauses("16:00-15:00")
    except ValueError:
        pass
    else:
        raise AssertionError("pause inversée acceptée")


# ---- fériés / statuts ------------------------------------------------------ #
def test_jours_feries_2026():
    assert easter(2026) == date(2026, 4, 5)
    h = holidays(2026)
    assert {date(2026, 4, 6), date(2026, 5, 14), date(2026, 5, 25), date(2026, 12, 25)} <= h


def test_ferie_objectif_nul_et_paye():
    st = fresh()
    noel = date(2026, 12, 25)                     # vendredi
    assert st.target(noel) == 0
    assert st._paid_hours(noel, at(9)) == st.daily_seconds()


def test_conge_hors_stats_mais_paye():
    st = fresh()
    st.set_type(JEUDI, "conge")
    assert st.target(JEUDI) == 0 and not st.counted(JEUDI)
    assert st._paid_hours(JEUDI, at(9)) == st.daily_seconds()
    assert st.presence([JEUDI])["conge"] == 1


# ---- sauvegarde / annulation ----------------------------------------------- #
def test_annuler_suppression():
    st = fresh()
    started(st)
    st.delete_day(JEUDI)
    assert st.get(JEUDI)["arrivee"] is None
    assert st.undo() and st.get(JEUDI)["arrivee"] == "08:00:00"
    assert not st.undo()


def test_sauvegarde_quotidienne():
    tmp_path = tmpdir()
    s = Store(tmp_path)
    s.on_start(at(8))
    Store(tmp_path)                               # relance : copie du jour créée
    assert len(list((tmp_path / "backups").glob("data-*.json"))) == 1


# ---- rappels ---------------------------------------------------------------- #
def test_rappel_objectif_une_seule_fois():
    st = fresh()
    started(st)
    assert any("Objectif" in m for m in st.reminders(at(16, 30)))   # 8h30 travaillées >= 7h48
    assert not any("Objectif" in m for m in st.reminders(at(16, 31)))


def test_rappel_reprise_manquante():
    st = fresh()
    started(st)
    st.set_slot(JEUDI, "pause", at(12, 0), "manuel")
    assert any("Reprise" in m for m in st.reminders(at(14, 5)))


# ---- export ---------------------------------------------------------------- #
def test_export_du_mois_avec_total():
    st, tmp_path = fresh(), tmpdir()
    st.set_day(date(2026, 11, 5), {"arrivee": time(8), "depart": time(17)})
    st.set_day(JEUDI, {"arrivee": time(8), "depart": time(17)})
    out = tmp_path / "m.csv"
    st.export_csv(out, at(20), month=JEUDI)
    txt = out.read_text("utf-8-sig")
    assert "2026-12-10" in txt and "2026-11-05" not in txt and "TOTAL" in txt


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
