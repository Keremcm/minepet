import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QColor, QImage  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from minepet import skins, sprite  # noqa: E402

_APP = QApplication.instance() or QApplication([])


def _colors(img):
    return {img.pixelColor(x, y).name() for y in range(img.height()) for x in range(img.width())
            if img.pixelColor(x, y).alpha() >= 128}


def _flat_skin(path, color):
    img = QImage(64, 64, QImage.Format.Format_ARGB32)
    img.fill(QColor(color))
    assert img.save(str(path))
    return path


def teardown_function():
    sprite.set_skin()  # back to the default for the next test


def test_default_skin_renders():
    sprite.set_skin()
    img = sprite.get_frame('idle', 0, 1, (0, 0), 4)
    assert img.width() > 0 and _colors(img)


def test_switching_skins_changes_the_picture(tmp_path):
    sprite.set_skin()
    before = _colors(sprite.get_frame('idle', 0, 1, (0, 0), 4))
    used = sprite.set_skin(_flat_skin(tmp_path / "green.png", "#11aa22"), name="")
    after = _colors(sprite.get_frame('idle', 0, 1, (0, 0), 4))
    assert used.name == "green.png"
    assert after == {"#11aa22"} and after != before  # the cached frames were dropped


def test_an_unreadable_skin_falls_back_to_the_default(tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not a png")
    sprite.set_skin(bad)
    assert sprite.skin_path() == skins.DEFAULT  # resolve() already refused it
    assert _colors(sprite.get_frame('idle', 0, 1, (0, 0), 4))


def test_name_tag_is_optional_and_from_the_file_name(tmp_path):
    p = _flat_skin(tmp_path / "Notch.png", "#11aa22")
    sprite.set_skin(p, name="auto")
    assert sprite.NAME == "Notch"
    with_tag = sprite.get_frame('idle', 0, 1, (0, 0), 4)
    sprite.set_skin(p, name="")
    assert sprite.NAME == ""
    without = sprite.get_frame('idle', 0, 1, (0, 0), 4)
    assert "#ffffff" in _colors(with_tag) and "#ffffff" not in _colors(without)


def test_long_names_are_cut_to_fit():
    sprite.set_skin(name="x" * 80)
    assert len(sprite.NAME) == sprite.TAG_MAX


def test_any_name_renders(tmp_path):
    """The tag uses a real font, so non-ASCII names work too (the old hand-made alphabet could not)."""
    for name in ("Ömer", "player_42", "ZZZ"):
        sprite.set_skin(name=name)
        assert "#ffffff" in _colors(sprite.get_frame('idle', 0, 1, (0, 0), 4)), name


def test_every_animation_frame_renders_with_a_slim_skin(tmp_path):
    img = QImage(64, 64, QImage.Format.Format_ARGB32)
    img.fill(QColor("#cc8844"))
    for y in range(20, 32):
        img.setPixelColor(47, y, QColor(0, 0, 0, 0))
    p = tmp_path / "slim.png"
    img.save(str(p))
    sprite.set_skin(p)
    for anim, n in sprite.FRAME_COUNTS.items():
        for i in range(n):
            assert sprite.get_frame(anim, i, -1, (0, 0), 3).width() > 0, (anim, i)


def test_legacy_64x32_skin_renders(tmp_path):
    img = QImage(64, 32, QImage.Format.Format_ARGB32)
    img.fill(QColor("#4477cc"))
    p = tmp_path / "old.png"
    img.save(str(p))
    sprite.set_skin(p, name="")
    assert _colors(sprite.get_frame('walk', 1, 1, (0, 0), 4)) == {"#4477cc"}
