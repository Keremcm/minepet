"""MinePet sprite: a Minecraft skin rendered as boxes (see voxel.py) into a grid of colored samples.

One skin pixel = one "cell". Rotated limbs are sampled _SS times finer than a cell so their edges stay smooth.
"""
import math
from functools import lru_cache
from pathlib import Path

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QImage, QPainter

from . import skins, voxel
from .anim import BLINK, BOOM_FRAMES, BYE_FRAMES, LIGHT_FRAMES, MLG_FRAMES, PILLAR, TOOL_FRAMES, TOOL_HITS

ASSETS = Path(__file__).with_name("assets")  # 16x16 textures made by tools/make_textures.py
FRAME_COUNTS = {'idle': 1, 'walk': 4, 'turn': 3, 'sit': 1, 'drag': 2, 'fall': 1, 'climb': 2,
                'slide': 4, 'react': 3, 'faint': 9, 'bye': BYE_FRAMES, 'pillar': len(PILLAR), 'mlg': MLG_FRAMES, **TOOL_FRAMES}
ANIMS = list(FRAME_COUNTS)
ONCE = ('bye', 'faint')  # play through once and hold the last frame

NAME = ""  # name tag above the head; set by set_skin()
_SKIN_PATH = None  # the skin being rendered; None = the bundled default
BASE_W = 16  # the body layout (head columns 4-11) is 16 cells wide; it sits in the middle of every canvas
W, H = 32, 48  # standing canvas: wide enough for the name tag; 32 tall body + 16 rows of headroom (tag, jumps)
T = H - 32
BLOCK = 16  # dirt block edge, in cells (a skin pixel is 1/16 of a block)

PALETTE = {'E': QColor("#1E1E1E"), 'G': QColor("#8A8F9C"), 'Y': QColor("#F6C445"), 'W': QColor("#FFF3B0"),
           'R': QColor("#E5484D"), 'D': QColor("#8B5A2B"), 'd': QColor("#5E3B1C"), 'S': QColor("#C9CCD3"),
           'F': QColor("#8F6B3E"), 'f': QColor("#6B4C28"), 'r': QColor("#B02E26"), 'q': QColor("#8E2019"),
           'w': QColor("#F2F2F2")}

_SS = 1  # samples per cell edge for the frame being built (set by _render)
_OX = 0  # horizontal offset of the 16-wide standing layout inside the current canvas (cells)


@lru_cache(maxsize=1)
def _skin():
    path = _SKIN_PATH or skins.DEFAULT
    img = QImage(str(path))
    if img.isNull() or (img.width(), img.height()) not in skins.VALID_SIZES:
        img = QImage(str(skins.DEFAULT))  # unreadable or wrong size: never crash, fall back
    img = img.convertToFormat(QImage.Format.Format_ARGB32)

    def px(x, y):
        c = img.pixelColor(x, y)
        return c.name() if c.alpha() >= 128 else None
    return voxel.load_skin(px, img.height())


def set_skin(path=None, model: str = "auto", name: str = "auto") -> Path:
    """Render from this skin from now on. model: auto|classic|slim. name: "auto" = file name, "" = no tag.
    Returns the skin path actually in use."""
    global _SKIN_PATH, NAME
    p = skins.resolve(path)
    voxel.set_model(skins.guess_model(p) if model == "auto" else model)
    _SKIN_PATH = p
    NAME = (p.stem if name == "auto" else name)[:TAG_MAX]  # longer names would run off the canvas
    _skin.cache_clear()
    _render.cache_clear()
    _tag_image.cache_clear()
    return p


def skin_path() -> Path:
    return _SKIN_PATH or skins.DEFAULT


def _color(c):
    return PALETTE[c] if c in PALETTE else QColor(c)


_HEAD = None  # (x, top row) in samples of the head in the last model rendered: where the name tag goes


@lru_cache(maxsize=None)
def _asset(name, alpha=None):
    """16 rows of 16 '#rrggbb' (or '#aarrggbb' with alpha) cells, '.' where the texture is transparent."""
    img = QImage(str(ASSETS / name)).convertToFormat(QImage.Format.Format_ARGB32)
    rows = []
    for y in range(16):
        row = []
        for x in range(16):
            c = img.pixelColor(x, y)
            if c.alpha() < 128:
                row.append('.')
            else:
                row.append('#%s%02x%02x%02x' % (alpha or '', c.red(), c.green(), c.blue()))
        rows.append(tuple(row))
    return tuple(rows)


