"""Generate minepet/assets/skins/default.png: a neutral 64x64 classic Minecraft skin.

No artwork is shipped in the repository as hand-drawn pixels; the default skin is produced
by this script so the project stays free of third-party skin files. Run it from the project
root:  python tools/make_default_skin.py
"""
import sys
from pathlib import Path

from PyQt6.QtGui import QColor, QGuiApplication, QImage

OUT = Path(__file__).resolve().parents[1] / "minepet" / "assets" / "skins" / "default.png"

SKIN = "#c89b77"      # face / hands
SKIN_D = "#b1875f"    # shaded skin
HAIR = "#46342a"
SHIRT = "#3c6ea5"
PANTS = "#3d4859"
BOOT = "#45342c"
EYE_W = "#e8e8e8"
EYE_B = "#2b3a55"
MOUTH = "#8a5f4a"

# part -> (base uv, w, h, d): the rectangle a part's six faces occupy is (2w + 2d) x (h + d)
PARTS = {
    "head": ((0, 0), 8, 8, 8),
    "torso": ((16, 16), 8, 12, 4),
    "arm_r": ((40, 16), 4, 12, 4),
    "arm_l": ((32, 48), 4, 12, 4),
    "leg_r": ((0, 16), 4, 12, 4),
    "leg_l": ((16, 48), 4, 12, 4),
}


def faces(uv, w, h, d):
    """Same face layout as voxel._faces: (axis, sign) -> (x, y, w, h)."""
    u0, v0 = uv
    return {
        (2, 1): (u0 + d, v0 + d, w, h), (2, -1): (u0 + 2 * d + w, v0 + d, w, h),
        (0, -1): (u0, v0 + d, d, h), (0, 1): (u0 + d + w, v0 + d, d, h),
        (1, 1): (u0 + d, v0, w, d), (1, -1): (u0 + d + w, v0, w, d),
    }


def fill(img, rect, color):
    x0, y0, w, h = rect
    c = QColor(color)
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            img.setPixelColor(x, y, c)


def px(img, rect, x, y, color):
    img.setPixelColor(rect[0] + x, rect[1] + y, QColor(color))


def build():
    img = QImage(64, 64, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))

    # --- head: hair on top/back, skin on the front and sides
    f = faces(*PARTS["head"])
    fill(img, f[(1, 1)], HAIR)            # top
    fill(img, f[(1, -1)], SKIN_D)         # bottom (under the chin)
    fill(img, f[(2, -1)], HAIR)           # back
    for side in (f[(0, -1)], f[(0, 1)]):  # sides: hair above, skin below
        fill(img, side, SKIN)
        fill(img, (side[0], side[1], side[2], 3), HAIR)
    front = f[(2, 1)]
    fill(img, front, SKIN)
    fill(img, (front[0], front[1], 8, 3), HAIR)      # fringe
    for x in (1, 2, 5, 6):                            # eye texels (voxel.EYE_CELLS)
        px(img, front, x, 3, EYE_W if x in (1, 6) else EYE_B)
    for x in (3, 4):
        px(img, front, x, 5, SKIN_D)                  # nose shadow
    for x in (2, 3, 4, 5):
        px(img, front, x, 6, MOUTH)

    # --- torso: shirt, with a lighter collar row
    f = faces(*PARTS["torso"])
    for r in f.values():
        fill(img, r, SHIRT)
    fill(img, (f[(2, 1)][0], f[(2, 1)][1], 8, 1), SKIN_D)   # neck line, front
    fill(img, (f[(2, -1)][0], f[(2, -1)][1], 8, 1), SKIN_D)  # neck line, back

    # --- arms: sleeve on top, bare hand at the bottom
    for name in ("arm_r", "arm_l"):
        f = faces(*PARTS[name])
        for r in f.values():
            fill(img, r, SHIRT)
        for key in ((2, 1), (2, -1), (0, -1), (0, 1)):
            r = f[key]
            fill(img, (r[0], r[1] + r[3] - 4, r[2], 4), SKIN)
        fill(img, f[(1, -1)], SKIN)     # palm
        fill(img, f[(1, 1)], SHIRT)     # shoulder

    # --- legs: trousers with a boot at the bottom
    for name in ("leg_r", "leg_l"):
        f = faces(*PARTS[name])
        for r in f.values():
            fill(img, r, PANTS)
        for key in ((2, 1), (2, -1), (0, -1), (0, 1)):
            r = f[key]
            fill(img, (r[0], r[1] + r[3] - 3, r[2], 3), BOOT)
        fill(img, f[(1, -1)], BOOT)     # sole

    return img


def main():
    QGuiApplication(sys.argv[:1])  # QImage.save needs an application instance for image plugins
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if not build().save(str(OUT)):
        print(f"could not write {OUT}", file=sys.stderr)
        return 1
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
