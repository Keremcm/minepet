"""Turn reference images into the 16x16 PNG textures in minepet/assets/.

The reference images are not shipped with the project (they are not ours to redistribute); put your own
16x16-ish block and tool pictures in refs/ and run: python tools/make_textures.py
"""
import sys
from pathlib import Path

from PyQt6.QtGui import QColor, QGuiApplication, QImage

ROOT = Path(__file__).resolve().parent.parent
app = QGuiApplication(sys.argv[:1])


def sample(img, box, n=16, alpha_black=False, alpha_white=False):
    """n x n texels from the pixel box (x0, y0, x1, y1): median colour of the middle half of each texel."""
    x0, y0, x1, y1 = box
    out = QImage(n, n, QImage.Format.Format_ARGB32)
    out.fill(0)
    for ty in range(n):
        for tx in range(n):
            cx0 = x0 + (x1 - x0) * (tx + 0.25) / n
            cx1 = x0 + (x1 - x0) * (tx + 0.75) / n
            cy0 = y0 + (y1 - y0) * (ty + 0.25) / n
            cy1 = y0 + (y1 - y0) * (ty + 0.75) / n
            px = [img.pixelColor(x, y) for y in range(int(cy0), int(cy1) + 1) for x in range(int(cx0), int(cx1) + 1)]
            rs, gs, bs = (sorted(c.red() for c in px), sorted(c.green() for c in px), sorted(c.blue() for c in px))
            m = len(px) // 2
            c = QColor(rs[m], gs[m], bs[m])
            if alpha_black and max(c.red(), c.green(), c.blue()) < 14:
                continue  # the black backdrop of an item render is transparent
            if alpha_white and min(c.red(), c.green(), c.blue()) > 235:
                continue
            out.setPixelColor(tx, ty, c)
    return out


def load(name):
    img = QImage(str(ROOT / "refs" / name)).convertToFormat(QImage.Format.Format_ARGB32)
    assert not img.isNull(), name
    return img


def main():
    assets = ROOT / "minepet" / "assets"
    assets.mkdir(exist_ok=True)
    d = load("dirt.jpg")
    sample(d, (0, 0, d.width(), d.height())).save(str(assets / "dirt.png"))
    t = load("tnt.jpg")
    sample(t, (0, 0, t.width(), t.height())).save(str(assets / "tnt.png"))
    b = load("waterbucket.jpg")
    sample(b, (0, 0, b.width(), b.height()), alpha_black=True).save(str(assets / "bucket_water.png"))
    w = load("water.jpg")  # an isometric block render: take part of the top face
    sample(w, (100, 95, 260, 140)).save(str(assets / "water.png"))
    for name, src, kw in (("sword", "sword.jpg", dict(alpha_black=True)), ("pickaxe", "picaxe.jpg", dict(alpha_black=True)),
                          ("axe", "axe.jpg", dict(alpha_white=True)), ("ore", "ore.jpg", {}), ("wood", "wood.jpg", {})):
        im = load(src)
        sample(im, (0, 0, im.width(), im.height()), **kw).save(str(assets / (name + ".png")))


main()
