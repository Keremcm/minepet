import random

from minepet.physics import Body, Bounds
from minepet.anim import BYE_FRAMES, FRAME_S
from minepet.states import STATES, TRANSITIONS, Ctx, StateMachine

SIZE = (64, 64)


def mk(seed=1, x=500.0, y=None):
    b = Bounds(0, 0, 1000, 600)
    y = 600 - 64 if y is None else y
    return Ctx(Body(x, y), b, SIZE, random.Random(seed))


def run(sm, n, dt=1 / 60):
    seen = []
    for _ in range(n):
        sm.tick(dt)
        seen.append(sm.state.name)
    return seen


def test_registry():
    assert set(TRANSITIONS) <= set(STATES)
    for n in ('idle', 'walk', 'climb', 'sit', 'dragged', 'fall', 'react'):
        assert n in STATES


def test_deterministic_and_in_bounds():
    runs = []
    for _ in range(2):
        c = mk(7)
        sm = StateMachine(c)
        runs.append(run(sm, 6000))
        assert -1 <= c.body.x <= 1000 - 64 + 1 and -1 <= c.body.y <= 600 - 64 + 1
    assert runs[0] == runs[1]
    assert len(set(runs[0])) >= 4


def test_walk_turns_at_edge():
    c = mk(2, x=1000 - 64 - 1)
    sm = StateMachine(c)
    sm.force('walk')
    c.facing = 1
    c.rng = random.Random(99)
    sm.tick(0.1)
    assert c.body.x <= 1000 - 64
    assert sm.state.name == 'turn' and c.facing == -1


def test_climb_wall_then_fall():
    c = mk(3, x=0.0)
    sm = StateMachine(c)
    c.surface = 'wall_left'
    sm.force('climb')
    assert c.body.x == 0
    assert 'fall' in run(sm, 60 * 8) or 'idle' in run(sm, 1)
    assert c.body.x >= 0


def test_fall_lands_to_idle():
    c = mk(4, y=100.0)
    sm = StateMachine(c)
    sm.force('fall')
    run(sm, 300)
    assert c.body.y == 600 - 64 and sm.state.name != 'fall'


def test_dragged_stays_until_forced():
    sm = StateMachine(mk(5))
    sm.force('dragged')
    assert set(run(sm, 600)) == {'dragged'}
    sm.force('fall')
    assert sm.state.name == 'fall'


def test_react_returns():
    c = mk(6)
    sm = StateMachine(c)
    sm.force('react')
    assert 'react' in run(sm, 10)
    run(sm, 300)
    assert sm.state.name != 'react' and c.body.y == 600 - 64


def test_fall_wall_contact_slides():
    c = mk(8, x=900.0, y=100.0)
    sm = StateMachine(c)
    c.body.vx = 400.0
    sm.force('fall')
    seen = run(sm, 60)
    assert 'slide' in seen
    assert c.surface == 'wall_right' and c.body.x == 1000 - 64


def test_slide_ends_climb_or_fall():
    c = mk(9, x=0.0, y=100.0)
    c.surface = 'wall_left'
    sm = StateMachine(c)
    sm.force('slide')
    y0 = c.body.y
    run(sm, 30)
    assert 55 < (c.body.y - y0) / 0.5 < 65
    seen = run(sm, 300)
    assert 'fall' in seen and 'climb' not in seen


def test_slow_wall_hit_does_not_slide():
    c = mk(8, x=990.0, y=100.0)
    sm = StateMachine(c)
    c.body.vx = 50.0
    sm.force('fall')
    assert 'slide' not in run(sm, 60)


def test_walk_reversal_goes_through_turn():
    for seed in range(20):
        c = mk(seed, x=1000 - 64 - 1)
        sm = StateMachine(c)
        sm.force('walk')
        c.facing = 1
        sm.tick(0.1)
        if sm.state.name == 'turn':
            f = c.facing
            assert f == -1  # Turn flipped it
            break
    else:
        raise AssertionError('never turned')


def test_turn_flips_then_walks_keeping_facing():
    c = mk(3)
    sm = StateMachine(c)
    c.facing = 1
    sm.force('turn')
    assert c.facing == -1
    run(sm, 20)
    assert sm.state.name == 'walk' and c.facing == -1


def test_force_resets_surface_and_redirects_midair():
    c = mk(5, y=100.0)
    c.surface = 'wall_left'
    sm = StateMachine(c)
    for n in ('walk', 'sit', 'idle'):
        c.surface = 'wall_left'
        sm.force(n)
        assert sm.state.name == 'fall' and c.surface == 'floor'
    c.surface = 'wall_left'
    sm.force('climb')
    assert c.surface == 'wall_left'


