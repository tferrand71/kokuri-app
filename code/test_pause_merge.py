# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""Test rapide : toilettes (<pause midi>) + vrai déjeuner = une seule pause fusionnée.
Lance : py test_pause_merge.py
"""
import shutil
import tempfile
from datetime import datetime

from pointage_core import Store


def run():
    tmp = tempfile.mkdtemp()
    try:
        st = Store(tmp)
        day = datetime(2026, 12, 10, 9, 0)

        st.on_start(day.replace(hour=8, minute=0))                     # arrivée 8h00

        # pause toilettes 11h55 -> 12h15 (20 min, dépasse le seuil de 10 min)
        st.on_lock(day.replace(hour=11, minute=55))
        st.on_unlock(day.replace(hour=12, minute=15))
        rec = st.get(day.date())
        assert rec["pause"] == "11:55:00", rec
        assert rec["reprise"] == "12:15:00", rec

        # vrai déjeuner 12h30 -> 13h15 : doit ÉTENDRE la même pause, pas en ignorer une 2e
        st.on_lock(day.replace(hour=12, minute=30))
        st.on_unlock(day.replace(hour=13, minute=15))
        rec = st.get(day.date())
        assert rec["pause"] == "11:55:00", rec       # pause = 1er verrouillage, inchangée
        assert rec["reprise"] == "13:15:00", rec      # reprise = dernier déverrouillage (étendue)

        # départ 17h30 (hors plage midi, pas affecté par la fusion)
        st.on_lock(day.replace(hour=17, minute=30))
        rec = st.get(day.date())
        assert rec["depart"] == "17:30:00", rec

        print("OK : toilettes + déjeuner fusionnés en une seule pause (11:55 -> 13:15)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run()
