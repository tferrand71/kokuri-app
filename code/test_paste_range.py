# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""Test rapide de la logique « Coller sur une période » (copie d'un jour
vers plusieurs jours, jours ouvrés seulement). Lance : py test_paste_range.py
"""
import shutil
import tempfile
from datetime import date, time, timedelta

from pointage_core import SLOTS, Store


def run():
    tmp = tempfile.mkdtemp()
    try:
        st = Store(tmp)
        values = {"arrivee": time(8, 0), "pause": time(12, 0),
                  "reprise": time(13, 0), "depart": time(17, 0)}
        work_days = st.cfg["work_days"]          # lundi..vendredi

        # Lundi 2026-12-07 -> dimanche 2026-12-13 : doit coller sur 5 jours ouvrés
        # seulement (pas samedi/dimanche).
        d0, d1 = date(2026, 12, 7), date(2026, 12, 13)
        n = 0
        d = d0
        while d <= d1:
            if d.weekday() in work_days:
                st.set_day(d, values, "bureau")
                n += 1
            d += timedelta(days=1)
        assert n == 5, n

        for i in range(5):
            day = d0 + timedelta(days=i)
            rec = st.get(day)
            assert rec["arrivee"] == "08:00:00", (day, rec)
            assert rec["depart"] == "17:00:00", (day, rec)
            assert rec["src"]["arrivee"] == "manuel"
        for i in (5, 6):
            day = d0 + timedelta(days=i)
            assert not st.get(day)["arrivee"], f"{day} (week-end) ne devrait pas être rempli"

        print("OK : collé sur 5 jours ouvrés, week-end ignoré")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run()
