from dataclasses import dataclass


@dataclass
class Body:
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0


@dataclass
class Bounds:
    left: float
    top: float
    right: float
    bottom: float


def clamp_to_bounds(body, bounds, size):
    body.x = min(max(body.x, bounds.left), max(bounds.left, bounds.right - size[0]))
    body.y = min(max(body.y, bounds.top), max(bounds.top, bounds.bottom - size[1]))


def step_air(body, dt, bounds, size, g=1800.0, bounce=0.35):
    """Advance one tick; return the contact made: floor/wall_left/wall_right/ceiling/None."""
    body.vy += g * dt
    body.x += body.vx * dt
    body.y += body.vy * dt
    floor = bounds.bottom - size[1]
    right = max(bounds.left, bounds.right - size[0])
    contact = None
    if body.x < bounds.left:
        body.x, contact = bounds.left, "wall_left"  # vx kept: states decide
    elif body.x > right:
        body.x, contact = right, "wall_right"
    if body.y >= floor:
        body.y = floor
        contact = "floor"
        if abs(body.vy) < 120:  # tiny impact: rest instead of jittering
            body.vy = body.vx = 0.0
        else:
            body.vy = -body.vy * bounce
            body.vx *= 0.8  # floor friction
    elif body.y < bounds.top:
        body.y = bounds.top
        body.vy = -body.vy * bounce
        contact = "ceiling"
    return contact


def step_fall(body, dt, bounds, size, g=1800.0, bounce=0.35):
    """Advance one tick; True when resting on the floor."""
    return step_air(body, dt, bounds, size, g, bounce) == "floor" and body.vy == 0.0


THROW_SCALE = 0.55  # flight was too far: roughly halve it


def throw_velocity(samples, max_speed=1400.0):
    """(t,x,y) samples -> (vx,vy) px/s over the last ~100ms, scaled by THROW_SCALE, speed-capped."""
    if len(samples) < 2:
        return 0.0, 0.0
    t1, x1, y1 = samples[-1]
    recent = [s for s in samples if t1 - s[0] <= 0.1]
    t0, x0, y0 = recent[0]
    if t1 - t0 <= 0:
        return 0.0, 0.0
    vx, vy = THROW_SCALE * (x1 - x0) / (t1 - t0), THROW_SCALE * (y1 - y0) / (t1 - t0)
    sp = (vx * vx + vy * vy) ** 0.5
    if sp > max_speed:
        vx, vy = vx * max_speed / sp, vy * max_speed / sp
    return vx, vy
