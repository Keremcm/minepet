import os
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PyQt6.QtGui import QGuiApplication, QImage, QColor
from PyQt6.QtWidgets import QApplication, QWidget
from minepet import platform as P


def test_area_and_mask():
    app = QApplication.instance() or QApplication([])
    a = P.work_area(app.primaryScreen(), point=(5, 5))
    assert a.right > a.left and a.bottom > a.top
    assert P.screen_at((-99999, -99999)) is app.primaryScreen()
    img = QImage(8, 8, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    for x in range(4):
        img.setPixelColor(x, 0, QColor(255, 0, 0, 255))
    w = QWidget(); w.resize(8, 8)
    P.update_click_mask(w, img)
    assert w.mask().contains(__import__("PyQt6.QtCore", fromlist=["QPoint"]).QPoint(1, 0))
    assert not w.mask().contains(__import__("PyQt6.QtCore", fromlist=["QPoint"]).QPoint(6, 6))


def test_mask_can_be_cleared():
    app = QApplication.instance() or QApplication([])
    img = QImage(8, 8, QImage.Format.Format_ARGB32)
    img.fill(QColor(255, 0, 0, 255))
    w = QWidget(); w.resize(8, 8)
    P.update_click_mask(w, img)
    assert w._mask_key is not None
    P.clear_click_mask(w)
    assert w._mask_key is None and w.mask().isEmpty()
    P.clear_click_mask(w)  # idempotent


def test_mask_is_off_under_wayland(monkeypatch):
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    assert P.mask_is_safe() is False
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert P.mask_is_safe() is True
