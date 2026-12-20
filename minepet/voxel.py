"""Tiny orthographic box renderer for a Minecraft skin (Qt-free).

The player model is six boxes (head, torso, two arms, two legs), each with a base layer and a slightly
inflated overlay layer. Every output cell is one ray cast along -z; it samples the nearest opaque skin texel.
Units are skin pixels: feet at y=0, hips y=12, shoulders y=24, top of head y=32, x=0 is the body centre.
"""
import math

# part: (size w,h,d, rest centre, pivot, base uv, overlay uv, overlay inflate)
CLASSIC = {
    'head': ((8, 8, 8), (0, 28, 0), (0, 24, 0), (0, 0), (32, 0), 0.5),
    'torso': ((8, 12, 4), (0, 18, 0), (0, 18, 0), (16, 16), (16, 32), 0.25),
    'arm_r': ((4, 12, 4), (-6, 18, 0), (-6, 24, 0), (40, 16), (40, 32), 0.25),  # character's right = screen left
    'arm_l': ((4, 12, 4), (6, 18, 0), (6, 24, 0), (32, 48), (48, 48), 0.25),
    'leg_r': ((4, 12, 4), (-2, 6, 0), (-2, 12, 0), (0, 16), (0, 32), 0.25),
    'leg_l': ((4, 12, 4), (2, 6, 0), (2, 12, 0), (16, 48), (0, 48), 0.25),
}
# "slim" (Alex) skins have 3px wide arms; everything else is identical
SLIM = dict(CLASSIC, arm_r=((3, 12, 4), (-5.5, 18, 0), (-5.5, 24, 0), (40, 16), (40, 32), 0.25),
            arm_l=((3, 12, 4), (5.5, 18, 0), (5.5, 24, 0), (32, 48), (48, 48), 0.25))
PARTS = dict(CLASSIC)  # the live model; set_model() swaps it


def set_model(name: str) -> None:
    """'slim' for 3px arms (Alex), anything else for the classic 4px model (Steve)."""
    PARTS.clear()
    PARTS.update(SLIM if name == 'slim' else CLASSIC)


CENTRE = (0.0, 16.0, 0.0)  # global rotations (yaw, roll) pivot here
EYE_CELLS = ((1, 3), (2, 3), (5, 3), (6, 3))  # eye texels on the head front
X_CELLS = ((0, 3), (2, 3), (1, 4), (0, 5), (2, 5), (5, 3), (7, 3), (6, 4), (5, 5), (7, 5))
FUR = '#e9e8e8'
X_COL = '#f4f4f4'


def _rx(a):
    c, s = math.cos(a), math.sin(a)
    return ((1, 0, 0), (0, c, -s), (0, s, c))


def _ry(a):
    c, s = math.cos(a), math.sin(a)
    return ((c, 0, s), (0, 1, 0), (-s, 0, c))


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return ((c, -s, 0), (s, c, 0), (0, 0, 1))


