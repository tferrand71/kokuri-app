# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""Écrit le nom de l'appli sous la mascotte : logo-sans-lettrage.jpeg (dessin d'origine) -> logo-source.jpeg.
    py assets/lettrage.py   puis   py icon.py"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE, NAME = Path(__file__).parent, "Kokuri"
CREAM, INK, RED = (246, 231, 203), (16, 17, 21), (217, 83, 56)
src = Image.open(HERE / "logo-sans-lettrage.jpeg").convert("RGB")
S, Y = 2, 1436                                               # tout ce qui est sous Y (ancien nom) est redessiné
low = Image.new("RGB", (2048 * S, 2048 * S), src.getpixel((40, 2000)))
d = ImageDraw.Draw(low)
for r, w, c in ((661, 445.5, CREAM), (636, 407.5, INK), (617, 378, RED), (597, 344.5, INK), (586, 327, CREAM)):
    h = (Y - 932) / (1 - (w / r) ** 2) ** .5                 # w = demi-largeur de l'anneau d'origine à la hauteur Y : raccord exact
    d.ellipse([v * S for v in (1024.5 - r, 932 - h, 1024.5 + r, 932 + h)], fill=c)
txt = Image.new("L", low.size)
edge = txt.copy()
f = ImageFont.truetype(str(HERE / "OleoScript-Bold.ttf"), 385 * S)
at = (1024 * S, 1604 * S)
ImageDraw.Draw(txt).text(at, NAME, 255, f, anchor="mm")
ImageDraw.Draw(edge).text(at, NAME, 255, f, anchor="mm", stroke_width=26 * S)
rot = lambda m: m.rotate(6, Image.BICUBIC, center=at).resize(src.size, Image.LANCZOS)
out = src.copy()
low = low.resize(src.size, Image.LANCZOS)
out.paste(low.crop((0, Y, 2048, 2048)), (0, Y))
out.paste(INK, (0, 0), rot(edge))
out.paste(CREAM, (0, 0), rot(txt))
out.save(HERE / "logo-source.jpeg", quality=95)
