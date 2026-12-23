# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""
pointage_ui.py - Fenêtre native (Tkinter), fichier identique dans Kokuri et ShadowTick.

Nom, couleurs et vocabulaire propres à l'appli : APP_TITLE, APP_ID, THEME et WORDS de pointage_api.

Affiche le modèle de vue de pointage_api et appelle ses actions directement : ni serveur, ni navigateur.
Tkinter n'aime qu'un seul thread : tout ce qui vient d'ailleurs (icône de notification) passe par post().
"""
from __future__ import annotations

import math
import ctypes
import logging
import os
import queue
import sys
import tkinter as tk
import webbrowser
from datetime import date
from pathlib import Path
from tkinter import colorchooser, filedialog, messagebox, ttk

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageTk

import pointage_api as api
from pointage_core import DAY_TYPES, SLOTS, Store, fmt_pauses

log = logging.getLogger("pointage")

APP_TITLE, WORDS = api.APP_TITLE, api.WORDS
HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
IMG_DIR = HERE / "img"
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

BG, CARD, CARD2, FIELD, LINE, FG, MUTED, GOOD = (
    api.THEME[k] for k in ("bg", "card", "card2", "field", "line", "fg", "muted", "good"))
GLOW = api.THEME.get("glow", False)          # lueurs et dégradés (ShadowTick)
BAD, WARN = "#ff4d6d", "#fbbf24"
GAUGE_W = 456


def load_icon(size: int) -> int:
    """Icône de l'appli à la taille exacte demandée : Windows n'a rien à redimensionner, donc pas de flou."""
    load = ctypes.windll.user32.LoadImageW
    load.restype = ctypes.c_void_p
    return load(None, str(HERE / "pointage.ico"), 1, size, size, 0x10)       # IMAGE_ICON, LR_LOADFROMFILE


def mix(a: str, b: str, t: float) -> str:
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(ImageColor.getrgb(a), ImageColor.getrgb(b)))


def luminance(color: str) -> float:
    """Luminance relative (WCAG), de 0 (noir) à 1 (blanc)."""
    r, g, b = ((c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4) for c in (x / 255 for x in ImageColor.getrgb(color)[:3]))
    return .2126 * r + .7152 * g + .0722 * b


def on_accent(color: str) -> str:
    """Couleur du texte posé sur `color` : blanc, ou sombre si la couleur est claire."""
    return BG if luminance(color) > .4 else "#ffffff"


def visible(color: str) -> str:
    """`color` telle quelle ; éclaircie seulement si elle se perd dans le fond sombre (contraste sous 3)."""
    while (luminance(color) + .05) / (luminance(CARD) + .05) < 3:
        color = mix(color, "#ffffff", .1)
    return color


def long_date(d: date) -> str:
    return f"{JOURS[d.weekday()].capitalize()} {d.day} {api.MOIS[d.month - 1]} {d.year}"


class KokuriWindow:
    def __init__(self, store: Store):
        self.st = store
        self.jobs: queue.SimpleQueue = queue.SimpleQueue()
        self.view = "today"
        self.clip: date | None = None            # jour copié
        self.toast_id = None
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)      # texte net au-delà de 100 %
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(api.APP_ID)
        except (AttributeError, OSError):
            pass
        self.root = r = tk.Tk(className=APP_TITLE)
        r.withdraw()
        r.title(APP_TITLE)
        r.configure(bg=BG)
        r.iconbitmap(default=str(HERE / "pointage.ico"))
        r.protocol("WM_DELETE_WINDOW", r.withdraw)               # fermer = cacher, l'appli continue
        r.report_callback_exception = self._on_error
        r.bind_class("TButton", "<Return>", lambda e: (e.widget.invoke(), "break")[1])
        r.bind("<MouseWheel>", self._wheel)
        self.scale = r.winfo_fpixels("1i") / 96
        self.images: dict[str, ImageTk.PhotoImage] = {}
        self.icon = self._photo("icon.png", 40)
        self.logo = self._photo("logo.jpg", 214)
        self.style = ttk.Style(r)
        self.style.theme_use("clam")
        self.views: dict[str, tk.Widget] = {}
        self._rebuild()
        self._dark_title(r)
        self._pump()
        self._tick()

    # -- cycle de vie ------------------------------------------------------------------------ #
    def post(self, fn):
        """Exécute fn dans le thread de la fenêtre (appelable depuis n'importe quel thread)."""
        self.jobs.put(fn)

    def _pump(self):
        try:
            while True:
                self.jobs.get_nowait()()
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self._pump)

    def _tick(self):
        try:
            if self.view == "today" and self.root.state() != "withdrawn":
                self.refresh()
        finally:
            self.root.after(1000, self._tick)

    def run(self):
        self.root.mainloop()

    def quit(self):
        self.post(self.root.quit)

    def open(self, route: str = ""):
        self.post(lambda: self._open(route or "today"))

    def _open(self, route: str):
        r = self.root
        first = r.state() == "withdrawn"
        if not r.grab_current():                 # une boîte de dialogue ouverte garde la main
            self.show(route)
        if first and not getattr(self, "placed", False):
            self.placed = True
            r.update_idletasks()
            r.geometry(f"+{(r.winfo_screenwidth() - r.winfo_reqwidth()) // 2}+{self.px(60)}")
        r.deiconify()
        # Barre des tâches : elle affiche 24 px (à 100 %) mais réduit sinon l'icône de 32.
        if not hasattr(self, "task_icon"):
            self.task_icon = load_icon(self.px(24))
        if self.task_icon:
            hwnd = ctypes.windll.user32.GetParent(r.winfo_id())
            ctypes.windll.user32.SendMessageW(ctypes.c_void_p(hwnd), 0x80, 1, ctypes.c_void_p(self.task_icon))
        r.lift()
        (r.grab_current() or r).focus_force()

    def _on_error(self, _exc, val, tb):
        if isinstance(val, (api.ApiError, OSError)):
            self.toast(str(val), "error")
        else:
            log.error("interface", exc_info=(type(val), val, tb))
            self.toast("Erreur interne (détails dans pointage.log)", "error")

    # -- apparence --------------------------------------------------------------------------- #
    def px(self, n: float) -> int:
        return round(n * self.scale)

    def _photo(self, name: str, width: int) -> ImageTk.PhotoImage:
        im = Image.open(IMG_DIR / name)
        w = self.px(width)
        return ImageTk.PhotoImage(im.resize((w, round(w * im.height / im.width)), Image.LANCZOS), master=self.root)

    def _gear(self, size: int) -> ImageTk.PhotoImage:
        """Engrenage dessiné en vectoriel, à la taille de l'écran (Tk 8.6 n'affiche pas les SVG)."""
        n = self.px(size) * 8
        mask, c = Image.new("L", (n, n)), n / 2
        d = ImageDraw.Draw(mask)
        at = lambda deg, r: (c + r * n * math.cos(math.radians(deg)), c + r * n * math.sin(math.radians(deg)))
        for k in range(8):
            d.polygon([at(k * 45 + a, r) for a, r in ((-15, .34), (-9, .49), (9, .49), (15, .34))], fill=255)
        for r, fill in ((.37, 255), (.17, 0)):
            d.ellipse((c - r * n, c - r * n, c + r * n, c + r * n), fill=fill)
        im = Image.new("RGB", (n, n), FG)
        im.putalpha(mask)
        self.images["gear"] = ImageTk.PhotoImage(im.resize((n // 8, n // 8), Image.LANCZOS), master=self.root)
        return self.images["gear"]

    def _shape(self, name: str, radius: int, fill: str, line: str, bottom: str = "", glow: str = "") -> str:
        """Rectangle arrondi étirable (image 9 cases) ; `bottom` : dégradé vertical, `glow` : lueur intérieure.
        Le redessiner met à jour les widgets existants."""
        r = self.px(radius)
        w, h = 2 * r + 40, 2 * r + (2 if bottom else 40)         # un dégradé ne s'étire pas en hauteur
        box, big = (0, 0, w * 4 - 1, h * 4 - 1), (w * 4, h * 4)
        mask = Image.new("L", big)
        ImageDraw.Draw(mask).rounded_rectangle(box, r * 4, 255)
        im = Image.new("RGB", big, fill)
        if bottom:
            im = self._gradient([fill, bottom], h * 4, w * 4).transpose(Image.ROTATE_270)
        if glow:
            halo = Image.new("L", big)
            ImageDraw.Draw(halo).rounded_rectangle(box, r * 4, None, 150, self.px(5) * 4)
            im.paste(glow, (0, 0), halo.filter(ImageFilter.GaussianBlur(self.px(5) * 4)))
        ImageDraw.Draw(im).rounded_rectangle(box, r * 4, None, line, max(4, self.px(1) * 4))
        im.putalpha(mask)
        im = im.resize((w, h), Image.LANCZOS)
        if name in self.images:
            self.images[name].paste(im)
        else:
            self.images[name] = ImageTk.PhotoImage(im, master=self.root)
        return str(self.images[name])

    @staticmethod
    def _gradient(colors: list[str], w: int, h: int) -> Image.Image:
        im = Image.new("RGB", (len(colors), 1))
        for i, c in enumerate(colors):
            im.putpixel((i, 0), ImageColor.getrgb(c))
        return im.resize((w, h), Image.BILINEAR)

    def _element(self, name: str, radius: int, *states):
        """states : [(nom d'image, état ttk ou None), ...], la première est l'image normale."""
        if name in self.style.element_names():
            return
        r = self.px(radius)
        self.style.element_create(name, "image", str(self.images[states[0][0]]),
                                  *[(st, str(self.images[im])) for im, st in states[1:]],
                                  border=r, padding=0, width=2 * r, height=2 * r, sticky="nsew")

    def _skin(self):
        """Tous les styles ttk ; rejoué quand la couleur d'accent change."""
        a = self.accent = self.st.cfg.get("accent") or api.THEME["accent"]
        self.accent2 = api.THEME.get("accent2") or visible(a)
        self.accent3 = api.THEME.get("accent3") or self.accent2
        on = on_accent(a)
        s, sh = self.style, self._shape
        sh("card", 18, CARD, LINE)
        sh("hero", 18, CARD, mix(LINE, a, .6) if GLOW else LINE, glow=a if GLOW else "")
        sh("tile", 14, CARD2, LINE)
        sh("btn", 17, CARD2, LINE), sh("btn-hi", 17, CARD2, a), sh("btn-off", 17, CARD, CARD2)
        top, bottom = (mix(a, self.accent2, .4), self.accent3) if GLOW else (a, a)
        sh("pri", 17, top, mix(top, bottom, .5), bottom), sh("pri-hi", 17, top, "#ffffff", bottom)
        sh("badge", 12, CARD2, LINE), sh("badge-on", 12, top, self.accent2, bottom)
        sh("field", 9, FIELD, LINE), sh("field-hi", 9, FIELD, a)
        self._element("Card.border", 18, ("card", None))
        self._element("Hero.border", 18, ("hero", None))
        self._element("Tile.border", 14, ("tile", None))
        self._element("Btn.border", 17, ("btn", None), ("btn-off", "disabled"), ("btn-hi", "active"), ("btn-hi", "focus"))
        self._element("Pri.border", 17, ("pri", None), ("pri-hi", "active"), ("pri-hi", "focus"))
        self._element("Badge.border", 12, ("badge", None))
        self._element("BadgeOn.border", 12, ("badge-on", None))
        self._element("Field.border", 9, ("field", None), ("field-hi", "focus"))

        s.configure(".", background=BG, foreground=FG, font=("Segoe UI", 10), bordercolor=LINE, darkcolor=CARD,
                    lightcolor=CARD, troughcolor=BG, selectbackground=a, selectforeground=on,
                    insertcolor=FG, focuscolor=self.accent2)
        for n in ("Card", "Hero", "Tile"):
            s.layout(f"{n}.TFrame", [(f"{n}.border", {"sticky": "nsew"})])
        for n, el in (("TButton", "Btn"), ("Primary.TButton", "Pri")):
            s.layout(n, [(f"{el}.border", {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [("Button.label", {"sticky": "nsew"})]})]})])
            s.configure(n, padding=(self.px(14), self.px(6)), anchor="center", background=BG)
            s.map(n, background=[], foreground=[("disabled", MUTED)])
        s.configure("Primary.TButton", foreground=on, font=("Segoe UI Semibold", 10))
        s.configure("Danger.TButton", foreground=BAD)
        s.configure("Icon.TButton", padding=self.px(8))
        for n, el, fg in (("Badge", "Badge", MUTED), ("On.Badge", "BadgeOn", on), ("Pause.Badge", "Badge", WARN),
                          ("Info.Badge", "Badge", self.accent2)):
            s.layout(f"{n}.TLabel", [(f"{el}.border", {"sticky": "nsew", "children": [
                ("Label.padding", {"sticky": "nsew", "children": [("Label.label", {"sticky": "nsew"})]})]})])
            s.configure(f"{n}.TLabel", foreground=fg, background=BG, padding=(self.px(10), self.px(2)),
                        font=("Segoe UI", 8, "bold"))
        s.layout("TEntry", [("Field.border", {"sticky": "nsew", "children": [
            ("Entry.padding", {"sticky": "nsew", "children": [("Entry.textarea", {"sticky": "nsew"})]})]})])
        s.configure("TEntry", padding=(self.px(10), self.px(6)), background=BG)
        s.configure("Card.TEntry", background=CARD)
        s.map("TEntry", foreground=[("readonly", MUTED)], background=[("readonly", BG)])
        s.configure("TCombobox", fieldbackground=FIELD, background=CARD2, arrowcolor=FG, padding=self.px(5))
        s.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)],
              background=[("active", LINE)], bordercolor=[("focus", a)],
              selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", FG)])
        for k, v in (("background", CARD), ("foreground", FG), ("selectBackground", a), ("selectForeground", on), ("font", "{Segoe UI} 10")):
            self.root.option_add(f"*TCombobox*Listbox.{k}", v)
        s.configure("TCheckbutton", indicatorbackground=FIELD, indicatorforeground="#ffffff")
        s.map("TCheckbutton", background=[], indicatorbackground=[("selected", a)])
        s.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=FG, borderwidth=0,
                    rowheight=self.px(30))
        s.map("Treeview", background=[("selected", mix(CARD, a, .3))], foreground=[])
        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nsew"})])
        s.configure("Treeview.Heading", background=CARD2, foreground=MUTED, font=("Segoe UI", 8, "bold"),
                    relief="flat", padding=self.px(6))
        s.map("Treeview.Heading", background=[("active", CARD2)])
        s.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("Vertical.Scrollbar.thumb", {"expand": True, "sticky": "nsew"})]})])
        s.configure("TScrollbar", gripcount=0, background=LINE, arrowcolor=MUTED, troughcolor=BG, bordercolor=BG)
        s.map("TScrollbar", background=[("disabled", BG), ("active", MUTED)])

    def _rebuild(self):
        self._skin()
        for v in self.views.values():
            v.destroy()
        self.views = {"today": self._build_today(), "history": self._build_history(), "settings": self._build_settings()}
        self.toast_lab = ttk.Label(self.root, style="Info.Badge.TLabel", font=("Segoe UI", 10),
                                   padding=(self.px(16), self.px(7)), wraplength=self.px(380))

    def _dark_title(self, win):
        try:
            win.update_idletasks()
            on = ctypes.c_int(1)
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 20, ctypes.byref(on), 4)
        except (AttributeError, OSError):
            pass

    def _label(self, parent, text="", fg=FG, size=10, bold=False, bg=None, **kw) -> tk.Label:
        return tk.Label(parent, text=text, fg=fg, bg=bg or BG, justify=kw.pop("justify", "left"), padx=0, pady=0, bd=0,
                        font=("Segoe UI", size, "bold" if bold else "normal"), **kw)

    def _button(self, parent, text, command, style="TButton") -> ttk.Button:
        return ttk.Button(parent, text=text, command=command, style=style)

    def toast(self, msg: str, kind: str = "info"):
        if self.toast_id:
            self.root.after_cancel(self.toast_id)
        self.toast_lab.configure(text=msg, foreground=BAD if kind == "error" else FG)
        self.toast_lab.place(relx=.5, rely=1, y=-self.px(12), anchor="s")
        self.toast_lab.lift()
        self.toast_id = self.root.after(9000 if kind == "error" else 4500, self.toast_lab.place_forget)

    def confirm(self, msg: str, parent=None) -> bool:
        return messagebox.askokcancel(APP_TITLE, msg, parent=parent or self.root, icon="warning", default="cancel")

    # -- navigation -------------------------------------------------------------------------- #
    def show(self, view: str):
        r = self.root
        for v in self.views.values():
            v.pack_forget()
        self.view = view
        self.views[view].pack(fill="both", expand=True)
        {"today": self.refresh, "history": self.load_history, "settings": self.load_settings}[view]()
        if r.state() == "zoomed":
            return
        r.geometry("")                           # taille naturelle de l'écran affiché
        r.update_idletasks()
        w, h = {"today": (r.winfo_reqwidth(), r.winfo_reqheight()), "history": (self.px(1040), self.px(660)),
                "settings": (self.px(520), self.px(760))}[view]
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight() - self.px(90)       # barres de titre et des tâches
        w, h = min(w, sw), min(h, sh)
        r.geometry(f"{w}x{h}+{max(0, min(r.winfo_x(), sw - w))}+{max(0, min(r.winfo_y(), sh - h))}")

    def _header(self, parent, title: str) -> tk.Frame:
        top = tk.Frame(parent, bg=BG)
        top.pack(fill="x", pady=(0, self.px(12)))
        self._button(top, "← Retour", lambda: self.show("today")).pack(side="left")
        self._label(top, title, size=14, bold=True).pack(side="left", padx=self.px(12))
        return top

    # -- écran « Aujourd'hui » --------------------------------------------------------------- #
    def _build_today(self) -> tk.Frame:
        px, lab = self.px, self._label
        outer = tk.Frame(self.root, bg=BG)
        v = tk.Frame(outer, bg=BG)
        v.pack(padx=px(16), pady=px(16))
        self.t = t = {}

        top = tk.Frame(v, bg=BG)
        top.pack(fill="x", pady=(0, px(12)))
        tk.Label(top, image=self.icon, bg=BG, bd=0).pack(side="left", padx=(0, px(10)))
        gear = self._button(top, "Paramètres", lambda: self.show("settings"), "Icon.TButton")
        gear.configure(image=self._gear(18), compound="image")
        gear.pack(side="right", padx=(px(8), 0))
        t["badge"] = ttk.Label(top, style="Badge.TLabel")
        t["badge"].pack(side="right", padx=(px(8), 0))
        box = tk.Frame(top, bg=BG)
        box.pack(side="left")
        t["date"] = lab(box, size=12, bold=True)
        t["date"].pack(anchor="w")
        t["sub"] = lab(box, fg=MUTED, size=8)
        t["sub"].pack(anchor="w")

        hero = ttk.Frame(v, style="Hero.TFrame", padding=(px(18), px(14)))
        hero.pack(fill="x", pady=(0, px(10)))
        row = tk.Frame(hero, bg=CARD)
        row.pack(anchor="w")
        t["chrono"] = tk.Label(row, bg=CARD, bd=0)
        t["chrono"].pack(side="left")
        t["goal"] = lab(row, fg=MUTED, size=12, bg=CARD)
        t["goal"].pack(side="left", anchor="s", padx=px(10), pady=(0, px(8)))
        t["gauge"] = tk.Canvas(hero, width=px(GAUGE_W), height=px(48), bg=CARD, bd=0, highlightthickness=0)
        t["gauge"].pack(anchor="w", pady=(px(4), 0))
        t["info"] = lab(hero, bg=CARD, wraplength=px(GAUGE_W))
        t["info"].pack(anchor="w")

        tiles = tk.Frame(v, bg=BG)
        tiles.pack(fill="x", pady=(0, px(8)))
        t["tiles"] = {}
        for i, k in enumerate(SLOTS):
            f = ttk.Frame(tiles, style="Tile.TFrame", padding=(px(12), px(8)))
            f.grid(row=0, column=i, sticky="nsew", padx=(px(8) if i else 0, 0))
            tiles.columnconfigure(i, weight=1, uniform="t")
            f.columnconfigure(0, weight=1)
            lab(f, api.SLOT_NAMES[k], fg=MUTED, size=9, bg=CARD2).grid(row=0, column=0, sticky="w")
            mark = lab(f, fg=self.accent2, size=9, bg=CARD2)
            mark.grid(row=0, column=1, sticky="e")
            val = lab(f, size=13, bold=True, bg=CARD2)
            val.grid(row=1, column=0, columnspan=2, sticky="w")
            t["tiles"][k] = (mark, val)
        t["pauses"] = lab(v, fg=MUTED, size=9, wraplength=px(450))

        stats = tk.Frame(v, bg=BG)
        stats.pack(fill="x", pady=(0, px(8)))
        t["stats_row"] = stats
        t["stats"] = {}
        for i, (k, name) in enumerate((("week", "SEMAINE"), ("month", "MOIS"), ("bal", WORDS["balance"].upper()))):
            f = ttk.Frame(stats, style="Card.TFrame", padding=(px(14), px(10)))
            f.grid(row=0, column=i, sticky="nsew", padx=(px(8) if i else 0, 0))
            stats.columnconfigure(i, weight=1, uniform="s")
            lab(f, name, fg=MUTED, size=8, bold=True, bg=CARD).pack(anchor="w")
            val, sub = lab(f, size=15, bold=True, bg=CARD), lab(f, fg=MUTED, size=9, bg=CARD)
            val.pack(anchor="w")
            sub.pack(anchor="w")
            t["stats"][k] = (val, sub)

        t["presence"] = lab(v, fg=MUTED, size=9, wraplength=px(450))
        t["presence"].pack(anchor="w")
        t["warn"] = lab(v, fg=WARN, size=9, wraplength=px(450))
        t["warn"].pack(anchor="w")

        act = tk.Frame(v, bg=BG)
        act.pack(fill="x", pady=(px(8), 0))
        punch = [(api.SLOT_NAMES[k], lambda k=k: self.punch(k)) for k in SLOTS]
        status = [(n, lambda k=k: self.set_type(k, False)) for k, n in DAY_TYPES.items()] + [None] + \
                 [(f"Toute la semaine : {n}", lambda k=k: self.set_type(k, True)) for k, n in DAY_TYPES.items()]
        self._menu_button(act, WORDS["punch"] + " ▾", punch, "Primary.TButton").pack(side="left", padx=(0, px(8)))
        self._menu_button(act, WORDS["status"] + " ▾", status).pack(side="left", padx=(0, px(8)))
        self._button(act, WORDS["edit"] + "…", lambda: self.edit_day(date.today())).pack(side="left", padx=(0, px(8)))
        self._button(act, "Archives", lambda: self.show("history")).pack(side="left")
        return outer

    def _menu_button(self, parent, text, items, style="TButton") -> ttk.Button:
        m = tk.Menu(parent, tearoff=0, bg=CARD, fg=FG, activebackground=self.accent, activeforeground=on_accent(self.accent),
                    bd=0, font=("Segoe UI", 10))
        for it in items:
            m.add_command(label=it[0], command=it[1]) if it else m.add_separator()
        b = self._button(parent, text, lambda: m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height()), style)
        return b

    def refresh(self):
        s, t = api.snapshot(self.st), self.t
        c, w = s["config"], s["worked"]
        t["date"].configure(text=long_date(date.fromisoformat(s["date"])))
        t["sub"].configure(text=f"Journée type {c['day_start']}–{c['day_end']} · base {c['weekly_hours']:g} h / semaine")
        t["badge"].configure(text=s["status"]["label"].upper(), style={
            "poste": "On.Badge.TLabel", "pause": "Pause.Badge.TLabel", "attente": "Badge.TLabel",
            "termine": "Badge.TLabel"}.get(s["status"]["key"], "Info.Badge.TLabel"))
        self._draw_chrono(w)
        t["goal"].configure(text=f"/ {s['target']['text']}" if s["target"]["text"] else "")
        self._draw_gauge(s)
        t["info"].configure(text=s["info"]["text"], fg={"over": GOOD, "muted": MUTED}.get(s["info"]["tone"], FG))
        for k, (mark, val) in t["tiles"].items():
            sl = s["slots"][k]
            mark.configure(text="✎" if sl["manual"] else "◈" if sl["auto"] else "")
            val.configure(text=sl["value"] or "—", fg=FG if sl["value"] else MUTED)
        if s["pauses"]:
            t["pauses"].configure(text="Autres pauses : " + s["pauses"])
            t["pauses"].pack(anchor="w", pady=(0, self.px(8)), before=t["stats_row"])
        else:
            t["pauses"].pack_forget()
        wk, mo, ba = s["week"], s["month"], s["balance"]
        for k, val, sub in (("week", wk["worked"], f"sur {wk['target']}\nsolde {wk['balance']}"),
                            ("month", mo["worked"], f"objectif {mo['target']}\nsolde {mo['balance']}\n{mo['gain']}"),
                            ("bal", ba["live"], f"hier : {ba['before']}\n{ba['label']}")):
            t["stats"][k][0].configure(text=val)
            t["stats"][k][1].configure(text=sub)
        t["stats"]["bal"][0].configure(fg=GOOD if ba["sign"] > 0 else BAD)
        n = s["presence"]["counts"]
        t["presence"].configure(text=f"Présence {mo['name']} : {n['bureau']} j bureau · {n['cours']} j en cours · "
                                     f"{n['formation']} j formation · {n['conge']} j congé")
        t["warn"].configure(text="⚠ " + ", ".join(s["notes"]) if s["notes"] else "")

    def _draw_chrono(self, w: dict):
        big, small = (ImageFont.truetype("segoeuib.ttf", self.px(n)) for n in (41, 19))
        parts = [(txt, f, c) for n, u in ((str(w["h"]), "h"), (f"{w['m']:02d}", "m"), (f"{w['s']:02d}", "s"))
                 for txt, f, c in ((n, big, self.accent2), (u, small, self.accent if GLOW else self.accent2))]
        base, gap = self.px(43), self.px(2)
        im = Image.new("RGB", (round(sum(f.getlength(t) + gap for t, f, _ in parts)) + self.px(8), self.px(56)), CARD)
        for lit in ((True, False) if GLOW else (False,)):         # d'abord la lueur, puis le texte net
            d, x = ImageDraw.Draw(im), 0
            for txt, f, c in parts:
                if not lit or f is big:
                    d.text((x, base), txt, mix(CARD, self.accent, .9) if lit else c, f, anchor="ls")
                x += f.getlength(txt) + gap
            if lit:
                im = im.filter(ImageFilter.GaussianBlur(self.px(6)))
        self.chrono_img = ImageTk.PhotoImage(im, master=self.root)
        self.t["chrono"].configure(image=self.chrono_img)

    def _draw_gauge(self, s: dict):
        c, px = self.t["gauge"], self.px
        target, secs = s["target"]["seconds"], s["worked"]["seconds"]
        scale = max(target * 1.25, secs) or 1
        w, h, top = px(GAUGE_W) * 3, px(12) * 3, px(9) * 3         # dessiné en x3 puis réduit : bords lisses
        im = Image.new("RGB", (w, h + 2 * top), CARD)
        ImageDraw.Draw(im).rounded_rectangle((0, top, w - 1, top + h - 1), h // 2, CARD2)
        if secs > 0:
            fw = max(h, round(w * min(secs, scale) / scale))
            split = round(w * target / scale) if 0 < target < secs else fw          # au-delà de l'objectif
            fill = self._gradient([mix(GOOD, "#f59e0b", .6) if GLOW else GOOD, GOOD], fw, h)
            fill.paste(self._gradient([self.accent2, self.accent if GLOW else self.accent2, self.accent3], split, h), (0, 0))
            mask = Image.new("L", (fw, h))
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, fw - 1, h - 1), h // 2, 255)
            if GLOW:
                im.paste(fill, (0, top), mask)
                im = Image.blend(Image.new("RGB", im.size, CARD), im.filter(ImageFilter.GaussianBlur(px(4) * 3)), .9)
                ImageDraw.Draw(im).rounded_rectangle((fw - h, top, w - 1, top + h - 1), h // 2, CARD2)
            im.paste(fill, (0, top), mask)
        self.gauge_img = ImageTk.PhotoImage(im.resize((w // 3, im.height // 3), Image.LANCZOS), master=self.root)
        c.delete("all")
        c.create_image(0, 0, image=self.gauge_img, anchor="nw")
        if target > 0:
            x, d = px(GAUGE_W) * target / scale, px(4)
            c.create_line(x, px(4), x, px(25), fill=GOOD, width=px(2))
            c.create_polygon(x - d, px(4), x, px(4) - d, x + d, px(4), x, px(4) + d, fill=GOOD)
            c.create_text(min(x, px(GAUGE_W) - px(50)), px(35), text=f"{WORDS['goal'].upper()} {s['target']['text']}",
                          fill=GOOD if s["over"] else MUTED, font=("Segoe UI", 8, "bold"))

    def punch(self, slot: str):
        r = api.punch(self.st, {"slot": slot})
        if "exists" in r:
            if not self.confirm(f"« {r['label']} » est déjà pointé à {r['exists']}.\nLe remplacer par l'heure actuelle ?"):
                return
            api.punch(self.st, {"slot": slot, "force": True})
        self.toast(f"{api.SLOT_NAMES[slot]} : pointage enregistré")
        self.refresh()

    def set_type(self, typ: str, week: bool):
        api.set_type(self.st, {"type": typ, "week": week})
        self.refresh()

    # -- boîtes de dialogue ------------------------------------------------------------------ #
    def _dialog(self, title: str) -> tuple[tk.Toplevel, tk.Frame]:
        d = tk.Toplevel(self.root, bg=BG)
        d.withdraw()
        d.title(title)
        d.resizable(False, False)
        d.bind("<Escape>", lambda e: d.destroy())
        f = tk.Frame(d, bg=BG)
        f.pack(padx=self.px(20), pady=self.px(18))
        self._label(f, title, size=13, bold=True).pack(anchor="w", pady=(0, self.px(8)))
        return d, f

    def _run_dialog(self, d: tk.Toplevel, focus: tk.Widget):
        d.transient(self.root)
        self._dark_title(d)
        r = self.root
        x = r.winfo_rootx() + (r.winfo_width() - d.winfo_reqwidth()) // 2
        y = r.winfo_rooty() + (r.winfo_height() - d.winfo_reqheight()) // 3
        d.geometry(f"+{max(0, x)}+{max(0, y)}")
        d.deiconify()
        d.grab_set()
        focus.focus_set()

    def _field(self, parent, label: str, value: str = "", width: int = 34) -> ttk.Entry:
        self._label(parent, label, fg=MUTED, size=9).pack(anchor="w", pady=(self.px(6), self.px(2)))
        e = ttk.Entry(parent, width=width, font=("Segoe UI", 10))
        e.insert(0, value)
        e.pack(fill="x")
        return e

    def edit_day(self, d: date | None):
        known = d is not None and d in self.st.all_days()
        rec = self.st.get(d or date.today()) if known else None
        dlg, f = self._dialog(f"{WORDS['edit']} · {long_date(d)}" if d else "Ajouter un jour")
        px = self.px
        e_date = self._field(f, "Date (JJ/MM/AAAA)", f"{d or date.today():%d/%m/%Y}")
        if d:
            e_date.state(["readonly"])
        self._label(f, WORDS["status"], fg=MUTED, size=9).pack(anchor="w", pady=(px(6), px(2)))
        e_type = ttk.Combobox(f, values=list(DAY_TYPES.values()), state="readonly", font=("Segoe UI", 10))
        e_type.current(list(DAY_TYPES).index(rec["type"]) if rec else 0)
        e_type.pack(fill="x")
        grid = tk.Frame(f, bg=BG)
        grid.pack(fill="x")
        e_slots = {}
        for i, k in enumerate(SLOTS):
            cell = tk.Frame(grid, bg=BG)
            cell.grid(row=i // 2, column=i % 2, sticky="ew", padx=(px(12) if i % 2 else 0, 0))
            grid.columnconfigure(i % 2, weight=1)
            e_slots[k] = self._field(cell, api.SLOT_NAMES[k], (rec[k] or "")[:5] if rec else "", 14)
        e_pauses = self._field(f, "Autres pauses (ex. 15:00-15:20; 10:00-10:10)", fmt_pauses(rec["pauses"]) if rec else "")
        self._label(f, "Heures au format HH:MM, vide si non pointé. « En cours », « Formation » et « Congé » : "
                       "jour exclu des stats.", fg=MUTED, size=9, wraplength=px(380)).pack(anchor="w", pady=(px(8), 0))
        err = self._label(f, fg=BAD, size=9, wraplength=px(380))
        err.pack(anchor="w", pady=(px(4), 0))

        def done(msg):
            dlg.destroy()
            self.toast(msg)
            self.load_history() if self.view == "history" else self.refresh()

        def save(_=None):
            try:
                api.save_day(self.st, {"date": e_date.get(), "type": list(DAY_TYPES)[e_type.current()],
                                       "slots": {k: e.get() for k, e in e_slots.items()}, "pauses": e_pauses.get()})
            except api.ApiError as ex:
                err.configure(text=str(ex))
                return
            done("Journée enregistrée")

        def delete():
            if self.confirm(f"Supprimer le {d:%d/%m/%Y} ?", dlg):
                api.delete_day(self.st, {"date": d.isoformat()})
                done("Journée supprimée — « Annuler » dans les archives la rétablit")

        def copy():
            self.clip = d
            done(f"Jour du {d:%d/%m/%Y} copié")

        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x", pady=(px(12), 0))
        if known:
            self._button(bar, "Supprimer", delete, "Danger.TButton").pack(side="left", padx=(0, px(8)))
            self._button(bar, "Copier", copy).pack(side="left", padx=(0, px(24)))
        self._button(bar, "Enregistrer", save, "Primary.TButton").pack(side="right")
        self._button(bar, "Annuler", dlg.destroy).pack(side="right", padx=px(8))
        dlg.bind("<Return>", save)
        self._run_dialog(dlg, e_slots["arrivee"] if d else e_date)

    def paste_days(self):
        dlg, f = self._dialog("Coller sur une période")
        today = f"{date.today():%d/%m/%Y}"
        self._label(f, "Jour copié : " + long_date(self.clip), fg=MUTED, size=9).pack(anchor="w")
        e0, e1 = self._field(f, "Du (JJ/MM/AAAA)", today), self._field(f, "Au (JJ/MM/AAAA)", today)
        work = tk.BooleanVar(dlg, True)
        ttk.Checkbutton(f, text="Jours ouvrés seulement", variable=work).pack(anchor="w", pady=(self.px(10), 0))
        err = self._label(f, fg=BAD, size=9, wraplength=self.px(320))
        err.pack(anchor="w")

        def go(_=None):
            p = {"source": self.clip.isoformat(), "start": e0.get(), "end": e1.get(), "workdays_only": work.get()}
            try:
                r = self._confirm_overwrite(api.paste, p, dlg)
            except api.ApiError as ex:
                err.configure(text=str(ex))
                return
            if r:
                dlg.destroy()
                self.toast(f"{r['count']} jour(s) collé(s)")
                self.load_history()

        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x", pady=(self.px(12), 0))
        self._button(bar, "Coller", go, "Primary.TButton").pack(side="right")
        self._button(bar, "Annuler", dlg.destroy).pack(side="right", padx=self.px(8))
        dlg.bind("<Return>", go)
        self._run_dialog(dlg, e0)

    def leave_days(self):
        dlg, f = self._dialog("Poser des congés")
        today = f"{date.today():%d/%m/%Y}"
        self._label(f, "Jours ouvrés seulement (fériés et jours déjà pointés exclus). Payés comme une journée de bureau.",
                    fg=MUTED, size=9, wraplength=self.px(320)).pack(anchor="w")
        e0, e1 = self._field(f, "Du (JJ/MM/AAAA)", today), self._field(f, "Au (JJ/MM/AAAA)", today)
        err = self._label(f, fg=BAD, size=9, wraplength=self.px(320))
        err.pack(anchor="w")

        def go(_=None):
            try:
                r = api.leave(self.st, {"start": e0.get(), "end": e1.get()})
            except api.ApiError as ex:
                err.configure(text=str(ex))
                return
            dlg.destroy()
            self.toast(f"{r['count']} jour(s) de congé posé(s)")
            self.load_history()

        bar = tk.Frame(f, bg=BG)
        bar.pack(fill="x", pady=(self.px(12), 0))
        self._button(bar, "Poser", go, "Primary.TButton").pack(side="right")
        self._button(bar, "Annuler", dlg.destroy).pack(side="right", padx=self.px(8))
        dlg.bind("<Return>", go)
        self._run_dialog(dlg, e0)

    def _confirm_overwrite(self, action, p: dict, parent=None) -> dict | None:
        r = action(self.st, p)
        if "needs_confirm" not in r:
            return r
        if self.confirm(f"{r['needs_confirm']} jour(s) déjà pointé(s) seront écrasés. Continuer ?\n"
                        "(« Annuler » dans les archives permet de revenir en arrière.)", parent):
            return action(self.st, {**p, "confirm": True})
        return None

    # -- archives ---------------------------------------------------------------------------- #
    def _build_history(self) -> tk.Frame:
        px = self.px
        outer = tk.Frame(self.root, bg=BG)
        v = tk.Frame(outer, bg=BG)
        v.pack(fill="both", expand=True, padx=px(16), pady=px(16))
        top = self._header(v, "Archives")
        self.month = ttk.Combobox(top, state="readonly", width=20, font=("Segoe UI", 10), values=["Tous"])
        self.month.current(0)
        self.month.pack(side="right")
        self.month.bind("<<ComboboxSelected>>", lambda e: self.load_history())
        self._label(top, "Mois", fg=MUTED, size=9).pack(side="right", padx=px(8))
        self.months: list[dict] = []
        self.summary = ttk.Frame(v, style="Card.TFrame", padding=(px(18), px(10)))
        self.summary.pack(fill="x", pady=(0, px(10)))

        bar = tk.Frame(v, bg=BG)
        bar.pack(fill="x", pady=(0, px(10)))
        self._button(bar, "Ajouter un jour…", lambda: self.edit_day(None)).pack(side="left", padx=(0, px(8)))
        self.b_undo = self._button(bar, "Annuler", self.undo)
        self.b_undo.pack(side="left", padx=(0, px(8)))
        self.b_paste = self._button(bar, "Coller sur une période…", self.paste_days)
        self.b_paste.pack(side="left", padx=(0, px(8)))
        if hasattr(api, "leave"):
            self._button(bar, "Poser des congés…", self.leave_days).pack(side="left", padx=(0, px(8)))
        self._button(bar, "Importer CSV / .ics…", self.import_file).pack(side="left")
        self._menu_button(bar, "Exporter ▾", [("Tableau Excel", lambda: self.export("xlsx")),
                                              (f"Fichier CSV, à réimporter dans {APP_TITLE}", lambda: self.export("csv"))],
                          "Primary.TButton").pack(side="right")

        box = ttk.Frame(v, style="Card.TFrame", padding=px(10))
        box.pack(fill="both", expand=True)
        cols = [("date", "DATE", 125), ("type", WORDS["status"].upper(), 80)] + \
               [(k, api.SLOT_NAMES[k].upper(), 88) for k in SLOTS] + \
               [("pauses", "AUTRES PAUSES", 140), ("worked", "TRAVAILLÉ", 85), ("balance", "SOLDE", 75),
                ("notes", "REMARQUES", 190)]
        self.table = tb = ttk.Treeview(box, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for key, name, width in cols:
            side = "w" if key in ("date", "notes") else "center"
            tb.heading(key, text=name, anchor=side)
            tb.column(key, width=px(width), minwidth=px(50), anchor=side, stretch=key in ("pauses", "notes"))
        tb.tag_configure("off", foreground=self.accent2)
        tb.tag_configure("note", foreground=WARN)
        sb = ttk.Scrollbar(box, orient="vertical", command=tb.yview)
        tb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tb.pack(side="left", fill="both", expand=True)
        tb.bind("<ButtonRelease-1>", lambda e: self._edit_row(tb.identify_row(e.y))
                if tb.identify_region(e.x, e.y) == "cell" else None)
        tb.bind("<Return>", lambda e: self._edit_row(tb.focus()))
        self.empty = self._label(box, "Aucune journée enregistrée.", fg=MUTED, bg=CARD)
        return outer

    def _edit_row(self, iid: str):
        if iid:
            self.edit_day(date.fromisoformat(iid))

    def _month_key(self) -> str | None:
        i = self.month.current()
        return self.months[i - 1]["key"] if i > 0 else None

    def load_history(self):
        key = self._month_key()
        h = api.history(self.st, key)
        self.months = h["months"]
        self.month.configure(values=["Tous"] + [m["label"] for m in self.months])
        keys = [m["key"] for m in self.months]
        if key and key not in keys:              # dernier jour du mois supprimé : retour à la vue complète
            h, key = api.history(self.st), None
        self.month.current(keys.index(key) + 1 if key else 0)

        for w in self.summary.winfo_children():
            w.destroy()
        s, tone = h["summary"], lambda sign: GOOD if sign > 0 else BAD
        parts = [(s["title"], FG)]
        if "presence" in s:
            p = s["presence"]
            parts += [(f"Heures {s['worked']} sur {s['target']} ({s['balance']})", tone(s["sign"])), (f"Gain {s['gain']}", FG),
                      (f"{p['bureau']} j bureau · {p['cours']} en cours · {p['formation']} formation · {p['conge']} congé", MUTED)]
        else:
            parts += [(f"Semaine {s['week']}", FG), (f"Mois {s['month']}", FG), (f"{WORDS['balance']} {s['balance']}", tone(s["sign"]))]
        for i, (txt, fg) in enumerate(parts):
            self._label(self.summary, txt, fg=fg, size=10 if i else 11, bold=not i, bg=CARD).pack(
                side="left", padx=(0, self.px(22)))

        tb = self.table
        tb.delete(*tb.get_children())
        for r in h["rows"]:
            d = date.fromisoformat(r["date"])
            tb.insert("", "end", iid=r["date"], tags=("note",) if r["notes"] else ("off",) if r["type"] != "bureau" else (),
                      values=[f"{JOURS[d.weekday()][:3]}. {d:%d/%m/%Y}", r["type_label"], *r["slots"].values(),
                              r["pauses"], r["worked"], r["balance"], ", ".join(r["notes"])])
        self.empty.place_forget() if h["rows"] else self.empty.place(relx=.5, rely=.5, anchor="center")
        self.b_undo.state(["!disabled" if h["can_undo"] else "disabled"])
        self.b_paste.state(["!disabled" if self.clip else "disabled"])

    def undo(self):
        self.toast("Dernière action annulée" if api.undo(self.st)["ok"] else "Rien à annuler")
        self.load_history()

    def import_file(self):
        path = filedialog.askopenfilename(parent=self.root, title="Importer un CSV ou un calendrier .ics",
                                          filetypes=[("CSV ou calendrier", "*.csv *.ics")])
        if not path:
            return
        r = self._confirm_overwrite(api.import_csv, {"csv": Path(path).read_text("utf-8-sig", errors="replace")})
        if r:
            self.toast(f"{r['count']} jour(s) importé(s)" + (
                f", {r['skipped']} ignoré(s) ({r['errors'][0]})" if r["skipped"] else ""))
            self.load_history()

    def export(self, kind: str):
        key, name = self._month_key(), {"xlsx": "Classeur Excel", "csv": "CSV"}[kind]
        path = filedialog.asksaveasfilename(parent=self.root, title="Exporter", defaultextension=f".{kind}",
                                            initialfile=f"pointage_{key or 'complet'}.{kind}", filetypes=[(name, f"*.{kind}")])
        if not path:
            return
        data = api.export_csv(self.st, key) if kind == "csv" else \
            api.export_xlsx(self.st, key, accent=self.accent, on_accent=on_accent(self.accent))
        try:
            Path(path).write_bytes(data)
        except PermissionError:
            raise api.ApiError("Impossible d'écrire ce fichier. S'il est ouvert dans Excel, fermez-le puis réessayez.") from None
        self.toast("Export terminé")

    # -- réglages ---------------------------------------------------------------------------- #
    def _build_settings(self) -> tk.Frame:
        px = self.px
        outer = tk.Frame(self.root, bg=BG)
        v = tk.Frame(outer, bg=BG)
        v.pack(fill="both", expand=True, padx=px(16), pady=px(16))
        top = self._header(v, "Réglages")
        self._button(top, "Enregistrer", self.save_settings, "Primary.TButton").pack(side="right")
        self.set_canvas = c = tk.Canvas(v, bg=BG, bd=0, highlightthickness=0, width=px(470))
        sb = ttk.Scrollbar(v, orient="vertical", command=c.yview)
        c.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        c.pack(side="left", fill="both", expand=True, padx=(0, px(8)))
        self.set_body = b = tk.Frame(c, bg=BG)
        win = c.create_window(0, 0, window=b, anchor="nw")
        b.bind("<Configure>", lambda e: c.configure(scrollregion=c.bbox("all")))
        c.bind("<Configure>", lambda e: c.itemconfigure(win, width=e.width))
        return outer

    def _wheel(self, e):
        if self.view == "settings" and e.widget.winfo_toplevel() is self.root:
            self.set_canvas.yview_scroll(-e.delta // 120, "units")

    def load_settings(self):
        px, body = self.px, self.set_body
        for w in body.winfo_children():
            w.destroy()
        s = api.settings_get(self.st)
        self.fields: dict[str, tk.StringVar] = {}
        group, title = None, None
        for f in s["fields"]:
            if f["group"] != title:
                title = f["group"]
                group = ttk.Frame(body, style="Card.TFrame", padding=(px(18), px(12)))
                group.pack(fill="x", pady=(0, px(10)))
                group.columnconfigure(0, weight=1)
                self._label(group, title.upper(), fg=self.accent2, size=8, bold=True, bg=CARD).grid(
                    row=0, column=0, sticky="w", pady=(0, px(6)))
            var = self.fields[f["key"]] = tk.StringVar(self.root, f["value"])
            row, text = group.grid_size()[1], f["kind"] == "text"
            self._label(group, f["label"], size=9, bg=CARD, wraplength=px(270)).grid(
                row=row, column=0, sticky="w", pady=(px(4), 0 if text else px(4)))
            if f["kind"] == "color":
                b = tk.Button(group, textvariable=var, bg=f["value"], fg=on_accent(f["value"]), activebackground=f["value"],
                              activeforeground=on_accent(f["value"]), bd=0,
                              width=12, font=("Segoe UI", 10), command=lambda v=var: self._pick_color(v))
                self.color_btn = b
                b.grid(row=row, column=1, sticky="e")
                continue
            if f["kind"] == "check":
                tk.Checkbutton(group, variable=var, onvalue="1", offvalue="0", bg=CARD, fg=FG, activebackground=CARD,
                               activeforeground=FG, selectcolor=FIELD, bd=0, highlightthickness=0).grid(row=row, column=1, sticky="e")
                continue
            e = ttk.Entry(group, textvariable=var, style="Card.TEntry", width=12, font=("Segoe UI", 10),
                          justify="left" if text else "right")
            e.bind("<Return>", lambda _: self.save_settings())
            e.bind("<FocusIn>", lambda ev: self._scroll_to(ev.widget))
            if text:                             # messages : champ sur toute la largeur, sous son libellé
                e.grid(row=row + 1, column=0, columnspan=2, sticky="ew", pady=(px(2), px(4)))
            else:
                e.grid(row=row, column=1, sticky="e", pady=px(2))
        if s["smic_updated"]:
            self._label(body, f"SMIC vérifié le {date.fromisoformat(s['smic_updated']):%d/%m/%Y} "
                              "(mis à jour si vous le modifiez).", fg=MUTED, size=9).pack(anchor="w")
        tk.Label(body, image=self.logo, bg=BG, bd=0).pack(pady=(px(16), px(4)))
        self._label(body, f"Version {s['version']}", fg=MUTED, size=9).pack(pady=(0, px(12)))
        if s["update"]:
            self._button(body, f"Télécharger la version {s['update']['version']}", lambda: webbrowser.open(s["update"]["page"]), "Primary.TButton").pack(pady=(0, px(12)))
        self._button(body, "Conditions, confidentialité et licences",
                     lambda: os.startfile(HERE / "CONDITIONS.pdf")).pack(pady=(0, px(12)))
        self.set_canvas.yview_moveto(0)

    def _scroll_to(self, w: tk.Widget):
        """Garde visible le champ atteint au clavier (Tab)."""
        c, h = self.set_canvas, self.set_body.winfo_height()
        y = w.winfo_rooty() - self.set_body.winfo_rooty()
        if not c.canvasy(0) <= y <= c.canvasy(c.winfo_height()) - w.winfo_height():
            c.yview_moveto(max(0, y - c.winfo_height() // 2) / max(1, h))

    def _pick_color(self, var: tk.StringVar):
        col = colorchooser.askcolor(var.get(), parent=self.root, title="Couleur d'accent")[1]
        if col:
            var.set(col)
            self.color_btn.configure(bg=col, activebackground=col, fg=on_accent(col), activeforeground=on_accent(col))

    def save_settings(self):
        api.settings_set(self.st, {"values": {k: v.get() for k, v in self.fields.items()}})
        if self.st.cfg.get("accent", self.accent) != self.accent:
            self._rebuild()
            self.show("settings")
        else:
            self.load_settings()
        self.toast("Réglages enregistrés")
