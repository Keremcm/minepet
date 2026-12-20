import os
from typing import NamedTuple


class Area(NamedTuple):
    left: float
    top: float
    right: float
    bottom: float


def is_wayland() -> bool:
    return os.environ.get("XDG_SESSION_TYPE") == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))


def prepare_env() -> None:
    # Wayland forbids client-side window positioning; XWayland allows it
    if is_wayland():
        os.environ.setdefault("QT_QPA_PLATFORM", "xcb")


def window_flags():
    from PyQt6.QtCore import Qt
    flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
             | Qt.WindowType.Tool | Qt.WindowType.NoDropShadowWindowHint)
    if os.environ.get("QT_QPA_PLATFORM") == "xcb":
        # Tool alone still shows in KWin's task manager; an unmanaged window never gets a taskbar entry
        flags |= Qt.WindowType.X11BypassWindowManagerHint
    return flags


def apply_window_hints(widget) -> None:
    from PyQt6.QtCore import Qt
    widget.setWindowFlags(window_flags())
    widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    widget.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


def screen_at(point):
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QGuiApplication
    # pet center may sit off-screen mid-fall; fall back to primary
    return QGuiApplication.screenAt(QPoint(int(point[0]), int(point[1]))) or QGuiApplication.primaryScreen()


def work_area(screen, point=None) -> Area:
    # availableGeometry excludes panels on X11/Windows/macOS (Windows/macOS untested);
    # pass point=(x, y) to use the monitor under the pet instead
    if point is not None:
        screen = screen_at(point)
    g = screen.availableGeometry()
    return Area(g.left(), g.top(), g.left() + g.width(), g.top() + g.height())


def mask_is_safe() -> bool:
    """Shaped windows flicker black on XWayland when the mask changes, so they stay off there."""
    return not is_wayland()


def clear_click_mask(widget) -> None:
    """Back to a plain rectangular window (transparent pixels swallow clicks again)."""
    if getattr(widget, "_mask_key", None) is not None:
        widget._mask_key = None
        widget.clearMask()


def update_click_mask(widget, image) -> None:
    from PyQt6.QtGui import QBitmap, QImage, QRegion
    # skip identical frames: setMask is the costly part and sprites repeat
    key = image.cacheKey()
    if getattr(widget, "_mask_key", None) == key:
        return
    widget._mask_key = key
    size = image.deviceIndependentSize().toSize()
    a = image.convertToFormat(QImage.Format.Format_ARGB32).createAlphaMask()
    if a.size() != size:
        a = a.scaled(size)  # sprite is tiny, so this stays cheap
    widget.setMask(QRegion(QBitmap.fromImage(a)))