@lru_cache(maxsize=1)
def _empty_bucket():
    """The water bucket with the water replaced by the dark inside of an empty one."""
    rows = []
    for row in _asset('bucket_water.png'):
        out = []
        for c in row:
            if c != '.':
                r, g, b = int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
                if b > r + 40 and b > g + 20:
                    v = 0x2c + (b - 0x60) // 6
                    c = '#%02x%02x%02x' % (v, v, v)
            out.append(c)
        rows.append(tuple(out))
    return tuple(rows)


def _model(pose, cw=W, ch=H, **kw):
    global _HEAD
    g = voxel.render(_skin(), pose, cw, ch, _SS, **kw)
    top = next((r for r, row in enumerate(g) if any(v != '.' for v in row)), None)
    if top is None:
        _HEAD = None
    else:
        xs = [x for r in range(top, min(len(g), top + 8 * _SS)) for x, v in enumerate(g[r]) if v != '.']
        _HEAD = (sum(xs) // len(xs), top)
    return g


def _blank(cw, ch=H):
    return [['.'] * (cw * _SS) for _ in range(ch * _SS)]


def _up(rows):
    """Cell rows -> sample rows."""
    out = []
    for row in rows:
        hr = [c for c in row for _ in range(_SS)]
        out.extend(list(hr) for _ in range(_SS))
    return out


def _put(g, x, y, c, over=False):
    """Fill cell (x, y) of the standing layout; only empty samples unless over."""
    x += _OX
    if x < 0 or y < 0:
        return
    for yy in range(y * _SS, (y + 1) * _SS):
        for xx in range(x * _SS, (x + 1) * _SS):
            if yy < len(g) and xx < len(g[0]) and (over or g[yy][xx] == '.'):
                g[yy][xx] = c


# --- Minecraft name tag: white text on a translucent dark box, always facing the viewer
TAG_MAX = 16  # name tag characters that fit above the head
TAG_BG = '#66000000'  # Minecraft: 25-40% black behind the text
TAG_FONTS = "Minecraftia,Monocraft,Consolas,DejaVu Sans Mono,Liberation Mono,monospace"


@lru_cache(maxsize=16)
def _tag_image(text, px):
    """The name rendered as white pixels, px screen pixels per font pixel, aliased on purpose."""
    font = QFont()
    font.setFamilies(TAG_FONTS.split(","))
    font.setPixelSize(max(6, 7 * px))
    font.setBold(True)
    font.setStyleStrategy(QFont.StyleStrategy.NoAntialias)
    fm = QFontMetrics(font)
    w, h = max(1, fm.horizontalAdvance(text)), max(1, fm.height())
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, False)
    p.setFont(font)
    p.setPen(QColor("#ffffff"))
    p.drawText(0, fm.ascent(), text)
    p.end()
    return img


