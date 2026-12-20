import random
from dataclasses import dataclass, field

from minepet.anim import BYE_FRAMES, FRAME_S, MLG_SEQ, MLG_SPEED, PILLAR_FRAMES, TOOL_FRAMES, WATER_CELLS
from minepet.life import Life
from minepet.physics import Body, Bounds, step_air, step_fall

WALK_PX = 60.0  # px/s at speed 1.0
CLIMB_PX = 50.0


@dataclass
class Ctx:
    body: Body
    bounds: Bounds
    size: tuple
    rng: random.Random
    speed: float = 1.0
    facing: int = 1
    surface: str = 'floor'
    t: float = 0.0  # time left in current state
    vdir: int = -1  # climb direction: -1 up, +1 down
    wall_w: int = 0  # rotated sprite width while on a wall (0 -> size[1])
    drag_alive: bool = True  # window refreshes this while the mouse is held
    target_x: float = 0.0  # cursor x, refreshed by the window
    turned: bool = False  # Turn already flipped facing; Walk keeps it
    bye_done: bool = False  # goodbye animation finished; window may quit
    target_y: float = 0.0  # cursor y, refreshed by the window
    hour: float = None  # local time of day (0-24), refreshed by the window; None = ignore
    goal_x: float = 0.0  # where the current walk is heading
    walk_age: float = 0.0
    glance_t: float = 2.0  # seconds until an idle MinePet looks elsewhere
    cell_px: float = 4.0  # screen pixels per skin pixel (the window keeps it in sync with the scale setting)
    anim_frame: int = None  # sprite frame forced by the state (None = the window cycles frames by time)
    mlg_phase: str = 'air'
    mlg_t: float = 0.0
    life: Life = None

    def __post_init__(self):
        self.wall_w = self.wall_w or self.size[1]
        if self.life is None:  # own rng so personality never shifts the main random stream
            self.life = Life(random.Random(self.rng.getstate()[1][0]))


def _floor(c):
    return c.bounds.bottom - c.size[1]


def _right(c):
    return c.bounds.right - c.size[0]


def _wall_x(c):
    return c.bounds.left if c.surface == 'wall_left' else c.bounds.right - c.wall_w


def _snap(c):
    # bounds may have changed under a grounded state: stay on the floor and inside
    c.body.y = _floor(c)
    c.body.x = min(max(c.body.x, c.bounds.left), max(c.bounds.left, _right(c)))


class State:
    name = 'idle'
    anim = 'idle'
    dur = (1.0, 4.0)

    def enter(self, ctx):
        ctx.t = ctx.rng.uniform(*self.dur) * ctx.life.dur_scale(self.name)

    def update(self, ctx, dt):
        ctx.t -= dt
        return pick(self.name, ctx) if ctx.t <= 0 else None


class Idle(State):
    name = anim = 'idle'

    def enter(self, ctx):
        super().enter(ctx)
        ctx.surface = 'floor'
        ctx.body.vx = ctx.body.vy = 0.0

    def update(self, ctx, dt):
        _snap(ctx)
        if self.name in ('idle', 'sit'):  # look around now and then
            ctx.glance_t -= dt
            if ctx.glance_t <= 0:
                ctx.facing = ctx.life.glance_dir(ctx)
                ctx.glance_t = ctx.rng.uniform(1.2, 5.0)
        return super().update(ctx, dt)


class Walk(State):
    """Walks to a goal (a hop, a trip, the favourite spot, the cursor), easing in and out."""
    name = anim = 'walk'

    def enter(self, ctx):
        ctx.surface = 'floor'
        if not ctx.turned:  # a Turn mid-walk keeps its goal
            ctx.goal_x = ctx.life.pick_goal(ctx)
            ctx.facing = 1 if ctx.goal_x >= ctx.body.x else -1
        ctx.turned = False
        ctx.walk_age = 0.0
        ctx.t = abs(ctx.goal_x - ctx.body.x) / (WALK_PX * 0.3 * max(ctx.speed, 0.1)) + 2.0  # watchdog

    def update(self, ctx, dt):
        b = ctx.body
        ctx.t -= dt
        ctx.walk_age += dt
        left = (ctx.goal_x - b.x) * ctx.facing  # px still to go in the facing direction
        if left < -2:  # facing away from the goal
            return 'turn'
        ease = min(1.0, 0.3 + ctx.walk_age / 0.5) * min(1.0, 0.35 + left / 90)
        step = WALK_PX * ctx.speed * ctx.life.pace() * ease * dt
        lo, hi = ctx.bounds.left, _right(ctx)
        if step >= left:
            b.x = min(max(ctx.goal_x, lo), hi)
            return pick(self.name, ctx)
        b.x += ctx.facing * step
        if b.x <= lo or b.x >= hi:
            b.x = min(max(b.x, lo), hi)
            # at the screen edge: usually turn around, now and then climb the wall instead
            return 'climb' if ctx.life.wants_climb(ctx) else 'turn'
        return pick(self.name, ctx) if ctx.t <= 0 else None


