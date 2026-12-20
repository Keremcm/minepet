import collections
import random

from minepet.life import Life, night
from minepet.physics import Body, Bounds
from minepet.states import Ctx, StateMachine


def mk(seed=3, hour=14):
    c = Ctx(Body(500, 536), Bounds(0, 0, 1400, 600), (64, 64), random.Random(seed))
    c.hour = hour
    return c


def share(hour, seed=3, secs=600):
    c = mk(seed, hour)
    sm = StateMachine(c)
    t = collections.Counter()
    for _ in range(secs * 30):
        sm.tick(1 / 30)
        t[sm.state.name] += 1
    return t


def test_night_walks_less_than_day():
    assert share(2)['walk'] < share(14)['walk']


def test_night_curve():
    assert night(None) == 0 and night(3) == 1 and night(12) == 0


def test_walk_goes_to_goal_and_stops():
    c = mk()
    sm = StateMachine(c)
    sm.force('walk')
    goal = c.goal_x
    for _ in range(60 * 30):
        sm.tick(1 / 30)
        if sm.state.name != 'walk':
            break
    assert sm.state.name != 'walk'
    assert abs(c.body.x - goal) < 3 or sm.state.name == 'turn'


def test_no_immediate_repeats_and_variety():
    c = mk(5)
    sm = StateMachine(c)
    seq, last = [], None
    for _ in range(600 * 30):
        sm.tick(1 / 30)
        if sm.state.name != last:
            last = sm.state.name
            seq.append(last)
    assert len(set(seq)) >= 6
    assert all(a != b for a, b in zip(seq, seq[1:]))


def test_fast_swipe_startles_sitter():
    c = mk()
    sm = StateMachine(c)
    c.life.jumpy = 10  # always startles
    sm.force('sit')
    c.target_x, c.target_y = 500, 560
    sm.tick(1 / 30)
    c.target_x = 700
    sm.tick(1 / 30)  # 6000 px/s next to it
    assert sm.state.name == 'react'


def test_personality_differs_per_seed():
    a, b = Life(random.Random(1)), Life(random.Random(2))
    assert (a.lazy, a.curious, a.home) != (b.lazy, b.curious, b.home)
