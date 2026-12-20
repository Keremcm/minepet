import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QColor, QImage  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from minepet import skins, voxel  # noqa: E402

_APP = QApplication.instance() or QApplication([])


def _png(path, w=64, h=64, color="#aa3344"):
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(color))
    assert img.save(str(path))
    return path


def test_default_skin_ships_and_is_valid():
    assert skins.DEFAULT.is_file()
    ok, msg = skins.check(skins.DEFAULT)
    assert ok, msg
    assert skins.DEFAULT in skins.available()


def test_check_rejects_the_wrong_things(tmp_path):
    assert not skins.check(tmp_path / "nope.png")[0]
    bad = tmp_path / "bad.png"
    bad.write_text("not an image")
    assert not skins.check(bad)[0]
    assert not skins.check(_png(tmp_path / "wrong.png", 128, 128))[0]
    assert skins.check(_png(tmp_path / "legacy.png", 64, 32))[0]  # old skins are fine


def test_install_copies_and_never_overwrites(config_dir, tmp_path):
    src = _png(tmp_path / "steve.png")
    first = skins.install(src)
    assert first == config_dir / "skins" / "steve.png" and first.is_file()
    second = skins.install(src)
    assert second.name == "steve-1.png"  # the first one is kept
    assert skins.install(first) == first  # installing a skin already in place is a no-op


def test_install_rejects_a_non_skin(config_dir, tmp_path):
    bad = _png(tmp_path / "huge.png", 200, 200)
    try:
        skins.install(bad)
    except ValueError as e:
        assert "not a skin" in str(e)
    else:
        raise AssertionError("expected ValueError")


def test_resolve_by_name_path_and_fallback(config_dir, tmp_path):
    p = skins.install(_png(tmp_path / "alex.png"))
    assert skins.resolve("alex") == p
    assert skins.resolve("alex.png") == p
    assert skins.resolve(str(p)) == p
    assert skins.resolve("") == skins.DEFAULT
    assert skins.resolve("does-not-exist") == skins.DEFAULT


def test_user_skins_come_first(config_dir, tmp_path):
    mine = skins.install(_png(tmp_path / "default.png"))
    got = skins.available()
    assert got[0] == mine  # a user skin shadows the bundled one with the same name
    assert sum(1 for s in got if s.name == "default.png") == 1


def test_guess_model(tmp_path):
    img = QImage(64, 64, QImage.Format.Format_ARGB32)
    img.fill(QColor("#ffffff"))
    for y in range(20, 32):  # blank the 4th arm column: that is what a slim skin looks like
        img.setPixelColor(47, y, QColor(0, 0, 0, 0))
    slim = tmp_path / "slim.png"
    img.save(str(slim))
    assert skins.guess_model(slim) == "slim"
    assert skins.guess_model(_png(tmp_path / "classic.png")) == "classic"
    assert skins.guess_model(skins.DEFAULT) == "classic"


def test_legacy_skin_mirrors_the_missing_limbs():
    """A 64x32 skin has no left arm or leg; load_skin copies the right ones, flipped."""
    def px(x, y):
        return '#%02x%02x00' % (x, y)
    g = voxel.load_skin(px, 32)
    assert all(g[y][x] is None for y in range(32, 64) for x in range(0, 16))  # legs area stays empty...
    arm_l_front = voxel.CLASSIC['arm_l'][3]
    assert g[52][36] is not None  # ...but the mirrored left arm was written into row 52
    assert arm_l_front == (32, 48)
    # the left arm's front row is the right arm's front row, reversed
    right = [g[20 + 0][44 + i] for i in range(4)]
    left = [g[52 + 0][36 + i] for i in range(4)]
    assert left == right[::-1]


def test_classic_and_slim_models():
    voxel.set_model('slim')
    assert voxel.PARTS['arm_r'][0] == (3, 12, 4)
    voxel.set_model('classic')
    assert voxel.PARTS['arm_r'][0] == (4, 12, 4)
    voxel.set_model('anything-else')
    assert voxel.PARTS['arm_r'][0] == (4, 12, 4)