def _tag(g):
    """Draw NAME above the head found by _model."""
    if _HEAD is None or not NAME:
        return g
    cx, top = _HEAD
    px = max(1, _SS // 2)
    text = _tag_image(NAME, px)
    bw, bh = text.width() + 2 * px, text.height() + 2 * px  # one font pixel of padding around the text
    x0 = min(max(cx - bw // 2, 0), max(0, len(g[0]) - bw))
    y1 = top - 3 * _SS  # three cells of air above the head
    y0 = max(0, y1 - bh)
    for y in range(y0, min(len(g), y0 + bh)):
        for x in range(x0, min(len(g[0]), x0 + bw)):
            if g[y][x] == '.':
                g[y][x] = TAG_BG
    for ty in range(text.height()):
        gy = y0 + px + ty
        if not (0 <= gy < len(g)):
            continue
        for tx in range(text.width()):
            gx = x0 + px + tx
            if 0 <= gx < len(g[0]) and text.pixelColor(tx, ty).alpha() >= 128:
                g[gy][gx] = '#ffffff'
    return g


# --- special scenes
def _block_rows(n):
    """n dirt blocks stacked under the feet, front faces only."""
    return [list(r) for _ in range(n) for r in _asset('dirt.png')]


def _grid_pillar(i):
    n, lift, shake = PILLAR[i]
    pose = dict(lift=lift, head=(0, 0, (-14, 14)[shake] if not lift else 0),
                arm_r=(-35, 18), arm_l=(-35, -18), leg_r=(0, -4 if lift else 0), leg_l=(0, 4 if lift else 0))
    global _OX
    g = _model(pose)
    _OX = (W - BASE_W) // 2
    if not lift and (n == 3 or i < 2):  # angry marks
        for x, y in ((12, T - 1), (13, T - 2), (11, T - 2)):
            _put(g, x, y, 'R')
    _OX = 0
    if not n:
        return g
    left = (W - BLOCK) // 2 * _SS
    return g + [['.'] * left + r + ['.'] * (len(g[0]) - left - len(r)) for r in _up(_block_rows(n))]


def _tint(c, k):
    """Flat red with the original brightness (k = 1: fully red)."""
    if c == '.' or c in PALETTE:
        return c
    r, gg, b = int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)
    lum = 0.3 * r + 0.59 * gg + 0.11 * b
    rr, g2, b2 = 70 + lum * 0.72, lum * 0.1, lum * 0.1
    return '#%02x%02x%02x' % (int(r + (rr - r) * k), int(gg + (g2 - gg) * k), int(b + (b2 - b) * k))


FAINT_ROLL = (0, -8, -20, -40, -62, -82, -92, -88, -90)  # topples sideways, a small bounce, then lies still


def _grid_faint(i):
    roll = FAINT_ROLL[i]
    ch = H if roll > -45 else 22  # standing-height canvas while it is still upright
    g = _model(dict(roll=roll, eyes='x', arm_r=(0, -6), arm_l=(0, 6), leg_r=(0, -3), leg_l=(0, 3)), 36, ch,
               ground=True)
    return [[_tint(c, 1.0) for c in row] for row in g]


def _grid_slide(i, facing):
    """Wall slide, wall on the right (mirrored for facing < 0): the wall-side arm sticks out horizontally
    with the hand on the wall, the wall-side leg reaches out so the foot rests on the wall, body leans away.
    Mc-style crumbs drop from hand and foot."""
    global _HEAD
    cw = W
    j = (0, 1, 0, -1)[i % 4]  # hand scrapes up and down
    pose = dict(roll=18, arm_l=(0, 72 + 2 * j), arm_r=(0, -8), leg_l=(0, 62), leg_r=(0, -6), head=(0, 0, 25))
    g = _model(pose, cw, H, align='right', ground=True)
    rows = [r for r in range(len(g)) if g[r][cw * _SS - 1] != '.']
    hand_y = (max(rows) // _SS) if rows else T + 10
    for k, (dx, c) in enumerate(((0, 'G'), (2, 'D'), (1, 'd'))):  # crumbs fall down the wall from the hand
        _put(g, cw - 1 - dx, hand_y + 2 + ((i + k) % 4) * 3 + k, c)
    for k, (dx, c) in enumerate(((0, 'G'), (2, 'd'), (3, 'D'))):  # crumbs hop where the foot scrapes
        _put(g, cw - 1 - dx, H - 5 - (1, 2, 2, 1)[(i + k * 2) % 4] - k, c)
    if facing < 0 and _HEAD:
        _HEAD = (len(g[0]) - 1 - _HEAD[0], _HEAD[1])
    return g if facing > 0 else [r[::-1] for r in g]


def _tnt_rows(white):
    """The TNT side texture; fully white while it blinks."""
    return [['#ffffff'] * BLOCK for _ in range(BLOCK)] if white else [list(r) for r in _asset('tnt.png')]


BYE_W, BYE_H = 80, 52
TNT_X = (BYE_W - BLOCK) // 2  # TNT left edge (cells): centred in front of the character


@lru_cache(maxsize=1)
def _boom():
    """Per boom frame: list of (x, y, size, colour) cells; particles land and vanish, the last frame is empty."""
    import random
    rnd = random.Random(5)
    cx, cy = TNT_X + BLOCK / 2, BYE_H - BLOCK / 2
    grays = ('#f0f0f0', '#d2d2d2', '#aaaaaa', '#7d7d7d', '#555555')
    ps = []
    for _ in range(46):
        ps.append([cx + rnd.uniform(-6, 6), cy + rnd.uniform(-6, 6), rnd.uniform(-3.4, 3.4), rnd.uniform(-5.2, -0.3),
                   rnd.choice((2, 3, 3, 4)), rnd.choice(grays)])
    puffs = [(cx + rnd.uniform(-9, 9), cy + rnd.uniform(-9, 9), rnd.choice(grays[:3])) for _ in range(10)]
    frames = []
    for k in range(BOOM_FRAMES):
        cells = []
        if k < 6:  # the fireball: big grey puffs swelling, then thinning out
            for j, (px, py, col) in enumerate(puffs):
                r = 3 + k * 2.2 + (j % 3)
                if k >= 4 and (j + k) % 2:
                    continue
                cells.append((px, py, r, col, 'disc'))
        for p in ps:
            if p[1] + p[4] < BYE_H:  # still in the air
                cells.append((p[0], p[1], p[4], p[5], 'sq'))
            p[0] += p[2]
            p[1] += p[3]
            p[2] *= 0.95
            p[3] += 0.55
        frames.append(cells)
    frames[-1] = []
    return frames


def _grid_bye(i, f):
    """Exit: facing the user, the character puts a TNT block down in front of itself (it hides the legs), lights it
    with flint and steel; the block blinks white faster and faster, then blows into grey particles that fall away."""
    g = _blank(BYE_W, BYE_H)
    n_pre = LIGHT_FRAMES + len(BLINK)
    if i < n_pre:
        k = i - LIGHT_FRAMES
        white = k >= 0 and BLINK[k] == 'W'
        ph = (1, -1)[(k // 2) % 2] if k >= 0 else 0  # arms flinch while the block blinks
        if k < 0:  # lighting: the arm reaches the lighter out over the block
            arm = (-40, -80, -75, -80)[i]
            pose = dict(arm_l=(arm, 14), arm_r=(0, -4), leg_r=(0, -4), leg_l=(0, 4), eyes='open')
        else:
            pose = dict(arm_l=(-10, 28 + 8 * ph), arm_r=(-10, -28 + 8 * ph), leg_r=(0, -4), leg_l=(0, 4), eyes='open')
        g = _model(pose, BYE_W, BYE_H)
        if i > 0:  # frame 0 is the empty hand, the block pops in on the next one
            for r, row in enumerate(_tnt_rows(white)):
                for c, v in enumerate(row):
                    _put(g, TNT_X + c, BYE_H - BLOCK + r, v, over=True)
        if 0 < i < LIGHT_FRAMES:  # flint and steel above the block, sparks on the click frames
            hx, hy = BYE_W // 2 + 3, BYE_H - BLOCK - 5
            for dx in range(4):
                _put(g, hx + dx, hy, 'S', over=True)
                _put(g, hx + dx, hy + 1, 'G', over=True)
            _put(g, hx + 4, hy, 'E', over=True)
            if i in (1, 2):
                for dx, dy in (((3, 3), (4, 4), (2, 4), (5, 3)) if i == 1 else ((4, 3), (3, 4), (5, 4), (2, 3))):
                    _put(g, hx + dx, hy + dy, 'Y', over=True)
                    _put(g, hx + dx + 1, hy + dy, 'W', over=True)
    else:
        for x, y, size, col, kind in _boom()[i - n_pre]:
            for yy in range(int((y - size) * _SS) if kind == 'disc' else int(y * _SS),
                            int((y + size) * _SS) if kind == 'disc' else int((y + size) * _SS)):
                for xx in range(int((x - size) * _SS) if kind == 'disc' else int(x * _SS),
                                int((x + size) * _SS) if kind == 'disc' else int((x + size) * _SS)):
                    if 0 <= yy < len(g) and 0 <= xx < len(g[0]):
                        if kind == 'sq' or ((xx / _SS - x) ** 2 + (yy / _SS - y) ** 2) <= size * size:
                            g[yy][xx] = col
    return g


WATER_LEVEL = {0: 0, 1: 16, 2: 16, 3: 16, 4: 16, 5: 14, 6: 11, 7: 8, 8: 5, 9: 2}  # water rows around the legs
SPLASH = {2: ((-8, 1), (-10, 2), (8, 1), (10, 2), (-5, 3), (5, 3)),
          3: ((-11, 4), (-13, 3), (11, 4), (13, 3), (-8, 6), (8, 6), (-4, 7), (4, 7)),
          4: ((-13, 3), (-15, 1), (13, 3), (15, 1), (-10, 2), (10, 2))}  # droplets: (dx from centre, cells above the water)


def _item(g, rows, x, y, size):
    """Draw a 16x16 item texture scaled to size x size cells at base-layout cell (x, y), over the body."""
    for ty in range(size):
        for tx in range(size):
            c = rows[ty * 16 // size][tx * 16 // size]
            if c != '.':
                _put(g, x + tx, y + ty, c, over=True)


def _grid_mlg(i):
    """Water bucket clutch: bucket out in the air, water placed on the floor, splash, bucket scoops the water up."""
    global _OX
    full = i == 0 or i >= 7  # the bucket is empty between placing the water and picking it up again
    if i == 0:
        pose, at = dict(arm_l=(-70, 12), arm_r=(0, -70), leg_r=(0, -14), leg_l=(0, 14), eyes='open'), (9, T + 7)
    elif i == 1:
        pose, at = dict(arm_l=(-125, 8), arm_r=(0, -50), leg_r=(0, -8), leg_l=(0, 8), eyes='open'), (9, T + 13)
    elif i in SPLASH:
        pose, at = dict(arm_r=(0, -150), arm_l=(0, 150), eyes='open'), None
    else:
        pose, at = dict(arm_l=(-115, 8), arm_r=(0, -6), eyes='open'), (9, T + 13)
    g = _model(pose)
    _OX = (W - BASE_W) // 2
    if at:
        _item(g, _asset('bucket_water.png') if full else _empty_bucket(), at[0], at[1], 10)
    _OX = 0
    level = WATER_LEVEL[i]
    for k, (dx, up) in enumerate(SPLASH.get(i, ())):
        c = '#d8ecff' if k % 2 else '#6fa8ff'
        for ddx in (0, 1):
            for ddy in (0, 1):
                _put(g, W // 2 + dx + ddx, H - level - up - ddy, c)
    if level:  # the water block stands on the floor around the legs: translucent, drawn in front of the body
        left = (W - BLOCK) // 2
        tex = _asset('water.png')
        for ty in range(level):
            for tx in range(BLOCK):
                w = tex[BLOCK - level + ty][tx]
                wr, wg, wb = int(w[1:3], 16), int(w[3:5], 16), int(w[5:7], 16)
                for yy in range((H - level + ty) * _SS, (H - level + ty + 1) * _SS):
                    for xx in range((left + tx) * _SS, (left + tx + 1) * _SS):
                        c = g[yy][xx]
                        if c == '.':
                            g[yy][xx] = '#c0%02x%02x%02x' % (wr, wg, wb)
                        elif len(c) == 7:  # body seen through the water
                            g[yy][xx] = '#%02x%02x%02x' % tuple(int(int(c[k:k + 2], 16) * 0.42 + v * 0.58)
                                                              for k, v in ((1, wr), (3, wg), (5, wb)))
    return g


# --- diamond tools and their blocks: the Minecraft item and block textures from assets/
TOOL_TEX = {'mine': 'pickaxe.png', 'chop': 'axe.png', 'slash': 'sword.png'}
BLOCK_TEX = {'mine': 'ore.png', 'chop': 'wood.png'}


def _shade(c, k):
    return '#%02x%02x%02x' % tuple(int(int(c[j:j + 2], 16) * (1 - k)) for j in (1, 3, 5))


def _grid_tool(anim, i, f):
    """Facing right in profile: takes out a tool, hits a block (or the air) in front, then puts it away."""
    import random
    global _HEAD
    cw = 48
    hits, n = TOOL_HITS[anim], TOOL_FRAMES[anim]
    last_hit = 2 * hits
    stage = arm = 0
    show_tool, flip, broken = True, False, -1
    if i == 0:  # equip
        arm = -95
    elif i <= last_hit:
        j = i - 1
        strike = j % 2 == 1
        arm = -62 if strike else -120
        flip = strike
        stage = j // 2 + 1 if strike else j // 2
    elif i < n - 1:  # the block breaks (mine, chop); the sword has no break frames
        arm = -60
        broken = i - last_hit - 1
    else:  # put away
        show_tool, arm = False, 0
    has_block = anim != 'slash'
    pose = dict(yaw=90, dx=12 - cw / 2, arm_r=(arm, 0), arm_l=(0, 3), leg_r=(-12, 0), leg_l=(12, 0), eyes='open')
    g = _model(pose, cw, H)
    bx, by = 26, H - BLOCK
    tex = BLOCK_TEX.get(anim)
    if has_block and broken < 0 and i < n - 1:  # the block, cracked more with every hit
        rows = [list(r) for r in _asset(tex)]
        rnd = random.Random(3)
        cells = [(x, y) for y in range(BLOCK) for x in range(BLOCK)]
        rnd.shuffle(cells)
        for x, y in cells[:stage * 22]:
            rows[y][x] = _shade(rows[y][x], 0.55)
        for y in range(BLOCK):
            for x in range(BLOCK):
                _put(g, bx + x, by + y, rows[y][x], over=True)
    if has_block and broken >= 0:  # flying chips
        rnd = random.Random(11)
        for _ in range(18):
            vx, vy = rnd.uniform(-1.5, 5), rnd.uniform(-5, -0.5)
            col = _asset(tex)[rnd.randrange(BLOCK)][rnd.randrange(BLOCK)]
            t = broken + 1
            x, y = bx + 8 + vx * t * 1.6, by + 8 + vy * t * 1.6 + 1.2 * t * t
            if y < H - 1:
                _put(g, int(x), int(y), col, over=True)
                _put(g, int(x) + 1, int(y), col, over=True)
    if show_tool:
        hx, hy, _z = voxel.joint(pose, 'arm_r', (voxel.PARTS['arm_r'][1][0], 12, 0))
        hc, hr = int((hx + cw / 2) * _SS), int((H - hy) * _SS)
        art = _asset(TOOL_TEX[anim])
        if anim == 'chop':  # mirror across the handle so the blade faces forward
            art = tuple(tuple(art[15 - x][15 - y] for x in range(16)) for y in range(16))
        th = math.radians(arm + 95)  # fixed in the fist, at an angle to the forearm: it turns with the arm, never continues it
        co, si = math.cos(th), math.sin(th)
        for yy in range(max(0, hr - 20 * _SS), min(len(g), hr + 6 * _SS)):
            for xx in range(max(0, hc - 6 * _SS), min(len(g[0]), hc + 20 * _SS)):
                dx, dy = (xx - hc) / _SS, (yy - hr) / _SS
                u, v = 1.5 + dx * co + dy * si, 14.5 - dx * si + dy * co  # inverse rotation about the grip
                if 0 <= u < 16 and 0 <= v < 16:
                    c = art[int(v)][int(u)]
                    if c != '.':
                        g[yy][xx] = c
        if anim == 'slash' and flip:  # the sweep: a pale arc in front of the character
            for a in range(-70, 51, 4):
                r = 15 + (a % 3 == 0)
                x = hc / _SS - 2 + r * math.cos(math.radians(a))
                y = hr / _SS - 3 - r * math.sin(math.radians(a))
                _put(g, int(x), int(y), '#f4fbff', over=True)
                _put(g, int(x) + 1, int(y), '#bfe9ff', over=True)
    if f < 0:
        if _HEAD:
            _HEAD = (len(g[0]) - 1 - _HEAD[0], _HEAD[1])
        g = [r[::-1] for r in g]
    return g


def _grid(anim, i, facing, eye, blink):
    global _HEAD
    _HEAD = None
    g = _scene(anim, i, facing, eye, blink)
    if anim == 'bye' and i >= LIGHT_FRAMES + len(BLINK):  # blown up: nothing left to name
        return g
    return _tag(g)


def _scene(anim, i, facing, eye, blink):
    global _OX
    f = 1 if facing > 0 else -1
    ex, ey = int(round(eye[0])), int(round(eye[1]))
    eyes = 'shut' if blink else 'open'
    _OX = 0
    if anim in TOOL_FRAMES:
        return _grid_tool(anim, i, f)
    if anim == 'pillar':
        return _grid_pillar(i)
    if anim == 'mlg':
        return _grid_mlg(i)
    if anim == 'faint':
        return _grid_faint(i)
    if anim == 'slide':
        return _grid_slide(i, f)
    if anim == 'bye':
        return _grid_bye(i, f)
    cw = W
    if anim == 'idle':
        pose = dict(head=(ey * 18, 0, ex * 30), arm_r=(0, -3), arm_l=(0, 3), eyes=eyes)
    elif anim == 'walk':  # three-quarter view, rigid limbs swinging at hip and shoulder
        ph = (1, 0, -1, 0)[i]
        pose = dict(yaw=55 * f, leg_r=(-30 * ph, 0), leg_l=(30 * ph, 0), arm_r=(30 * ph, 0), arm_l=(-30 * ph, 0),
                    lift=-2 if ph else 0, eyes=eyes)
    elif anim == 'turn':
        pose = dict(yaw=(-45 * f, 0, 45 * f)[i], eyes=eyes, arm_r=(0, -3), arm_l=(0, 3))
    elif anim == 'sit':
        pose = dict(lift=-10, leg_r=(-82, -7), leg_l=(-82, 7), arm_r=(-30, -6), arm_l=(-30, 6),
                    head=(ey * 18, 0, ex * 30), eyes=eyes)  # sits facing the user, legs stretched towards them
    elif anim == 'drag':  # held in the air: arms up, legs straight out to the sides, swinging at the hip
        s = (1, -1)[i]
        pose = dict(arm_r=(0, -150), arm_l=(0, 150), leg_r=(0, -(25 + 10 * s)), leg_l=(0, 25 - 10 * s), eyes=eyes)
    elif anim == 'fall':
        pose = dict(arm_r=(0, -100), arm_l=(0, 100), leg_r=(0, -22), leg_l=(0, 22), head=(-10, 0, 0), eyes=eyes)
    elif anim == 'climb':  # facing the wall, reaching up hand over hand; front of the body touches the edge
        s = (1, -1)[i]
        pose = dict(yaw=90 * f, dx=(W // 2 - 2) * f, arm_r=(-170 if s > 0 else -115, 0), arm_l=(-115 if s > 0 else -170, 0),
                    leg_r=(-55 if s > 0 else 5, 0), leg_l=(5 if s > 0 else -55, 0), head=(-15, 0, 0), eyes=eyes)
    elif anim == 'react':
        pose = dict(arm_r=(0, -155 + 12 * (i == 1)), arm_l=(0, 155 - 20 * (i == 1)), head=(-12, 0, 0),
                    leg_r=(0, -6), leg_l=(0, 6), eyes=eyes)
    else:
        pose = dict(eyes=eyes)
    return _model(pose, cw, H)


@lru_cache(maxsize=512)
def _render(anim, i, facing, ex, ey, s, blink):
    global _SS
    _SS = s if s <= 4 else 4  # sample as fine as the screen pixels, up to 4 per cell
    g = _grid(anim, i, facing, (ex, ey), blink)
    hi = QImage(len(g[0]), len(g), QImage.Format.Format_ARGB32_Premultiplied)
    hi.fill(Qt.GlobalColor.transparent)
    p = QPainter(hi)
    for y, row in enumerate(g):
        for x, c in enumerate(row):
            if c != '.':
                p.fillRect(x, y, 1, 1, _color(c))
    p.end()
    w, h = len(g[0]) // _SS * s, len(g) // _SS * s
    if (w, h) == (hi.width(), hi.height()):
        return hi
    return hi.scaled(QSize(w, h), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)


def get_frame(anim: str, i: int, facing: int, eye: tuple[float, float], scale: int, dpr: float = 1.0,
              *, blink: bool = False) -> QImage:
    if anim not in FRAME_COUNTS:
        anim = 'idle'
    s = max(1, round(scale * dpr))
    img = _render(anim, i % FRAME_COUNTS[anim], -1 if facing < 0 else 1,
                  round(eye[0]), round(eye[1]), s, bool(blink)).copy()
    img.setDevicePixelRatio(dpr)
    return img