def test_climb_snaps_rotated_width():
    c = mk(6)
    c.wall_w = 40
    c.surface = 'wall_right'
    sm = StateMachine(c)
    sm.force('climb')
    assert c.body.x == 1000 - 40


def test_snap_to_floor_on_bounds_change():
    c = mk(7)
    sm = StateMachine(c)
    sm.force('sit')
    c.bounds.bottom = 400
    sm.tick(0.01)
    assert c.body.y == 400 - 64


def test_dragged_timeout():
    c = mk(5)
    sm = StateMachine(c)
    sm.force('dragged')
    c.drag_alive = False
    sm.tick(0.01)
    assert sm.state.name == 'fall'


def _walk_into_the_edge(seed):
    """Walk with a goal past the right edge, so the pet reaches the wall."""
    c = mk(seed, x=1000 - 64 - 1)
    sm = StateMachine(c)
    sm.force('walk')
    c.goal_x, c.facing = c.bounds.right + 500, 1
    return {n for n in run(sm, 300) if n in ('turn', 'climb')}


def test_walk_at_the_edge_turns_or_climbs():
    """At a wall the pet either turns around or starts climbing -- both must happen over many seeds."""
    seen = set()
    for seed in range(40):
        seen |= _walk_into_the_edge(seed)
    assert seen == {'turn', 'climb'}


def test_walk_never_climbs_when_life_says_no(monkeypatch):
    import minepet.life as L
    monkeypatch.setattr(L.Life, 'wants_climb', lambda self, ctx: False)
    for seed in range(10):
        assert 'climb' not in _walk_into_the_edge(seed)


def test_climb_reaches_the_floor_again():
    c = mk(3, x=0.0)
    sm = StateMachine(c)
    sm.force('climb')
    assert c.surface in ('wall_left', 'wall_right')
    assert {'idle', 'fall'} & set(run(sm, 2000))


def test_long_fall_is_a_water_bucket_clutch():
    c = mk(1, y=100.0)
    sm = StateMachine(c)
    c.body.vy = 800.0
    sm.force('fall')
    seen = run(sm, 400)
    assert 'mlg' in seen and 'faint' not in seen
    assert seen[-1] != 'mlg' and c.body.y == c.bounds.bottom - c.size[1]  # back on the floor, water gone


def test_short_fall_just_lands():
    c = mk(1, y=500.0)
    sm = StateMachine(c)
    c.body.vy = 500.0
    sm.force('fall')
    seen = run(sm, 200)
    assert 'faint' not in seen and 'mlg' not in seen


def test_new_states_only_from_idle_and_return():
    new = {'mine', 'chop', 'slash', 'pillar'}
    for n in new | {'faint'}:
        assert TRANSITIONS[n] == [('idle', 1)] and n in STATES
    for k, o in TRANSITIONS.items():
        assert k == 'idle' or not new & {n for n, _ in o}
    c = mk(11)
    sm = StateMachine(c)
    seen = run(sm, 60 * 600)
    assert new <= set(seen)
    for a, b in zip(seen, seen[1:]):
        if b in new:
            assert a in ('idle', b)
    sm.force('mine')
    c.body.y = 100.0
    sm.force('mine')
    assert sm.state.name == 'fall'


def test_bye_finishes_and_stays():
    c = mk(12)
    sm = StateMachine(c)
    sm.force('bye')
    assert sm.state.name == 'bye' and not c.bye_done
    run(sm, int(BYE_FRAMES * FRAME_S * 60) - 30)  # just before the blast ends
    assert not c.bye_done
    run(sm, 60)
    assert c.bye_done and sm.state.name == 'bye'
    assert 'bye' not in TRANSITIONS and not any('bye' in {n for n, _ in o} for o in TRANSITIONS.values())


def test_bye_from_air_falls_first():
    c = mk(13, y=100.0)
    sm = StateMachine(c)
    sm.force('bye')
    assert sm.state.name == 'fall' and not c.bye_done
    run(sm, 600)
    assert c.body.y >= 600 - 64 - 1
    sm.force('bye')
    assert sm.state.name == 'bye'
    run(sm, int(BYE_FRAMES * FRAME_S * 60) + 60)
    assert c.bye_done


def test_bye_never_auto_entered():
    sm = StateMachine(mk(14))
    assert 'bye' not in run(sm, 60 * 300)

