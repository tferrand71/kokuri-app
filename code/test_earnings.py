# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""Test rapide du calcul de gain (SMIC x % + majoration 35-39h).
Lance : py test_earnings.py
"""
import shutil
import tempfile
from datetime import date, datetime

from pointage_core import Store


def run():
    tmp = tempfile.mkdtemp()
    try:
        st = Store(tmp)
        # Semaine du lundi 2026-12-07 : 5 jours à 8h (lun->ven) = 40h.
        # Attendu : 35h au taux normal + 5h majorées (4h entre 35-39h + 1h au-delà de 39h).
        monday = date(2026, 12, 7)
        for i in range(5):
            d = monday.replace(day=monday.day + i)
            st.set_slot(d, "arrivee", datetime.combine(d, datetime.min.time()).replace(hour=8))
            st.set_slot(d, "depart", datetime.combine(d, datetime.min.time()).replace(hour=16))
            st.set_type(d, "bureau")

        now = datetime(2026, 12, 12, 18, 0)   # après la semaine testée (évite le "jour en cours")
        week = Store.week_days(monday)
        gain = st.earnings(week, now)

        rate = 12.51                          # 100 % du SMIC par défaut
        majo = rate * 1.25
        expected = 35 * rate + 5 * majo
        assert abs(gain - expected) < 0.01, (gain, expected)
        print(f"OK : gain semaine 40h = {gain:.2f} € (attendu {expected:.2f} €)")

        # Répartition sur deux mois : le test ci-dessus suffit à valider le
        # découpage hebdomadaire ; la filtration par mois ne fait que restreindre
        # `wanted`, déjà couverte par week_days == days ici.

        # Un jour "formation" (non pointé) doit être payé pour ses heures
        # contractuelles (daily_seconds), comme un jour de bureau normal.
        tmp2 = tempfile.mkdtemp()
        try:
            st2 = Store(tmp2)
            saturday = date(2026, 12, 12)  # hors work_days -> ignoré même en formation
            monday2 = date(2026, 12, 14)
            st2.set_type(monday2, "formation")
            st2.set_type(saturday, "formation")
            gain2 = st2.earnings([monday2, saturday], datetime(2026, 12, 15, 18, 0))
            expected2 = (st2.daily_seconds() / 3600) * rate
            assert abs(gain2 - expected2) < 0.01, (gain2, expected2)
            print(f"OK : jour formation payé {gain2:.2f} € (= heures contractuelles, week-end ignoré)")
        finally:
            shutil.rmtree(tmp2, ignore_errors=True)

        # Salaire mensuel (CDI) : une année de semaines complètes redonne 12 mois de salaire.
        st.cfg.update(monthly_salary=2500, weekly_hours=39)
        for i in range(5):                    # 5 x 7h48 = 39h, exactement la base
            d = monday.replace(day=monday.day + i)
            st.set_slot(d, "depart", datetime(2026, 12, d.day, 15, 48))
        assert abs(st.earnings(week, now) * 52 / 12 - 2500) < 0.01, st.earnings(week, now)
        st.cfg.update(weekly_hours=35)        # 35h : 2500 / 151,67 h
        assert abs(st.hourly_rate() - 2500 / (35 * 52 / 12)) < 1e-9
        st.cfg.update(monthly_salary=0)
        assert st.hourly_rate() == rate
        print("OK : salaire mensuel personnalisé")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run()
