# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""make-msi-ui.py - Fenêtre d'installation aux couleurs de l'appli : images, découpage du fond, pages des conditions.
Fichier identique dans Kokuri et ShadowTick. Lancé par le script de fabrication du MSI.

Boutons dessinés : FixedSize="yes" est indispensable dans ui.wxs, sinon Windows les entoure d'un cadre clair.
Positions lues dans ui.wxs, multiples de 3 (3 unités = 4 px)."""
import re
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import pointage_core
from pointage_api import APP_TITLE, THEME

W, H = 600, 400
UI, BIN = Path("msi/ui.wxs").read_text("utf-8"), []


def font(px, bold=False):
    return ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf", px)


def draw_base() -> Image.Image:
    """Fond sombre, halo d'accent, vrai logo fondu dans la partie gauche."""
    im = Image.new("RGB", (W, H), THEME["bg"])
    halo = Image.new("L", (W, H))
    ImageDraw.Draw(halo).ellipse((-60, 20, 330, 360), fill=95)
    im.paste(THEME["accent"], (0, 0), halo.filter(ImageFilter.GaussianBlur(60)))
    logo = Image.open("img/logo.jpg").convert("RGB")
    w = 250
    logo = logo.resize((w, round(w * logo.height / logo.width)), Image.LANCZOS)
    fade = Image.new("L", logo.size)
    ImageDraw.Draw(fade).rounded_rectangle((4, 4, logo.width - 5, logo.height - 5), 40, fill=255)
    at = (18, (H - logo.height) // 2)
    under = im.crop((*at, at[0] + logo.width, at[1] + logo.height))       # « éclaircir » : le fond noir du logo disparaît
    im.paste(ImageChops.lighter(under, logo), at, fade.filter(ImageFilter.GaussianBlur(4)))
    ImageDraw.Draw(im).rectangle((0, 0, W, 2), fill=THEME["accent"])
    return im


BASE = draw_base()
PLAIN = Image.new("RGB", (W, H), THEME["bg"])                   # pages sans logo : conditions, choix du dossier
ImageDraw.Draw(PLAIN).rectangle((0, 0, W, 2), fill=THEME["accent"])


def hole(dialog: str, control: str) -> tuple:
    """Place du contrôle, en unités MSI."""
    block = re.search(rf'<Dialog Id="{re.escape(dialog)}".*?</Dialog>', UI, re.S)[0]
    x, y, w, h = map(int, re.search(rf'Id="{control}" Type="\w+" X="(\d+)" Y="(\d+)" Width="(\d+)" Height="(\d+)"', block).groups())
    r = (x, y, x + w, y + h)
    assert not any(v % 3 for v in r), (dialog, control)
    return r


def shape(im: Image.Image, box: tuple, radius: int, fill: Image.Image | str, outline: str = ""):
    """Rectangle arrondi lissé."""
    k, (x0, y0, x1, y1) = 4, box
    w, h = x1 - x0, y1 - y0
    mask = Image.new("L", (w * k, h * k))
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle((0, 0, w * k - 1, h * k - 1), radius * k, fill=255)
    if outline:
        im.paste(outline, (x0, y0), mask.resize((w, h), Image.LANCZOS))
        mask.paste(0, (0, 0, w * k, h * k))
        d.rounded_rectangle((k, k, w * k - 1 - k, h * k - 1 - k), (radius - 1) * k, fill=255)
    im.paste(fill, (x0, y0), mask.resize((w, h), Image.LANCZOS))


def save(name: str, im: Image.Image, rect: tuple):
    """Découpe d'im (rect en unités MSI) : msi/ui-<name>.bmp, Binary Ui_<name>."""
    im.crop([v * 4 // 3 for v in rect]).save(f"msi/ui-{name}.bmp")
    BIN.append(f'<Binary Id="Ui_{name}" SourceFile="ui-{name}.bmp" />')


def button(name: str, r: tuple, text: str, kind: str = "plain", back: Image.Image = BASE):
    """Bouton arrondi ; ses coins reprennent le fond (back) sur lequel il est posé."""
    im, box = back.copy(), tuple(v * 4 // 3 for v in r)
    x0, y0, x1, y1 = box
    fg = THEME["fg"]
    if kind == "primary":
        grad = Image.new("RGB", (1, 2), THEME["accent"])
        grad.paste(THEME.get("accent3", THEME["accent"]), (0, 1, 1, 2))
        shape(im, box, 8, grad.resize((x1 - x0, y1 - y0), Image.BILINEAR))
        fg = "#ffffff"
    else:
        shape(im, box, 8, THEME["card2"], THEME["line"])
        fg = THEME["muted"] if kind == "off" else fg
    ImageDraw.Draw(im).text(((x0 + x1) // 2, (y0 + y1) // 2 - 1), text, fg, font(14 if y1 - y0 > 30 else 12, kind == "primary"), anchor="mm")
    save(name, im, r)


def check(name: str, dialog: str, text: str):
    """Case à cocher dessinée, libellé compris : deux boutons superposés, <name>On et <name>Off."""
    r = hole(dialog, name + "On")
    assert r == hole(dialog, name + "Off")
    x, y = r[0] * 4 // 3, r[1] * 4 // 3
    for on in (True, False):
        im = BASE.copy()
        shape(im, (x, y, x + 20, y + 20), 5, THEME["accent"] if on else THEME["card2"], "" if on else THEME["muted"])
        d = ImageDraw.Draw(im)
        if on:
            d.line((x + 5, y + 10, x + 9, y + 14, x + 15, y + 6), fill="#ffffff", width=2)
        d.text((x + 29, y + 9), text, THEME["fg"], font(14), anchor="lm")
        save(f"{name}{'On' if on else 'Off'}", im, r)


def tiles(name: str, im: Image.Image, holes: list, condition: str = "", hidden: bool = False):
    """Fond découpé autour des contrôles : MSI peint sinon l'image par-dessus."""
    out, n = [], 0
    ys = sorted({0, 300, *(r[1] for r in holes), *(r[3] for r in holes)})
    for y0, y1 in zip(ys, ys[1:]):
        x = 0
        for a, b in sorted((r[0], r[2]) for r in holes if r[1] <= y0 < r[3]) + [(450, 450)]:
            if a > x:
                save(f"{name}{n}", im, (x, y0, a, y1))
                cond = f"<Condition Action='{'show' if hidden else 'hide'}'>{condition}</Condition>" if condition else ""
                hide = ' Hidden="yes"' if hidden else ""
                out.append(f'<Control Id="Bg_{name}{n}" Type="Bitmap" X="{x}" Y="{y0}" Width="{a - x}" Height="{y1 - y0}" '
                           f'Text="Ui_{name}{n}"{hide}>{cond}</Control>')
                n += 1
            x = max(x, b)
    Path(f"msi/ui-{name}.wxi").write_text("<Include>\n" + "\n".join(out) + "\n</Include>\n", "utf-8")


def page(title: str, sub: str, lines: list[str], top: int = 74, size: int = 34, first: int = 172, step: int = 34):
    im = BASE.copy()
    d = ImageDraw.Draw(im)
    d.text((296, top), title, THEME["fg"], font(size, True))
    d.text((297, top + round(size * 1.42)), sub, THEME["muted"], font(15 if size > 30 else 13))
    for i, t in enumerate(lines):
        y = first + i * step
        shape(im, (298, y, 316, y + 18), 9, THEME["accent"])
        d.line((302, y + 9, 306, y + 13, 312, y + 5), fill="#ffffff", width=2)
        d.text((326, y + 8), t, THEME["fg"], font(14 if size > 30 else 13), anchor="lm")
    return im


def terms() -> int:
    """CONDITIONS.txt en pages sombres (la zone de texte de MSI est toujours blanche). Renvoie le nombre de pages."""
    normal, bold, rows = font(13), font(13, True), []
    for i, line in enumerate(Path("CONDITIONS.txt").read_text("utf-8-sig").splitlines()):
        f = bold if i == 0 or re.match(r"\d+\. ", line) else normal
        cur = ""
        for word in line.split(" "):
            if cur and f.getlength(f"{cur} {word}") > W - 56:
                rows.append((cur, f))
                cur = word
            else:
                cur = f"{cur} {word}" if cur else word
        rows.append((cur, f))
    pages, per = [], 16
    while rows:
        while rows and not rows[0][0]:
            rows.pop(0)
        n = min(per, len(rows))
        while n < len(rows) and n > 1 and (rows[n - 1][1] is bold or not rows[n - 1][0]):     # pas de titre seul en bas de page
            n -= 1
        pages.append(rows[:n])
        rows = rows[n:]
    left, prev, nxt = (12, 255, 105, 27), (219, 255, 105, 27), (333, 255, 105, 27)
    for name, (x, y, w, h), text, kind in (("TermsClose", left, "Fermer", "plain"), ("TermsPrev", prev, "Précédent", "plain"),
                                           ("TermsNext", nxt, "Suivant", "primary")):
        button(name, (x, y, x + w, y + h), text, kind, PLAIN)
    out = []
    for i, rows in enumerate(pages, 1):
        im = PLAIN.copy()
        d = ImageDraw.Draw(im)
        for k, (t, f) in enumerate(rows):
            d.text((28, 16 + k * 19), t, THEME["accent"] if f is bold else THEME["fg"], f)
        d.text((225, 357), f"Page {i} / {len(pages)}", THEME["muted"], font(12), anchor="mm")
        acts = [("Close", left, "TermsClose", "Fermer", ("NewDialog", "AppLicense"), ' Cancel="yes"' + (' Default="yes"' if i == len(pages) else ""))]
        if i > 1:
            acts.append(("Prev", prev, "TermsPrev", "Précédent", ("NewDialog", f"AppTerms{i - 1}"), ""))
        if i < len(pages):
            acts.append(("Next", nxt, "TermsNext", "Suivant", ("NewDialog", f"AppTerms{i + 1}"), ' Default="yes"'))
        tiles(f"terms{i}", im, [(x, y, x + w, y + h) for _, (x, y, w, h), *_ in acts])
        out.append(f'<Dialog Id="AppTerms{i}" Width="450" Height="300" Title="[ProductName] - Conditions d\'utilisation" NoMinimize="yes">'
                   f"<?include ui-terms{i}.wxi ?>")
        for id_, (x, y, w, h), img, tip, (ev, val), extra in acts:
            out.append(f'<Control Id="{id_}" Type="PushButton" X="{x}" Y="{y}" Width="{w}" Height="{h}" Bitmap="yes" FixedSize="yes"{extra} Text="Ui_{img}" '
                       f'ToolTip="{tip}"><Publish Event="{ev}" Value="{val}">1</Publish></Control>')
        out.append("</Dialog>")
    Path("msi/ui-terms.wxi").write_text("<Include>\n" + "\n".join(out) + "\n</Include>\n", "utf-8")
    return len(pages)


for old in Path("msi").glob("ui-*"):
    old.unlink()
print("conditions :", terms(), "pages")
GONE, OPT = 'REMOVE="ALL"', "AppOptions"
online = hasattr(pointage_core, "fetch_smic")

tiles("welcome", page(APP_TITLE, "Pointage automatique pour Windows",
                      ["Fini le tableau Excel à remplir", "Sans droits administrateur",
                       "Python inclus, rien d'autre à installer", "Vos pointages sont conservés"]),
      [hole("AppWelcome", c) for c in ("Next", "Cancel")])
lic = page("Conditions d'utilisation", "L'essentiel, avant d'installer :",
                      ["Logiciel libre et gratuit (GPL-3.0)", "Vos données restent sur ce PC",
                       "Montants estimatifs, sans garantie", "Au travail : vérifiez les règles internes"], 24, 23, 92, 28)
tiles("license", lic, [hole("AppLicense", c) for c in ("Read", "AcceptOn", "Next", "GoBack")])
opt = page("Options", "Pour votre compte, sans droits administrateur.", [], 24, 23)
d = ImageDraw.Draw(opt)
d.text((297, 94), "EMPLACEMENT", THEME["accent"], font(11, True))
shape(opt, (296, 119, 584, 147), 6, THEME["card2"], THEME["line"])
d.text((297, 162), "AUTORISATIONS", THEME["accent"], font(11, True))
d.text((297, 258), "Détecte le verrouillage de votre session pour\npointer. Vos données restent sur ce PC.\n"
       + ("Internet : vérification du SMIC (URSSAF) seulement." if online else "Internet : mises à jour, si vous les activez."), THEME["muted"], font(12))
tiles("options", opt, [hole(OPT, c) for c in ("Browse", "AutostartOn", "DesktopOn", "Install", "GoBack")])
im = PLAIN.copy()
ImageDraw.Draw(im).text((27, 16), "Choisir un dossier", THEME["fg"], font(23, True))
tiles("browse", im, [hole("AppBrowse", c) for c in ("Path", "List", "Up", "New", "Back", "Ok")])
for c, t, k in (("Up", "Parent", "plain"), ("New", "Nouveau", "plain"), ("Back", "Annuler", "plain"), ("Ok", "Valider", "primary")):
    button("Browse" + c, hole("AppBrowse", c), t, k, PLAIN)
tiles("progress", page("Un instant…", "Windows prépare les fichiers.", []), [hole("AppProgress", c) for c in ("Bar", "Cancel")])
tiles("done", page("C'est prêt !", f"{APP_TITLE} est installé.",
                   ["Vos données restent sur ce PC", "Icône près de l'horloge", "Double-clic pour l'ouvrir"]),
      [hole("AppDone", c) for c in ("Launch", "Close")], GONE)
tiles("removed", page("À bientôt !", f"{APP_TITLE} a été désinstallé.", ["Vos pointages sont conservés"]),
      [hole("AppDone", "Close")], GONE, True)

button("BtnNext", hole("AppWelcome", "Next"), "Suivant", "primary")
button("BtnNextOff", hole("AppLicense", "Next"), "Suivant", "off")
button("BtnInstall", hole(OPT, "Install"), "Installer", "primary")
button("BtnLaunch", hole("AppDone", "Launch"), "Lancer", "primary")
button("BtnCancel", hole("AppWelcome", "Cancel"), "Annuler")
button("BtnCancelRight", hole("AppProgress", "Cancel"), "Annuler")
button("BtnBack", hole(OPT, "GoBack"), "Retour")
button("BtnClose", hole("AppDone", "Close"), "Fermer")
button("BtnBrowse", hole(OPT, "Browse"), "Parcourir…")
button("BtnRead", hole("AppLicense", "Read"), "Lire le texte complet")
check("Accept", "AppLicense", "J'ai lu les conditions et la licence")
check("Autostart", OPT, "Lancer au démarrage de Windows")
check("Desktop", OPT, "Créer un raccourci sur le Bureau")

Path("msi/ui-images.wxi").write_text("<Include>\n" + "\n".join(BIN) + "\n</Include>\n", "utf-8")
