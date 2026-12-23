# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""
pointage.py - Pointage, pointage automatique (Windows, sans droits administrateur).

Icône dans la zone de notification + écoute des événements de session Windows (verrouillage /
déverrouillage / fin de session / veille). L'interface est une fenêtre native (pointage_ui) ; tout est lié à la
session utilisateur (HKCU, %APPDATA%), aucune élévation requise.
"""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import threading
import time
import winreg
from datetime import date, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

import pystray
import win32api
import win32con
import win32event
import win32gui
import win32process
import win32ts
import winerror
from PIL import Image
from pystray._util import win32

import pointage_api as api
import pointage_update
from pointage_core import DAY_TYPES, SLOTS, Store, app_dir, fmt_dur
from pointage_ui import APP_TITLE, IMG_DIR, KokuriWindow, load_icon

log = logging.getLogger("pointage")

# --------------------------------------------------------------------------- #
# Démarrage automatique (HKCU\...\Run, pas besoin d'admin)
# --------------------------------------------------------------------------- #
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    exe = pyw if pyw.exists() else Path(sys.executable)
    return f'"{exe}" "{Path(__file__).resolve()}"'


def installed_by_msi() -> bool:
    """Vrai si l'on tourne depuis le dossier de l'installateur (et non depuis le code source)."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Pointage") as k:
            return Path(winreg.QueryValueEx(k, "Folder")[0]) == Path(__file__).resolve().parents[1]
    except OSError:
        return False


def autostart_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "Pointage")
            return True
    except OSError:
        return False


def set_autostart(enable: bool):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enable:
            winreg.SetValueEx(k, "Pointage", 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, "Pointage")
            except FileNotFoundError:
                pass


# --------------------------------------------------------------------------- #
# Écoute des événements de session Windows (fenêtre cachée + boucle de messages)
# --------------------------------------------------------------------------- #
WM_QUERYENDSESSION, WM_ENDSESSION = 0x0011, 0x0016
WM_CLOSE, WM_DESTROY = 0x0010, 0x0002
WM_POWERBROADCAST, PBT_APMSUSPEND, PBT_APMRESUMESUSPEND = 0x0218, 0x0004, 0x0007
WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_LOCK, WTS_SESSION_UNLOCK = 0x7, 0x8
LISTENER_CLASS = "PointageListener"
WM_SHOW = win32gui.RegisterWindowMessage("Kokuri_Show")     # envoyé par un 2e lancement


def desktop_locked() -> bool:
    """Vrai si l'écran de verrouillage est affiché (le bureau d'entrée est inaccessible)."""
    u = ctypes.windll.user32
    u.OpenInputDesktop.restype = ctypes.c_void_p
    u.SwitchDesktop.argtypes = u.CloseDesktop.argtypes = [ctypes.c_void_p]
    h = u.OpenInputDesktop(0, False, 0x0100)       # DESKTOP_SWITCHDESKTOP
    if not h:
        return True
    try:
        return not u.SwitchDesktop(h)
    finally:
        u.CloseDesktop(h)


