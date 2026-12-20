from minepet.physics import Body, Bounds, step_fall, step_air, throw_velocity, clamp_to_bounds

B = Bounds(0, 0, 800, 600)
S = (64, 64)


def run(body, n=600):
    for i in range(n):
        if step_fall(body, 1 / 60, B, S):
            return i
    return None


def test_lands_on_floor():
    b = Body(100, 0)
    assert run(b) is not None
    assert b.y == B.bottom - S[1] and b.vy == 0


def test_bounces_then_rests():
    b = Body(100, 0)
    ys, rested = [], False
    for _ in range(600):
        rested = step_fall(b, 1 / 60, B, S)
        ys.append(b.y)
        if rested:
            break
    assert rested
    floor = B.bottom - S[1]
    assert any(y < floor - 1 for y in ys[ys.index(floor):])  # rose again after first hit


def test_clamp():
    b = Body(-50, 9999)
    clamp_to_bounds(b, B, S)
    assert (b.x, b.y) == (0, 536)
    b = Body(5000, -5)
    clamp_to_bounds(b, B, S)
    assert (b.x, b.y) == (736, 0)


def test_wall_contact_clamps_keeps_vx():
    b = Body(5, 100, vx=-500)
    assert step_air(b, 1 / 60, B, S) == "wall_left"
    assert b.x == 0 and b.vx == -500
    b = Body(735, 100, vx=500)
    assert step_air(b, 1 / 60, B, S) == "wall_right"
    assert b.x == 736


def test_ceiling_reflects():
    b = Body(100, 2, vy=-600)
    assert step_air(b, 1 / 60, B, S) == "ceiling"
    assert b.y == 0 and b.vy > 0


def test_no_contact_and_floor():
    assert step_air(Body(100, 100), 1 / 60, B, S) is None
    assert step_air(Body(100, 540, vy=800), 1 / 60, B, S) == "floor"


def test_no_velocity_pile_up_on_edge():
    b = Body(0, 100, vx=-300)
    for _ in range(30):
        step_air(b, 1 / 60, B, S)
    assert b.vx == -300 and b.x == 0


def test_throw_velocity():
    s = [(0.0, 0, 0), (0.05, 10, 0), (0.1, 20, -10)]
    assert throw_velocity(s) == (110.0, -55.0)
    assert throw_velocity([(0, 0, 0)]) == (0.0, 0.0)


def test_throw_old_samples_ignored_and_capped():
    s = [(0.0, 0, 0), (1.0, 5000, 0), (1.05, 5100, 0)]
    vx, vy = throw_velocity(s)
    assert abs(vx - 1100) < 1e-6 and vy == 0
    vx, vy = throw_velocity([(0, 0, 0), (0.01, 3000, 4000)])
    assert abs((vx * vx + vy * vy) ** 0.5 - 1400) < 1e-6
