"""Inner life for MinePet (Qt-free, deterministic given the rng and the inputs).

Instead of a memoryless dice roll, MinePet has slowly changing needs and a bit of
memory. The state table in states.TRANSITIONS stays the list of *what is
possible*; Life only re-weights it, so the choice depends on:

- energy       drains while moving, refills while resting/sleeping
- boredom      grows while doing nothing, drops with activity and novelty
- time of day  sleepier at night (ctx.hour; None disables it)
- the user     long cursor silence -> drowsy; cursor close and moving -> interest,
               a fast swipe near it -> startle
- recency      what it just did is less likely again (no loops of the same thing)
- personality  a few traits drawn once per run, so each MinePet is a bit different

It also picks purposeful walk goals (short hops, a cross-screen trip, its
favourite spot, ambling toward the cursor) instead of a random timer.
"""
from collections import deque

ACTIVE = {'walk', 'react', 'climb', 'slide', 'fall'}
STARTLE_SPEED = 1400.0  # px/s cursor speed that startles
NEAR_X, NEAR_Y = 260.0, 300.0
RECENCY = (0.30, 0.55, 0.8, 0.92)  # weight factor for the last 1..4 states


def night(hour):
    """0..1: how much the clock says "sleep"."""
    if hour is None:
        return 0.0
    h = hour % 24
    if h >= 23 or h < 6:
        return 1.0
    if h >= 21:
        return 0.4 + 0.3 * (h - 21) / 2
    if h < 8:
        return 0.5 * (8 - h) / 2
    return 0.0


class Life:
    def __init__(self, rng):
        self.lazy = rng.uniform(0.7, 1.3)  # >1: prefers sitting
        self.curious = rng.uniform(0.3, 1.0)  # follows / notices the cursor
        self.jumpy = rng.uniform(0.4, 1.0)  # startles easily
        self.home = rng.uniform(0.1, 0.9)  # favourite spot, fraction of the floor
        self.energy = rng.uniform(0.6, 0.9)
        self.bored = rng.uniform(0.1, 0.4)
        self.hist = deque(maxlen=4)
        self.user_idle = 0.0  # seconds the cursor has not moved
        self.attention = 0.0  # 0..1 how much the cursor is doing something close by
        self._cx = self._cy = None
        self.cursor_speed = 0.0
        self._cool = 0.0  # no new startle before this runs out

    def note(self, name):
        self.hist.append(name)

    # ---- needs -------------------------------------------------------
    def tick(self, dt, ctx, name):
        if name in ACTIVE:
            self.energy -= 0.0015 * dt
            self.bored -= 0.02 * dt
        elif name == 'sit':
            self.energy += 0.012 * dt
            self.bored += 0.008 * dt
        else:
            self.energy += 0.001 * dt
            self.bored += 0.01 * dt
        self._cool = max(0.0, self._cool - dt)
        self._cursor(dt, ctx)
        self.energy = min(1.0, max(0.0, self.energy))
        self.bored = min(1.0, max(0.0, self.bored))

    def _cursor(self, dt, ctx):
        x, y = ctx.target_x, ctx.target_y
        if self._cx is None or dt <= 0:
            self._cx, self._cy = x, y
            return
        v = ((x - self._cx) ** 2 + (y - self._cy) ** 2) ** 0.5 / dt
        self._cx, self._cy = x, y
        self.cursor_speed += (v - self.cursor_speed) * min(1.0, dt * 8)
        self.user_idle = self.user_idle + dt if v < 5 else 0.0
        near = self._near(ctx)
        moving = self.cursor_speed > 40
        self.attention = min(1.0, self.attention + dt * 0.4) if near and moving else max(0.0, self.attention - dt * 0.15)
        if near and moving:
            self.bored = max(0.0, self.bored - 0.03 * dt)  # novelty

    def _near(self, ctx):
        cx = ctx.body.x + ctx.size[0] / 2
        cy = ctx.body.y + ctx.size[1] / 2
        return abs(ctx.target_x - cx) < NEAR_X and abs(ctx.target_y - cy) < NEAR_Y

    # ---- choices -----------------------------------------------------
    def weights(self, opts, ctx):
        e, b = self.energy, self.bored
        tired = (1 - e) ** 2
        out = []
        for n, w in opts:
            if len(opts) > 1:
                for i, h in enumerate(reversed(self.hist)):
                    if h == n:
                        w *= RECENCY[i]
            if n == 'walk':
                w *= (0.35 + e) * (0.5 + b) / self.lazy * (1.0 - 0.5 * night(ctx.hour))
            elif n == 'sit':
                w *= (0.6 + 1.5 * (1 - e)) * self.lazy
            elif n == 'react':
                w *= (0.2 + 1.3 * b) * (0.4 + e)
            elif n in ('mine', 'chop', 'slash'):
                w *= 0.4 + 1.2 * b
            elif n == 'pillar':
                w *= 0.3 + 1.5 * tired + 0.4 * b
            elif n == 'idle':
                w *= 1.3 - 0.6 * b
            out.append(max(w, 0.01))
        return out

    def dur_scale(self, name):
        if name == 'sit':
            return 0.7 + 0.8 * (1 - self.energy) * self.lazy
        if name == 'idle':
            return 1.3 - 0.7 * self.bored
        return 1.0

    def pace(self):
        """Walking speed factor: brisk when rested, slow when tired."""
        return 0.65 + 0.6 * self.energy

    def wants_climb(self, ctx):
        """Standing at a wall: climb it instead of turning around? Bored and rested pets climb more."""
        return ctx.rng.random() < 0.08 + 0.5 * self.bored * self.energy * self.curious

    def glance_dir(self, ctx):
        """Which way an idle MinePet looks next: the cursor if it is interesting, else anywhere."""
        if self.attention > 0.3 or (self._near(ctx) and ctx.rng.random() < self.curious):
            return 1 if ctx.target_x >= ctx.body.x + ctx.size[0] / 2 else -1
        return ctx.rng.choice((-1, 1))

    def pick_goal(self, ctx):
        """Floor x (sprite left edge) to walk to."""
        lo, hi = ctx.bounds.left, ctx.bounds.right - ctx.size[0]
        x, r = ctx.body.x, ctx.rng
        span = max(hi - lo, 1.0)
        if self.attention > 0.4 and r.random() < self.curious:
            side = 1 if x < ctx.target_x else -1  # stop short of the cursor, like an inspection
            goal = ctx.target_x - ctx.size[0] / 2 - side * r.uniform(90, 200)
        elif r.random() < 0.2:
            goal = lo + self.home * span + r.uniform(-40, 40)
        elif r.random() < 0.6:
            goal = x + r.choice((-1, 1)) * r.uniform(80, 260)
        else:
            goal = r.uniform(lo, hi)
        goal = min(max(goal, lo), hi)
        if abs(goal - x) < 40:  # not worth a walk: go the other way instead
            goal = min(max(x - (1 if goal >= x else -1) * r.uniform(80, 200), lo), hi)
            if abs(goal - x) < 40:
                goal = hi if x - lo < hi - x else lo
        return goal

    # ---- interruptions ----------------------------------------------
    def interrupt(self, ctx, name):
        """React to what the user is doing right now; return a state name or None."""
        if self._cool > 0 or name not in ('idle', 'walk', 'sit'):
            return None
        if self.cursor_speed < STARTLE_SPEED or not self._near(ctx):
            return None
        if ctx.rng.random() > self.jumpy * 0.5:
            self._cool = 3.0
            return None
        self._cool = 20.0
        return 'react'