class SessionListener(threading.Thread):
    def __init__(self, callback):
        super().__init__(daemon=True, name="SessionListener")
        self.callback = callback          # callback(kind: "lock"|"unlock"|"end"|"resume"|"show")
        self.hwnd = None

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_SHOW:
                self.callback("show")
                return 0
            if msg == WM_WTSSESSION_CHANGE:
                if wparam == WTS_SESSION_LOCK:
                    self.callback("lock")
                elif wparam == WTS_SESSION_UNLOCK:
                    self.callback("unlock")
                return 0
            if msg == WM_POWERBROADCAST:
                if wparam == PBT_APMSUSPEND:
                    self.callback("lock")      # mise en veille = comme un verrouillage
                elif wparam == PBT_APMRESUMESUSPEND:
                    self.callback("resume")    # réveil par l'utilisateur
                return 1
            if msg == WM_QUERYENDSESSION:
                return 1                   # ne jamais bloquer l'arrêt de Windows
            if msg == WM_ENDSESSION:
                if wparam:                 # la session se ferme réellement
                    self.callback("end")
                return 0
            if msg == WM_DESTROY:
                try:
                    win32ts.WTSUnRegisterSessionNotification(hwnd)
                except Exception:
                    pass
                win32gui.PostQuitMessage(0)
                return 0
        except Exception:
            log.exception("wndproc")
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

    def run(self):
        hinst = win32api.GetModuleHandle(None)
        wc = win32gui.WNDCLASS()
        wc.hInstance = hinst
        wc.lpszClassName = LISTENER_CLASS
        wc.lpfnWndProc = self._wndproc
        atom = win32gui.RegisterClass(wc)
        self.hwnd = win32gui.CreateWindow(atom, LISTENER_CLASS, 0, 0, 0, 0, 0,
                                          0, 0, hinst, None)
        win32ts.WTSRegisterSessionNotification(
            self.hwnd, getattr(win32ts, "NOTIFY_FOR_THIS_SESSION", 0))
        log.info("Écoute des événements de session démarrée")
        win32gui.PumpMessages()

    def stop(self):
        if self.hwnd:
            win32gui.PostMessage(self.hwnd, WM_CLOSE, 0, 0)


def wake_running(timeout: float = 5) -> bool:
    """Demande à l'exemplaire déjà lancé d'ouvrir sa fenêtre (il peut être encore en train de démarrer)."""
    end = time.monotonic() + timeout
    while not (hwnd := win32gui.FindWindow(LISTENER_CLASS, None)):
        if time.monotonic() >= end:
            return False
        time.sleep(0.1)
    # Sans cette autorisation, Windows laisserait la fenêtre derrière les autres.
    ctypes.windll.user32.AllowSetForegroundWindow(win32process.GetWindowThreadProcessId(hwnd)[1])
    win32gui.PostMessage(hwnd, WM_SHOW, 0, 0)
    return True


# --------------------------------------------------------------------------- #
# Notifications toast Windows (WinRT via PowerShell : aucune dépendance, aucun droit admin)
# --------------------------------------------------------------------------- #
AUMID = "Pointage"


def _register_aumid():
    """Associe le toast à Pointage (nom + icône) ; sans ça Windows l'attribue à PowerShell."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{AUMID}") as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_TITLE)
        winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, str(IMG_DIR / "icon.png"))


def toast(title: str, msg: str):
    from xml.sax.saxutils import escape
    _register_aumid()
    xml = (f"<toast><visual><binding template='ToastGeneric'><text>{escape(title)}</text>"
           f"<text>{escape(msg)}</text></binding></visual></toast>").replace("'", "''")
    ps = ("[void][Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];"
          "[void][Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom.XmlDocument,ContentType=WindowsRuntime];"
          f"$x=New-Object Windows.Data.Xml.Dom.XmlDocument;$x.LoadXml('{xml}');"
          f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{AUMID}')"
          ".Show([Windows.UI.Notifications.ToastNotification]::new($x))")
    subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-Command", ps],
                     creationflags=subprocess.CREATE_NO_WINDOW)


class TrayIcon(pystray.Icon):
    """pystray charge l'icône en 32 px, que Windows réduit ensuite (flou) : on charge la taille exacte."""
    def _assert_icon_handle(self):
        if not self._icon_handle:
            self._icon_handle = load_icon(win32api.GetSystemMetrics(win32con.SM_CXSMICON)) or None
        super()._assert_icon_handle()

    def _message(self, code, flags, **kwargs):
        """Comme pystray, mais rend le résultat de Windows, que pystray ignore."""
        return bool(win32.Shell_NotifyIcon(code, win32.NOTIFYICONDATAW(
            cbSize=ctypes.sizeof(win32.NOTIFYICONDATAW), hWnd=self._hwnd, hID=id(self), uFlags=flags, **kwargs)))

    def restore(self) -> bool:
        """Remet l'icône si Windows l'a perdue (pystray ne réessaie jamais). Vrai si elle a été remise."""
        if not self.visible or self._message(win32.NIM_MODIFY, win32.NIF_TIP, szTip=self.title):
            return False
        self._show()
        return self._message(win32.NIM_MODIFY, win32.NIF_TIP, szTip=self.title)


