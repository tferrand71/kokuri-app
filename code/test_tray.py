# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""test_tray.py - Relance = rouvre la fenêtre de l'exemplaire en cours ; icône perdue = remise.
Lance : py test_tray.py   (une icône s'affiche brièvement ; l'appli installée n'est pas touchée)
"""
import os
import threading
import time
from unittest import mock

import pointage


def wait(cond, s=5):
    end = time.time() + s
    while not cond() and time.time() < end:
        time.sleep(0.05)
    assert cond()


def test_relance():
    recu, evt = [], threading.Event()
    with mock.patch.object(pointage, "LISTENER_CLASS", f"KokuriTest{os.getpid()}"):
        assert not pointage.wake_running(timeout=0)         # personne ne tourne
        li = pointage.SessionListener(lambda k: (recu.append(k), evt.set()))
        li.start()
        assert pointage.wake_running()
        assert evt.wait(5) and recu == ["show"]
        li.stop()
        li.join(5)


def test_evenement_show():
    app = mock.Mock()
    pointage.App._session_event(app, "show")
    app.open_window.assert_called_once_with()
    assert not app.store.mock_calls                         # rouvrir ne pointe rien


def test_icone():
    icon = pointage.TrayIcon("KokuriTest", pointage.App._make_icon(), "Test Kokuri")
    assert not icon.restore()                               # pas encore affichée : rien à remettre
    icon.run_detached()
    try:
        wait(lambda: icon.visible)
        assert not icon.restore()                           # présente : on n'y touche pas
        icon._hide()                                        # perdue, alors que pystray la croit visible
        assert icon.visible and icon.restore()
        assert not icon.restore()                           # elle est vraiment revenue
    finally:
        icon.stop()


if __name__ == "__main__":
    test_relance()
    test_evenement_show()
    test_icone()
    print("OK : relance et icône")