class Climb(State):
    name = anim = 'climb'
    dur = (2.0, 5.0)

    def enter(self, ctx):
        super().enter(ctx)
        if ctx.surface == 'floor':  # forced from outside: pick nearest wall
            ctx.surface = 'wall_left' if ctx.body.x < _right(ctx) / 2 else 'wall_right'
        left = ctx.surface == 'wall_left'
        ctx.body.x = _wall_x(ctx)
        ctx.facing = -1 if left else 1  # face the wall side
        ctx.vdir = -1

    def update(self, ctx, dt):
        b = ctx.body
        b.x = _wall_x(ctx)  # wall_w may change after the first rotated frame
        b.y += ctx.vdir * CLIMB_PX * ctx.speed * dt
        if b.y <= ctx.bounds.top:
            b.y, ctx.vdir = ctx.bounds.top, 1
        elif b.y >= _floor(ctx):
            b.y = _floor(ctx)
            ctx.surface = 'floor'
            return 'idle'
        ctx.t -= dt
        return 'fall' if ctx.t <= 0 else None


class Slide(State):
    name = anim = 'slide'
    dur = (1.2, 2.5)
    SLIDE_PX = 60.0

    def _x(self, ctx):  # upright sprite: plain width, not the rotated one
        return ctx.bounds.left if ctx.surface == 'wall_left' else _right(ctx)

    def enter(self, ctx):
        super().enter(ctx)
        ctx.body.x = self._x(ctx)
        ctx.body.vx = ctx.body.vy = 0.0
        ctx.facing = -1 if ctx.surface == 'wall_left' else 1  # wall side

    def update(self, ctx, dt):
        b = ctx.body
        b.x = self._x(ctx)
        b.y += self.SLIDE_PX * dt
        if b.y >= _floor(ctx):
            b.y = _floor(ctx)
            return 'idle'
        ctx.t -= dt
        if ctx.t > 0:
            return None
        b.vx = 100.0 if ctx.surface == 'wall_left' else -100.0  # push off the wall
        return 'fall'


class Turn(State):
    name = anim = 'turn'
    dur = (0.2, 0.2)

    def enter(self, ctx):
        super().enter(ctx)
        ctx.facing = -ctx.facing
        ctx.turned = True

    def update(self, ctx, dt):
        ctx.t -= dt
        return 'walk' if ctx.t <= 0 else None


class Sit(Idle):
    name = anim = 'sit'
    dur = (3.0, 8.0)


class Tool(Idle):
    """Takes out a diamond tool and uses it once (one pass through the sprite frames)."""
    def __init__(self, name):
        self.name = self.anim = name
        self.dur = (TOOL_FRAMES[name] * FRAME_S,) * 2

    def update(self, ctx, dt):
        _snap(ctx)
        ctx.t -= dt
        return pick(self.name, ctx) if ctx.t <= 0 else None


class Pillar(Idle):
    """Angry: jumps and stacks three dirt blocks under its feet, then the tower breaks one block at a time."""
    name = anim = 'pillar'
    dur = (PILLAR_FRAMES * FRAME_S,) * 2  # one pass through anim.PILLAR

    def update(self, ctx, dt):
        _snap(ctx)  # the canvas grows upwards with the tower
        ctx.t -= dt
        return pick(self.name, ctx) if ctx.t <= 0 else None


class Faint(Idle):
    name = anim = 'faint'
    dur = (1.5, 2.0)


class Bye(Idle):
    name = anim = 'bye'
    dur = (BYE_FRAMES * FRAME_S,) * 2  # lighting, blinking and the blast (anim.BYE_FRAMES)

    def enter(self, ctx):
        super().enter(ctx)
        ctx.bye_done = False

    def update(self, ctx, dt):
        _snap(ctx)
        ctx.t -= dt
        if ctx.t <= 0:
            ctx.bye_done = True  # stays; never in TRANSITIONS
        return None


class Dragged(State):
    name, anim = 'dragged', 'drag'

    def enter(self, ctx):
        ctx.surface = 'floor'
        ctx.body.vx = ctx.body.vy = 0.0

    def update(self, ctx, dt):
        # window moves the body; release calls force('fall'); lost release -> timeout
        return None if ctx.drag_alive else 'fall'