# --------------------------------------------------------------------------- #
# Application
# --------------------------------------------------------------------------- #
class App:
    def __init__(self):
        self.store = Store()
        self.store.notify = self._notify
        self.window = KokuriWindow(self.store)
        self.listener = SessionListener(self._session_event)
        self.stop_evt = threading.Event()
        self.icon = TrayIcon("Pointage", self._make_icon(), APP_TITLE, self._menu())

    # -- événements Windows ---------------------------------------------------- #
    def _session_event(self, kind: str):
        if kind == "show":
            log.info("Relance : ouverture de la fenêtre")
            self.open_window()
            return
        if kind == "resume":
            # Réveil de veille : si Windows n'affiche pas l'écran de verrouillage, aucun « unlock »
            # ne viendra -> on le simule. Sinon le vrai « unlock » suivra.
            threading.Timer(5, lambda: desktop_locked() or self._session_event("unlock")).start()
            return
        now = datetime.now()
        log.info("Événement session : %s", kind)
        {"lock": self.store.on_lock, "unlock": self.store.on_unlock,
         "end": self.store.on_end_session}[kind](now)

    def _heartbeat_loop(self):
        while not self.stop_evt.wait(60):
            now = datetime.now()
            try:
                if self.icon.restore():
                    log.warning("icône de notification perdue, remise")
            except Exception:
                log.exception("icône")
            try:
                self.store.heartbeat(now)
                for msg in self.store.reminders(now):
                    self._notify(msg)
                self.icon.title = f"{APP_TITLE} — {fmt_dur(self.store.day_worked(now.date(), now))} aujourd'hui"
            except Exception:
                log.exception("heartbeat")

    # -- mise à jour automatique ----------------------------------------------- #
    def _update_loop(self):
        while not self.stop_evt.wait(60):
            try:
                self._update(datetime.now())
            except Exception:
                log.exception("mise à jour")

    def _update(self, now: datetime):
        st, upd = self.store, pointage_update
        upd.check(st, now)
        new = upd.available(st.cfg)
        if not new:
            return
        ver, failed = new["version"], None
        if st.cfg.get("update_tried") == ver:       # déjà tentée, et on tourne encore sur l'ancienne
            failed = "n'a pas pu s'installer"
        elif not installed_by_msi():
            failed = "est disponible"
        elif not upd.safe_moment(st, now) or desktop_locked():
            return
        else:
            try:
                msi = upd.download(new, st.dir / "maj")
            except ValueError as ex:
                log.error("mise à jour refusée : %s", ex)
                failed = "n'a pas pu être vérifiée"
            else:
                self.window.post(lambda: self._install(msi, ver))
        if failed and upd.once(st, "update_told", ver):
            self._notify(f"La version {ver} {failed}. Vous pouvez la télécharger depuis les Réglages.")

    def _install(self, msi: Path, ver: str):
        """Dans le thread de la fenêtre : on n'interrompt pas quelqu'un qui s'en sert, nouvel essai dans une minute."""
        if self.window.root.state() != "withdrawn" or not pointage_update.safe_moment(self.store, datetime.now()):
            return
        if pointage_update.once(self.store, "update_tried", ver):       # une seule tentative par version
            log.info("Installation de la version %s", ver)
            pointage_update.install(msi, launch_command(), autostart_enabled())
            self.quit()

    def _notify(self, msg: str):
        """Vraie notification Windows (toast, centre de notifications) ; repli sur la bulle pystray."""
        try:
            toast(APP_TITLE, msg)
        except Exception:
            log.exception("toast")
            try:
                self.icon.notify(msg, APP_TITLE)
            except Exception:
                log.exception("notification")

    # -- tray ------------------------------------------------------------------ #
    @staticmethod
    def _make_icon() -> Image.Image:
        try:
            return Image.open(IMG_DIR / "icon-tray.png").convert("RGBA")
        except OSError:
            return Image.new("RGBA", (64, 64), (139, 92, 246, 255))

    def _menu(self):
        Item, Menu = pystray.MenuItem, pystray.Menu
        labels = api.SLOT_NAMES
        return Menu(
            Item(f"Ouvrir {APP_TITLE}", lambda i: self.open_window(), default=True),
            Item("Pointer maintenant", Menu(*[
                Item(labels[s], lambda i, s=s: self.tray_punch(s)) for s in SLOTS])),
            Item("Statut du jour", Menu(
                *[Item(lab, lambda i, t=t: api.set_type(self.store, {"type": t}), radio=True,
                       checked=lambda i, t=t: self.store.day_type(date.today()) == t)
                  for t, lab in DAY_TYPES.items()],
                Menu.SEPARATOR,
                *[Item(f"Toute la semaine : {lab}", lambda i, t=t: api.set_type(self.store, {"type": t, "week": True}))
                  for t, lab in DAY_TYPES.items()])),
            Item("Archives", lambda i: self.open_window("history")),
            Menu.SEPARATOR,
            Item("Ouvrir le dossier des données / logs", lambda i: os.startfile(self.store.dir)),
            Item("Réglages…", lambda i: self.open_window("settings")),
            Item("Lancer au démarrage de Windows", lambda i: self.toggle_autostart(),
                 checked=lambda i: autostart_enabled()),
            Menu.SEPARATOR,
            Item("Quitter", lambda i: self.quit()),
        )

    def tray_punch(self, slot: str):
        r = api.punch(self.store, {"slot": slot})
        if "exists" in r:
            self._notify(f"« {r['label']} » est déjà pointée à {r['exists']}. Ouvrez {APP_TITLE} pour la remplacer.")

    def toggle_autostart(self):
        try:
            set_autostart(not autostart_enabled())
        except OSError:
            log.exception("démarrage auto")
            self._notify("Impossible de modifier le démarrage automatique.")

    # -- fenêtre --------------------------------------------------------------- #
    def open_window(self, route: str = ""):
        self.window.open(route)

    def quit(self):
        self.window.quit()                          # rend la main à run()

    def run(self):
        self.store.on_start(datetime.now())
        if self.store.cfg.get("update_tried") == pointage_update.VERSION:
            pointage_update.clean(self.store.dir / "maj")
            if pointage_update.once(self.store, "update_told", pointage_update.VERSION):
                self._notify(f"{APP_TITLE} a été mis à jour : version {pointage_update.VERSION}.")
        self.listener.start()
        threading.Thread(target=self._heartbeat_loop, name="Heartbeat", daemon=True).start()
        threading.Thread(target=self._update_loop, name="Update", daemon=True).start()
        self.icon.run_detached()                    # l'icône a son propre thread, la fenêtre garde le principal
        self.window.run()                           # bloque jusqu'à « Quitter »
        self.stop_evt.set()
        self.store.heartbeat(datetime.now())
        self.listener.stop()
        self.icon.stop()


def main():
    # Une seule instance par session
    mutex = win32event.CreateMutex(None, False, "Local\\Pointage_SingleInstance")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        wake_running()
        return
    handler = RotatingFileHandler(app_dir() / "pointage.log", maxBytes=200_000,
                                  backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    try:
        App().run()
    except Exception:
        log.exception("crash")
    del mutex


if __name__ == "__main__":
    main()
