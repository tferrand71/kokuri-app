# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""icon.py - Régénère les icônes de Kokuri depuis assets/logo-source.jpeg."""
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

src = Image.open("assets/logo-source.jpeg").convert("RGB")   # 2048 x 2048

# Icône : le réveil seul (sans le texte), découpé en disque.
face = src.crop((590, 350, 1450, 1210)).convert("RGBA")
mask = Image.new("L", (2800, 2800), 0)
ImageDraw.Draw(mask).ellipse((0, 0, 2799, 2799), fill=255)
face.putalpha(mask.resize(face.size, Image.LANCZOS))


def mk(size: int) -> Image.Image:
    return face.resize((size, size), Image.LANCZOS)


mk(256).save("img/icon.png")
mk(64).save("img/icon-tray.png")


def cutout() -> Image.Image:
    """Le réveil du logo, détouré : à petite taille, le disque crème autour le rendait minuscule et flou."""
    im = src.crop((680, 500, 1350, 1230))
    flat = im.convert("L").point(lambda v: 255 if v > 175 else 0).convert("RGB")
    for x in range(0, im.width, 6):                         # le fond crème, atteint depuis les bords
        for xy in ((x, 0), (x, im.height - 1)):
            if flat.getpixel(xy) == (255, 255, 255):
                ImageDraw.floodfill(flat, xy, (0, 0, 255))
    for y in range(0, im.height, 6):
        for xy in ((0, y), (im.width - 1, y)):
            if flat.getpixel(xy) == (255, 255, 255):
                ImageDraw.floodfill(flat, xy, (0, 0, 255))
    mask = Image.new("L", im.size, 255)
    px, mk_ = flat.load(), mask.load()
    for y in range(im.height):
        for x in range(im.width):
            if px[x, y] == (0, 0, 255):
                mk_[x, y] = 0
    im = im.convert("RGBA")
    im.putalpha(mask.filter(ImageFilter.MedianFilter(5)))
    side = max(im.size)
    out = Image.new("RGBA", (side, side))
    out.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    return out


CLOCK = cutout()


def small(n: int) -> Image.Image:
    im = CLOCK.resize((n, n), Image.LANCZOS)
    rgb = ImageEnhance.Contrast(im.convert("RGB")).enhance(1.15).filter(ImageFilter.UnsharpMask(.7, 90, 0))
    rgb.putalpha(im.getchannel("A"))
    return rgb


SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
frames = [small(n) if n <= 40 else mk(n) for n in SIZES]
frames[-1].save("pointage.ico", sizes=[(n, n) for n in SIZES], append_images=frames[:-1])
# Assistant d'installation (msi/ui.wxs) : texte noir, donc logo dans une bande à gauche.
dialog = Image.new("RGB", (493, 312), "white")
dialog.paste(src.getpixel((40, 40)), (0, 0, 164, 312))
dialog.paste(src.crop((330, 240, 1720, 1800)).resize((156, 175), Image.LANCZOS), (4, 68))
dialog.save("msi/dialog.bmp")
banner = Image.new("RGB", (493, 58), "white")
banner.paste(mk(48), (438, 5), mk(48))
banner.save("msi/banner.bmp")
# Logo complet, affiché dans les Réglages.
src.crop((330, 240, 1720, 1800)).resize((428, 480), Image.LANCZOS).save("img/logo.jpg", quality=90)