def _mm(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def _T(a):
    return tuple(tuple(a[j][i] for j in range(3)) for i in range(3))


def _mv(a, v):
    return tuple(sum(a[i][k] * v[k] for k in range(3)) for i in range(3))


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def _faces(uv, size):
    w, h, d = size
    u0, v0 = uv
    return {  # (axis, sign): (tex x, tex y, tex w, tex h)
        (2, 1): (u0 + d, v0 + d, w, h), (2, -1): (u0 + 2 * d + w, v0 + d, w, h),
        (0, -1): (u0, v0 + d, d, h), (0, 1): (u0 + d + w, v0 + d, d, h),
        (1, 1): (u0 + d, v0, w, d), (1, -1): (u0 + d + w, v0, w, d)}


def _uv(axis, sign, f):
    fx, fy, fz = f
    if axis == 2:
        return (fx if sign > 0 else 1 - fx), 1 - fy
    if axis == 0:
        return (fz if sign < 0 else 1 - fz), 1 - fy
    return fx, (fz if sign > 0 else 1 - fz)


def _boxes(pose):
    """Per box: (A, b, half sizes, faces, part, layer) so that local = A @ final + b."""
    G = _mm(_rz(math.radians(pose.get('roll', 0))),
            _mm(_ry(math.radians(pose.get('yaw', 0))), _rx(math.radians(pose.get('tilt', 0)))))
    Gt = _T(G)
    g_t = _add(CENTRE, (pose.get('dx', 0.0), pose.get('lift', 0.0), 0.0))
    out = []
    for name, (size, c, p, uvb, uvo, infl) in PARTS.items():
        spec = pose.get(name, (0, 0, 0))
        pitch, roll = math.radians(spec[0]), math.radians(spec[1])
        yaw = math.radians(spec[2]) if len(spec) > 2 else 0.0
        Rt = _T(_mm(_rz(roll), _mm(_ry(yaw), _rx(pitch))))
        A = _mm(Rt, Gt)
        inner = _sub(_sub(CENTRE, _mv(Gt, g_t)), p)  # local(0) = p + Rt (g - Gt (g + t) - p) - c
        b = _sub(_add(p, _mv(Rt, inner)), c)
        half = tuple(s / 2 for s in size)
        out.append((A, b, tuple(h + infl for h in half), _faces(uvo, size), name, 'o'))
        out.append((A, b, half, _faces(uvb, size), name, 'b'))
    return out


def _texel(skin, eyes, bi, axis, sign, p):
    _, _, half, faces, part, layer = bi
    f = tuple(min(max((p[k] + half[k]) / (2 * half[k]), 0.0), 0.9999) for k in range(3))
    u, v = _uv(axis, sign, f)
    x0, y0, tw, th = faces[(axis, sign)]
    tx, ty = min(int(u * tw), tw - 1), min(int(v * th), th - 1)
    if part == 'head' and layer == 'b' and axis == 2 and sign > 0:  # face front: eyes
        if eyes == 'shut' and (tx, ty) in EYE_CELLS:
            return FUR
        if eyes == 'x' and (tx, ty) in X_CELLS:
            return X_COL
    return skin[y0 + ty][x0 + tx]


def _screen_box(bi, cw, ch, ss):
    """Cell range (c0, c1, r0, r1) covered by a box: corners mapped back to screen space."""
    A, b, half = bi[0], bi[1], bi[2]
    xs, ys = [], []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                loc = (sx * half[0] - b[0], sy * half[1] - b[1], sz * half[2] - b[2])
                xs.append(sum(A[k][0] * loc[k] for k in range(3)))  # final = A^T (local - b)
                ys.append(sum(A[k][1] * loc[k] for k in range(3)))
    c0 = max(0, int((min(xs) + cw / 2) * ss) - 1)
    c1 = min(cw * ss - 1, int((max(xs) + cw / 2) * ss) + 1)
    r0 = max(0, int((ch - max(ys)) * ss) - 1)
    r1 = min(ch * ss - 1, int((ch - min(ys)) * ss) + 1)
    return c0, c1, r0, r1


def render(skin, pose, cw, ch, ss=1, align=None, ground=False):
    """Grid of ch*ss rows x cw*ss cols of '#rrggbb' | '.' (ss samples per cell edge, for smooth rotated edges).
    Feet level = bottom row. ground drops the picture onto the bottom row; align='right' shifts it so its
    right-most cell touches the right edge."""
    boxes = _boxes(pose)
    eyes = pose.get('eyes', 'open')
    hits = {}
    for bi in boxes:
        A, b, half = bi[0], bi[1], bi[2]
        c0, c1, r0, r1 = _screen_box(bi, cw, ch, ss)
        d = tuple(-A[k][2] for k in range(3))
        for r in range(r0, r1 + 1):
            y = ch - (r + 0.5) / ss
            for c in range(c0, c1 + 1):
                x = (c + 0.5) / ss - cw / 2
                o = tuple(A[k][0] * x + A[k][1] * y + b[k] for k in range(3))
                lo, hi, ax, sg = -1e9, 1e9, -1, 0
                for k in range(3):
                    if abs(d[k]) < 1e-9:
                        if abs(o[k]) > half[k]:
                            lo, hi = 1, 0
                            break
                        continue
                    s1, s2 = (-half[k] - o[k]) / d[k], (half[k] - o[k]) / d[k]
                    near, far = (s1, s2) if s1 < s2 else (s2, s1)
                    if near > lo:
                        lo, ax, sg = near, k, (-1 if d[k] > 0 else 1)
                    hi = min(hi, far)
                if lo <= hi and ax >= 0:
                    hits.setdefault((r, c), []).append((lo, bi, ax, sg, tuple(o[k] + lo * d[k] for k in range(3))))
    grid = [['.'] * (cw * ss) for _ in range(ch * ss)]
    for (r, c), hs in hits.items():
        hs.sort(key=lambda h: h[0])
        for _, bi, ax, sg, pt in hs:
            v = _texel(skin, eyes, bi, ax, sg, pt)
            if v:
                grid[r][c] = v
                break
    rows = ch * ss
    if ground:  # drop the picture so its lowest cell rests on the bottom row
        low = max((r for r, row in enumerate(grid) if any(v != '.' for v in row)), default=rows - 1)
        if low < rows - 1:
            grid = [['.'] * (cw * ss) for _ in range(rows - 1 - low)] + grid[:low + 1]
    if align == 'right':
        last = max((c for row in grid for c, v in enumerate(row) if v != '.'), default=cw * ss - 1)
        shift = cw * ss - 1 - last
        if shift:
            grid = [['.'] * shift + row[:cw * ss - shift] for row in grid]
    return grid


def joint(pose, part, rest_point):
    """Where a point of a part (given in the rest pose) ends up on screen: (x, y, z) in the render's units."""
    c = pose.get(part, (0, 0, 0))
    pitch, roll = math.radians(c[0]), math.radians(c[1])
    yaw = math.radians(c[2]) if len(c) > 2 else 0.0
    R = _mm(_rz(roll), _mm(_ry(yaw), _rx(pitch)))
    p = PARTS[part][2]
    posed = _add(p, _mv(R, _sub(rest_point, p)))
    G = _mm(_rz(math.radians(pose.get('roll', 0))),
            _mm(_ry(math.radians(pose.get('yaw', 0))), _rx(math.radians(pose.get('tilt', 0)))))
    t = (pose.get('dx', 0.0), pose.get('lift', 0.0), 0.0)
    return _add(_add(CENTRE, t), _mv(G, _sub(posed, CENTRE)))


LEGACY_LIMBS = (('arm_l', 'arm_r'), ('leg_l', 'leg_r'))  # 64x32 skins only have the right arm and leg


def _mirror_limb(grid, dst_uv, src_uv, size):
    """Copy a limb's faces to the other side of the body, flipped, as Minecraft does for 64x32 skins."""
    dst, src = _faces(dst_uv, size), _faces(src_uv, size)
    pairs = {(2, 1): (2, 1), (2, -1): (2, -1), (0, -1): (0, 1), (0, 1): (0, -1), (1, 1): (1, 1), (1, -1): (1, -1)}
    for key, from_key in pairs.items():
        dx, dy, w, h = dst[key]
        sx, sy, _, _ = src[from_key]
        for y in range(h):
            for x in range(w):
                grid[dy + y][dx + x] = grid[sy + y][sx + (w - 1 - x)]


def load_skin(get_px, height: int = 64):
    """get_px(x, y) -> '#rrggbb' or None (transparent). Returns a 64x64 list of lists.

    height=32 loads a legacy 64x32 skin: the rows below are transparent, the left arm and leg
    are mirrored from the right ones and there are no overlay layers except the hat.
    """
    grid = [[get_px(x, y) if y < height else None for x in range(64)] for y in range(64)]
    if height < 64:
        for dst, src in LEGACY_LIMBS:
            _mirror_limb(grid, CLASSIC[dst][3], CLASSIC[src][3], CLASSIC[src][0])
    return grid
