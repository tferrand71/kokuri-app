# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""Test de fumée de la fenêtre native : chaque écran s'affiche, les réglages et l'édition enregistrent.
Lance : py test_ui.py   (données temporaires, une fenêtre s'affiche brièvement)
"""
import tempfile
import tkinter as tk
from datetime import date, datetime, time, timedelta
from tkinter import ttk

import pointage_api as api
from pointage_core import Store
from pointage_ui import CARD, KokuriWindow, luminance, on_accent, visible


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


def button(root, text):
    return next(w for w in walk(root) if isinstance(w, ttk.Button) and w.cget("text") == text)


def test_couleurs():
    for c in ("#ae00ff", "#3b82f6", "#ffd400", "#ff0000"):       # respectées telles quelles
        assert visible(c) == c
    for c in ("#000000", "#000080"):                             # invisibles sur le fond : éclaircies
        assert (luminance(visible(c)) + .05) / (luminance(CARD) + .05) >= 3
    assert on_accent("#ae00ff") == on_accent("#3b82f6") == "#ffffff" and on_accent("#ffd400") != "#ffffff"


def test_ecrans():
    with tempfile.TemporaryDirectory() as tmp:
        st = Store(tmp)
        hier = date.today() - timedelta(days=1)
        st.set_day(hier, {"arrivee": time(8), "depart": time(17)}, pauses=[(time(15), time(15, 20))])
        st.on_start(datetime.now())
        ui = KokuriWindow(st)
        errors = []
        ui.root.report_callback_exception = lambda *a: errors.append(a)
        try:
            for v in ("today", "settings", "history"):
                ui._open(v)
                ui.root.update()
            assert len(ui.table.get_children()) == 2

            ui.edit_day(hier)
            dlg = next(w for w in ui.root.winfo_children() if isinstance(w, tk.Toplevel))
            arrivee = [w for w in walk(dlg) if type(w) is ttk.Entry][1]
            for saisie in ("25:00", "9h"):              # refusée (dialogue conservé), puis acceptée
                arrivee.delete(0, "end")
                arrivee.insert(0, saisie)
                button(dlg, "Enregistrer").invoke()
                assert dlg.winfo_exists() == (saisie == "25:00")
            assert st.get(hier)["arrivee"] == "09:00:00" and st.get(hier)["pauses"]

            if hasattr(api, "leave"):
                ui.leave_days()
                dlg = next(w for w in ui.root.winfo_children() if isinstance(w, tk.Toplevel))
                du, au = [w for w in walk(dlg) if type(w) is ttk.Entry]
                for e, v in ((du, "04/01/2027"), (au, "05/01/2027")):
                    e.delete(0, "end")
                    e.insert(0, v)
                button(dlg, "Poser").invoke()
                assert st.day_type(date(2027, 1, 5)) == "conge"

            st.cfg.update(update_check=True, update_latest={"version": "99.0", "page": "https://github.com/x"})
            ui.show("settings")
            assert button(ui.root, "Télécharger la version 99.0") and ui.fields["update_check"].get() == "1"
            ui.fields["update_check"].set("0")
            ui.fields["weekly_hours"].set("35")
            if "accent" in ui.fields:
                ui.fields["accent"].set("#8b5cf6")      # reconstruit tous les écrans
            ui.save_settings()
            ui.root.update()
            assert st.cfg["update_check"] is False
            assert st.cfg["weekly_hours"] == 35 and ui.accent == "#8b5cf6"          # aussi la couleur fixe de ShadowTick
            assert not errors, errors
        finally:
            ui.root.destroy()


if __name__ == "__main__":
    test_couleurs()
    test_ecrans()
    print("OK : écrans, édition d'un jour et réglages")
