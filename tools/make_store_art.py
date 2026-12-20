"""Store art for the itch.io page: a 630x500 cover plus wide screenshots.

Everything is drawn from the sprite renderer, so no screen capture and no third-party
artwork is involved. Usage (from the project root):

    python tools/make_store_art.py [out_dir] [extra_skin.png ...]
"""
import sys
from pathlib import Path

from PyQt6.QtCore import QRect, QSize, Qt
from PyQt6.QtGui import (QColor, QFont, QImage, QLinearGradient, QPainter, QPen)
from PyQt6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BG_TOP, BG_BOTTOM = QColor("#1b2430"), QColor("#0d1219")
ACCENT = QColor("#6fcf5f")      # Minecraft-ish grass green, for rules and highlights
INK = QColor("#f2f5f7")
MUTED = QColor("#9fb0bf")
MONO = ["Minecraftia", "Monocraft", "DejaVu Sans Mono", "Liberation Mono", "monospace"]


def font(px, bold=True):
    f = QFont()
    f.setFamilies(MONO)
    f.setPixelSize(px)
    f.setBold(bold)
    return f


def backdrop(p, w, h):
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, BG_TOP)
    g.setColorAt(1, BG_BOTTOM)
    p.fillRect(0, 0, w, h, g)
    p.setPen(QPen(QColor(255, 255, 255, 10), 1))  # faint pixel grid
    for x in range(0, w, 16):
        p.drawLine(x, 0, x, h)
    for y in range(0, h, 16):
        p.drawLine(0, y, w, y)


def pet(skin, anim, frame, scale, facing=1, name="auto"):
    from minepet import sprite
    sprite.set_skin(skin, "auto", name)
    return sprite.get_frame(anim, frame, facing, (0.0, 0.0), scale)


def fit(skin, anim, frame, scale, facing, top_limit, bottom, name=""):
    """Render a pose, shrinking the scale until it fits between top_limit and bottom."""
    while scale > 2:
        im = pet(skin, anim, frame, scale, facing, name)
        if bottom - im.height() >= top_limit:
            return im
        scale -= 1
    return pet(skin, anim, frame, 2, facing, name)


def paste(p, img, cx, bottom):
    """Draw a sprite centred on cx with its feet on the bottom line."""
    w, h = img.width(), img.height()
    p.drawImage(int(cx - w / 2), int(bottom - h), img)
    return QRect(int(cx - w / 2), int(bottom - h), w, h)


def shadow(p, cx, y, w):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(0, 0, 0, 90))
    p.drawEllipse(int(cx - w / 2), int(y - 6), w, 12)
    p.setBrush(Qt.BrushStyle.NoBrush)


def label(p, text, x, y, px=16, color=None, align=Qt.AlignmentFlag.AlignLeft, width=None):
    p.setFont(font(px))
    p.setPen(color or INK)
    if width is None:
        width = p.device().width() if align == Qt.AlignmentFlag.AlignHCenter else 1200
    p.drawText(QRect(x, y, width, px + 10), int(align), text)


def recolor(src, dst, shift):
    """A hue-shifted copy of a skin, so the showcase can display more than one look."""
    img = QImage(str(src)).convertToFormat(QImage.Format.Format_ARGB32)
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.alpha() < 128:
                continue
            h, sat, v, a = c.getHsv()
            if h < 0:  # grey pixels have no hue to shift
                continue
            img.setPixelColor(x, y, QColor.fromHsv((h + shift) % 360, sat, v, a))
    img.save(str(dst))
    return dst


def cover(skins, out):
    w, h = 630, 500
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    backdrop(p, w, h)

    p.setFont(font(58))
    p.setPen(QColor(0, 0, 0, 160))
    p.drawText(QRect(0, 44, w, 70), int(Qt.AlignmentFlag.AlignHCenter), "MinePet")
    p.setPen(INK)
    p.drawText(QRect(0, 40, w, 70), int(Qt.AlignmentFlag.AlignHCenter), "MinePet")
    p.setFont(font(17, False))
    p.setPen(ACCENT)
    p.drawText(QRect(0, 112, w, 26), int(Qt.AlignmentFlag.AlignHCenter),
               "your own Minecraft skin, alive on your desktop")

    ground = 404
    p.setPen(QPen(QColor(255, 255, 255, 26), 2))
    p.drawLine(40, ground, w - 40, ground)
    poses = [(skins[0], 'walk', 1, 1), (skins[1 % len(skins)], 'mine', 7, -1),
             (skins[2 % len(skins)], 'react', 1, 1)]
    for (skin, anim, fr, face), cx in zip(poses, (128, 318, 500)):
        im = fit(skin, anim, fr, 7, face, 156, ground)
        shadow(p, cx, ground, int(im.width() * 0.55))
        paste(p, im, cx, ground)

    p.setFont(font(14, False))
    p.setPen(MUTED)
    p.drawText(QRect(0, ground + 28, w, 24), int(Qt.AlignmentFlag.AlignHCenter),
               "drop in any 64x64 skin  ·  Windows")
    p.end()
    img.save(str(out))
    return out