class Fall(State):
    name = anim = 'fall'

    def enter(self, ctx):
        ctx.surface = 'floor'

    def update(self, ctx, dt):
        water_px = WATER_CELLS * ctx.cell_px
        if ctx.body.vy > MLG_SPEED and _floor(ctx) - ctx.body.y > water_px + 60:
            return 'mlg'  # a long drop: reach for the water bucket
        c = step_air(ctx.body, dt, ctx.bounds, ctx.size)
        if c in ('wall_left', 'wall_right') and abs(ctx.body.vx) > 80:
            ctx.surface = c
            return 'slide'
        if c in ('wall_left', 'wall_right'):
            ctx.body.vx = 0.0  # slow wall hit: don't keep pushing into the edge
        return pick(self.name, ctx) if c == 'floor' and ctx.body.vy == 0.0 else None


class Mlg(State):
    """Water bucket clutch: place water just above the floor, land in it, scoop it back up."""
    name = anim = 'mlg'

    def enter(self, ctx):
        ctx.surface = 'floor'
        ctx.mlg_phase, ctx.mlg_t = 'air', 0.0
        ctx.anim_frame = 0

    def update(self, ctx, dt):
        b = ctx.body
        if ctx.mlg_phase == 'air':
            water_px = WATER_CELLS * ctx.cell_px
            ahead = b.y + b.vy * dt + 900.0 * dt * dt
            if _floor(ctx) - ahead <= water_px:  # water goes down; the character is already in it, feet on the floor
                b.y = _floor(ctx)
                b.vx = b.vy = 0.0
                ctx.mlg_phase = 'water'
                ctx.anim_frame = MLG_SEQ[0]
                return None
            c = step_air(b, dt, ctx.bounds, ctx.size)
            if c in ('wall_left', 'wall_right') and abs(b.vx) > 80:
                ctx.surface = c
                return 'slide'
            if c in ('wall_left', 'wall_right'):
                b.vx = 0.0
            return pick(self.name, ctx) if c == 'floor' and b.vy == 0.0 else None
        ctx.mlg_t += dt
        k = int(ctx.mlg_t / FRAME_S)
        if k >= len(MLG_SEQ):
            return pick(self.name, ctx)
        ctx.anim_frame = MLG_SEQ[k]
        b.vx = b.vy = 0.0
        b.y = _floor(ctx)  # stands on the floor inside the water, which drains away
        return None


class React(State):
    name, anim = 'react', 'react'
    dur = (0.8, 1.2)
    hop = -500.0

    def enter(self, ctx):
        super().enter(ctx)
        ctx.surface = 'floor'
        ctx.body.vx = 0.0
        ctx.body.vy = self.hop

    def update(self, ctx, dt):
        ctx.t -= dt
        landed = step_fall(ctx.body, dt, ctx.bounds, ctx.size)
        return pick(self.name, ctx) if landed and ctx.t <= 0 else None


def _face_target(c):
    c.facing = 1 if c.target_x >= c.body.x + c.size[0] / 2 else -1


TRANSITIONS = {
    'idle': [('walk', 5), ('sit', 2), ('react', 1), ('mine', 1), ('chop', 1), ('slash', 1),
             ('pillar', 2)],
    'walk': [('idle', 3), ('sit', 1)],
    'climb': [('idle', 1)],
    'sit': [('idle', 3), ('walk', 1)],
    'slide': [('fall', 1)],
    'turn': [('walk', 1)],
    'mine': [('idle', 1)],
    'chop': [('idle', 1)],
    'slash': [('idle', 1)],
    'pillar': [('idle', 1)],
    'faint': [('idle', 1)],
    'fall': [('idle', 1)],
    'react': [('idle', 1)],
    'mlg': [('idle', 1)],
    'dragged': [('fall', 1)],
}

STATES = {s.name: s for s in (Idle(), Walk(), Climb(), Sit(), Dragged(), Fall(), Mlg(), React(),
                                Slide(), Turn(), Tool('mine'), Tool('chop'), Tool('slash'), Pillar(), Faint(), Bye())}


GROUND = {'idle', 'walk', 'sit', 'turn', 'mine', 'chop', 'slash', 'pillar', 'faint', 'bye'}


def pick(name, ctx):
    opts = TRANSITIONS[name]
    return ctx.rng.choices([n for n, _ in opts], ctx.life.weights(opts, ctx))[0]


class StateMachine:
    def __init__(self, ctx, start='idle'):
        self.ctx = ctx
        self.state = STATES[start]
        self._enter()

    def _enter(self):
        self.state.enter(self.ctx)

    def force(self, name):
        c = self.ctx
        if name in GROUND and c.body.y < _floor(c) - 1:
            name = 'fall'  # never grounded states in mid-air
        if name not in ('slide', 'climb'):
            c.surface = 'floor'
        if name != 'walk':
            c.turned = False
        c.anim_frame = None
        self.state = STATES[name]
        c.life.note(name)
        self._enter()

    def tick(self, dt):
        nxt = self.state.update(self.ctx, dt)
        self.ctx.life.tick(dt, self.ctx, self.state.name)
        nxt = nxt or self.ctx.life.interrupt(self.ctx, self.state.name)
        if nxt:
            self.force(nxt)