def shot_skins(skins, out, captions=None):
    w, h = 1280, 720
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    p = QPainter(img)
    backdrop(p, w, h)
    label(p, "One program, any skin", 0, 48, 40, INK, Qt.AlignmentFlag.AlignHCenter)
    label(p, "the model is built from your skin texture at runtime, not from a sprite sheet",
          0, 104, 17, MUTED, Qt.AlignmentFlag.AlignHCenter)
    ground = 560
    p.setPen(QPen(QColor(255, 255, 255, 26), 2))
    p.drawLine(60, ground, w - 60, ground)
    step = w // (len(skins) + 1)
    for i, skin in enumerate(skins):
        cx = step * (i + 1)
        im = fit(skin, 'idle', 0, 10, 1, 160, ground)
        shadow(p, cx, ground, int(im.width() * 0.5))
        paste(p, im, cx, ground)
        tex = QImage(str(skin)).scaled(QSize(88, 88), Qt.AspectRatioMode.KeepAspectRatio,
                                       Qt.TransformationMode.FastTransformation)
        p.drawImage(int(cx - 44), ground + 30, tex)
        p.setPen(QPen(QColor(255, 255, 255, 40), 2))
        p.drawRect(int(cx - 44), ground + 30, 88, 88)
        cap = (captions or [])[i] if captions and i < len(captions) else Path(skin).stem[:16]
        p.setFont(font(16, False))
        p.setPen(MUTED)
        p.drawText(QRect(cx - 160, ground + 128, 320, 26), int(Qt.AlignmentFlag.AlignHCenter), cap)
    p.end()
    img.save(str(out))
    return out


def shot_actions(skin, out):
    w, h = 1280, 720
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    p = QPainter(img)
    backdrop(p, w, h)
    label(p, "It does things", 0, 36, 40, INK, Qt.AlignmentFlag.AlignHCenter)
    label(p, "mining, chopping, fighting, raging, falling with style",
          0, 92, 17, MUTED, Qt.AlignmentFlag.AlignHCenter)
    items = [('mine', 7, "mine"), ('chop', 7, "chop"), ('slash', 5, "sword"),
             ('pillar', 6, "dirt pillar"), ('mlg', 4, "water bucket"), ('bye', 2, "TNT goodbye")]
    cols, top, cell_h = 3, 150, 272
    for i, (anim, fr, title) in enumerate(items):
        col, row = i % cols, i // cols
        cx = 213 + col * 427
        base = top + row * cell_h + cell_h - 46  # feet line of this cell
        im = fit(skin, anim, fr, 5, 1, top + row * cell_h, base)
        shadow(p, cx, base, int(im.width() * 0.5))
        paste(p, im, cx, base)
        p.setFont(font(18))
        p.setPen(ACCENT)
        p.drawText(QRect(cx - 200, base + 12, 400, 28), int(Qt.AlignmentFlag.AlignHCenter), title)
    p.end()
    img.save(str(out))
    return out


def shot_walk(skin, out):
    w, h = 1280, 500
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    p = QPainter(img)
    backdrop(p, w, h)
    label(p, "Every pose is rendered, every frame", 0, 40, 36, INK, Qt.AlignmentFlag.AlignHCenter)
    label(p, "walk cycle, turning, climbing, hanging from your cursor",
          0, 92, 17, MUTED, Qt.AlignmentFlag.AlignHCenter)
    ground = 400
    p.setPen(QPen(QColor(255, 255, 255, 26), 2))
    p.drawLine(50, ground, w - 50, ground)
    seq = [('walk', 0), ('walk', 1), ('walk', 2), ('walk', 3), ('turn', 1),
           ('climb', 0), ('drag', 0), ('react', 1)]
    for i, (anim, fr) in enumerate(seq):
        cx = 110 + i * 152
        im = pet(skin, anim, fr, 5, 1, name="")
        shadow(p, cx, ground, int(im.width() * 0.45))
        paste(p, im, cx, ground)
    p.end()
    img.save(str(out))
    return out


def main():
    args = sys.argv[1:]
    out_dir = Path(args[0]) if args and not args[0].endswith(".png") else ROOT / "store"
    extra = [a for a in args if a.endswith(".png")]
    out_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication(sys.argv[:1])  # keep the reference: without it Qt tears down the font database
    from minepet import skins as sk
    pool = [str(p) for p in extra] or []
    pool.append(str(sk.DEFAULT))
    while len(pool) < 3:
        pool.append(str(sk.DEFAULT))
    variants = out_dir / "_variants"
    variants.mkdir(exist_ok=True)
    pool = pool[:2] + [str(recolor(sk.DEFAULT, variants / "variant-a.png", 150)),
                       str(recolor(sk.DEFAULT, variants / "variant-b.png", 280))]
    made = [cover([pool[0], pool[2], pool[1]], out_dir / "cover.png"),
            shot_skins(pool[:3], out_dir / "shot-1-skins.png",
                       ["your own skin", "bundled default", "anything from a skin site"]),
            shot_actions(pool[0], out_dir / "shot-2-actions.png"),
            shot_walk(pool[0], out_dir / "shot-3-frames.png")]
    for m in made:
        print(m)
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
