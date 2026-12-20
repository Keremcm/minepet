import random
import time
from collections import deque
from pathlib import Path

from PyQt6.QtCore import QPoint, Qt, QTimer, QUrl
from PyQt6.QtGui import QCursor, QDesktopServices, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (QApplication, QFileDialog, QInputDialog, QMenu, QSystemTrayIcon,
                             QWidget)

from . import autostart, config, platform, skins, sprite
from .anim import BYE_FRAMES, FRAME_S
from .physics import Body, Bounds, clamp_to_bounds, throw_velocity
from .states import STATES, Ctx, StateMachine

SPEEDS = (0.5, 1.0, 2.0)
SCALES = (2, 3, 4, 6, 8)
# Minecraft inventory look: grey panel with a raised bevel, dark text, slot-style highlight and checkboxes
MENU_QSS = """
QMenu { background: #c6c6c6; color: #3f3f3f; padding: 4px; font-family: "Consolas", "DejaVu Sans Mono", "Courier New", monospace; font-size: 13px;
        font-weight: bold; border: 4px solid; border-color: #ffffff #555555 #555555 #ffffff; }
QMenu::item { padding: 5px 26px 5px 26px; background: #c6c6c6; border: 2px solid #c6c6c6; }
QMenu::item:selected { background: #8b8b8b; color: #ffffff; border: 2px solid; border-color: #555555 #ffffff #ffffff #555555; }
QMenu::separator { height: 3px; background: #8b8b8b; margin: 4px 2px; }
QMenu::indicator { width: 12px; height: 12px; margin-left: 6px; background: #8b8b8b; border: 2px solid;
                   border-color: #555555 #ffffff #ffffff #555555; }
QMenu::indicator:checked { background: #4ec74e; }
QMenu::right-arrow { width: 8px; height: 8px; margin-right: 6px; }
"""
ANIM_NAMES = {'idle': 'Stand', 'walk': 'Walk', 'turn': 'Turn around', 'sit': 'Sit', 'react': 'Jump',
              'mine': 'Mine with a pickaxe', 'chop': 'Chop with an axe', 'slash': 'Swing a sword',
              'pillar': 'Angry: dirt pillar', 'faint': 'Faint', 'climb': 'Climb a wall',
              'mlg': 'Water bucket clutch'}
SLOW = ('idle', 'sit')  # states that render at idle_fps


class MinePetWindow(QWidget):
    def __init__(self, app, overrides=None):
        super().__init__()
        self.cfg = config.load()
        self.cfg.update({k: v for k, v in (overrides or {}).items() if k in self.cfg})
        self.frame, self.t_anim, self.eye, self.blink = 0, 0.0, (0.0, 0.0), False
        self._press = None  # (global pos, offset in window) while the button is down
        self._dragging = False
        self._samples = deque(maxlen=16)  # (t, x, y) window positions during drag
        self._rot = {}  # rotated wall images, small cache
        self._blink_in, self._blink_left = random.uniform(2, 6), 0.0
        self._grow_dx = 0.0  # x shift applied when the canvas grew, undone on shrink
        self._app = app
        self._quit_t = None  # seconds since quit_with_bye started; None = not quitting
        self._air_t = 0.0
        self._quit_sent = False
        self._bye_t = 0.0
        self._last_anim = 'idle'
        platform.apply_window_hints(self)
        sprite.set_skin(self.cfg["skin"], self.cfg["model"], self.cfg["name"])
        self._img = None
        self._refresh()
        area = platform.work_area(self.screen())
        size = (self.width(), self.height())
        self.ctx = Ctx(Body(area.right - size[0] - 50, area.bottom - size[1]), self._bounds(), size,
                       random.Random(), speed=self.cfg["speed"])
        self.sm = StateMachine(self.ctx)
        self._place()

        self.tray = QSystemTrayIcon(QIcon(QPixmap.fromImage(self._img)), self)
        self._menu = QMenu()
        self._menu.setStyleSheet(MENU_QSS)
        self._menu.addAction("Sit", lambda: self._quit_t is None and self.sm.force('sit'))
        self._menu.addAction("Walk", lambda: self._quit_t is None and self.sm.force('walk'))
        anims = self._menu.addMenu("Animations")
        for n in STATES:  # every state with its own pose; fall/slide/drag need a surface, bye quits
            if n in ('dragged', 'fall', 'slide', 'bye'):
                continue
            a = anims.addAction(ANIM_NAMES.get(n, n), lambda _=False, n=n: self._play(n))
            a.setData(n)
        self._menu.addSeparator()
        self._skins = self._menu.addMenu("Skin")
        self._skins.aboutToShow.connect(self._fill_skins)
        self._menu.addAction("Name tag...", self._ask_name)
        sizes = self._menu.addMenu("Size")
        for v in SCALES:
            a = sizes.addAction(f"{v}x", lambda _=False, v=v: self._set_scale(v))
            a.setCheckable(True)
            a.setData(v)
        sizes.aboutToShow.connect(
            lambda m=sizes: [a.setChecked(a.data() == self.cfg["scale"]) for a in m.actions()])
        self._menu.addAction("Speed", self._cycle_speed)
        self._click = self._menu.addAction("Click-through")
        self._click.setCheckable(True)
        self._click.triggered.connect(self._set_click_through)
        self._menu.addSeparator()
        self._login = self._menu.addAction("Start at login")
        self._login.setCheckable(True)
        self._login.triggered.connect(self._set_login)
        self._menu.aboutToShow.connect(self._sync_menu)
        self._menu.addAction("Quit", self.quit_with_bye)
        self.tray.setContextMenu(self._menu)
        self.tray.show()

        self._clock = time.monotonic()
        self._timer = QTimer(self, interval=1000 // self.cfg["fps"])
        self._timer.timeout.connect(self._on_timer)
        self._timer.start()

    def _sync_menu(self):
        self._login.setChecked(autostart.is_enabled())
        self._click.setChecked(bool(self.cfg["click_through"]))
        self._click.setEnabled(platform.mask_is_safe())
        if not platform.mask_is_safe():
            self._click.setToolTip("Not available on XWayland: a shaped window flickers black there.")

    def _note(self, text):
        self.tray.showMessage(sprite.NAME or "MinePet", text)

    def _set_login(self, on: bool):
        if not autostart.set_enabled(on):
            self._login.setChecked(not on)
            self._note("Could not change the login setting.")

    def _set_click_through(self, on: bool):
        self.cfg["click_through"] = bool(on)
        config.save({"click_through": bool(on)})
        self._apply_mask(force=True)

    def _apply_mask(self, force=False):
        """Clicks on transparent pixels fall through to the window below, where that is safe."""
        if self.cfg["click_through"] and platform.mask_is_safe():
            platform.update_click_mask(self, self._img)
        elif force or getattr(self, "_mask_key", None) is not None:
            platform.clear_click_mask(self)

    def _cycle_speed(self):
        s = self.ctx.speed
        self.ctx.speed = next((v for v in SPEEDS if v > s), SPEEDS[0])
        self.cfg["speed"] = self.ctx.speed
        config.save({"speed": self.ctx.speed})

    def _set_scale(self, scale: int):
        self.cfg["scale"] = int(scale)
        config.save({"scale": int(scale)})
        self._rot.clear()
        self.ctx.cell_px = self.cfg["scale"]
        self._refresh()

    # --- skins ---
    def _fill_skins(self):
        """Rebuilt every time: the user may have dropped a PNG into the folder meanwhile."""
        m = self._skins
        m.clear()
        current = sprite.skin_path().resolve()
        for s in skins.available():
            a = m.addAction(s.stem, lambda _=False, s=s: self._set_skin(s))
            a.setCheckable(True)
            a.setChecked(s.resolve() == current)
        m.addSeparator()
        m.addAction("Add a skin file...", self._add_skin)
        m.addAction("Open the skins folder", self._open_skins_dir)

    def _set_skin(self, path):
        used = sprite.set_skin(path, self.cfg["model"], self.cfg["name"])
        config.save({"skin": used.name})
        self.cfg["skin"] = used.name
        self._rot.clear()
        self._refresh()
        self.tray.setIcon(QIcon(QPixmap.fromImage(self._img)))

    def _add_skin(self):
        path, _ = QFileDialog.getOpenFileName(None, "Choose a skin (64x64 PNG)", str(Path.home()),
                                              "Minecraft skin (*.png)")
        if not path:
            return
        try:
            self._set_skin(skins.install(path))
        except (ValueError, OSError) as e:
            self._note(str(e))

    def _open_skins_dir(self):
        d = skins.user_dir()
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self._note(str(e))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _ask_name(self):
        cur = sprite.NAME
        text, ok = QInputDialog.getText(None, "Name tag", "Text above the head (empty for none):", text=cur)
        if not ok:
            return
        name = text.strip()[:sprite.TAG_MAX]
        self.cfg["name"] = name
        config.save({"name": name})
        sprite.set_skin(sprite.skin_path(), self.cfg["model"], name)
        self._rot.clear()
        self._refresh()

    def _bounds(self):
        b, (w, h) = self.ctx_body_center()
        a = platform.work_area(None, point=(b.x + w / 2, b.y + h / 2))
        return Bounds(a.left, a.top, a.right, a.bottom)

    def ctx_body_center(self):
        c = getattr(self, "ctx", None)
        if c is None:
            return Body(self.x(), self.y()), (self.width(), self.height())
        return c.body, c.size

    def _refresh(self):
        c = getattr(self, "ctx", None)
        anim = STATES[self.sm.state.name].anim if hasattr(self, "sm") else 'idle'
        facing = c.facing if c else 1
        dpr = self.devicePixelRatioF()
        eye = (round(self.eye[0]), round(self.eye[1]))  # 1px shift only, so it rarely changes
        surf = c.surface if c else 'floor'
        scale = self.cfg["scale"]
        key = (anim, self.frame, facing, eye, self.blink, surf, scale, dpr)
        img = self._rot.get(key)
        if img is None:
            img = sprite.get_frame(anim, self.frame, facing, eye, scale, dpr, blink=self.blink)
            if len(self._rot) > 64:
                self._rot.clear()
            self._rot[key] = img
        if c and surf != 'floor':
            c.wall_w = round(img.deviceIndependentSize().width())
        if self._img is not None and img.cacheKey() == self._img.cacheKey():
            return
        old = (self.width(), self.height()) if self._img is not None else None
        self._img = img
        self.setFixedSize(img.deviceIndependentSize().toSize())
        if old and c:  # keep the pet planted when the canvas size changes
            nw, nh = self.width(), self.height()
            if surf == 'floor' and c.body.y >= c.bounds.bottom - old[1] - 1:
                c.body.y = c.bounds.bottom - nh
            if surf == 'floor':  # canvas grows on both sides: keep the body where it was, undo on shrink
                x0, y0 = c.body.x, c.body.y
                if nw > old[0]:
                    c.body.x -= (nw - old[0]) / 2
                    clamp_to_bounds(c.body, c.bounds, (nw, nh))  # never leave the screen, even for a frame
                    self._grow_dx = c.body.x - x0
                else:
                    c.body.x -= self._grow_dx
                    self._grow_dx = 0.0
                if self._dragging and self._press:  # keep the grab point under the cursor
                    g0, off = self._press
                    self._press = (g0, QPoint(off.x() + round(x0 - c.body.x), off.y() + round(c.body.y - y0)))
            elif surf == 'wall_right':
                c.body.x += old[0] - nw
        self._apply_mask()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)  # replace pixels, never blend with stale buffer
        p.fillRect(self.rect(), Qt.GlobalColor.transparent)
        p.drawImage(0, 0, self._img)

    def _place(self):
        b = self.ctx.body
        self.move(round(b.x), round(b.y))

    def _on_timer(self):
        now = time.monotonic()
        dt, self._clock = min(now - self._clock, 0.1), now  # cap so a stall doesn't teleport
        self.tick(dt)

    def tick(self, dt: float):
        c = self.ctx
        c.size = (self.width(), self.height())
        if self._dragging and not (QApplication.mouseButtons() & Qt.MouseButton.LeftButton):
            self._cancel_drag()  # release was lost (grab stolen)
        c.bounds = self._bounds()  # also while dragging: aura clamps to the current monitor
        if self._dragging:
            c.drag_alive = True
        else:
            self.sm.tick(dt)
            clamp_to_bounds(c.body, c.bounds, c.size)
        # eye follows the global cursor
        cur = QCursor.pos()
        c.target_x = cur.x()
        c.target_y = cur.y()
        lt = time.localtime()
        c.hour = lt.tm_hour + lt.tm_min / 60
        c.cell_px = self.cfg["scale"]
        dx, dy = cur.x() - (c.body.x + c.size[0] / 2), cur.y() - (c.body.y + c.size[1] / 2)
        n = max((dx * dx + dy * dy) ** 0.5, 1.0)
        self.eye = (dx / n * min(n / 200, 1), dy / n * min(n / 200, 1))
        self._blink_in -= dt
        if self._blink_in <= 0:
            self._blink_left = 0.15 if self._blink_left <= 0 else self._blink_left
            self._blink_in = random.uniform(2, 6)
        self.blink = self._blink_left > 0
        self._blink_left = max(0.0, self._blink_left - dt)
        if self._quit_t is not None:
            self._quit_step(dt)
        n_fr = sprite.FRAME_COUNTS.get(STATES[self.sm.state.name].anim, 1)
        if STATES[self.sm.state.name].anim in sprite.ONCE:  # play once, hold the last frame
            self._bye_t += dt
            self.frame = min(int(self._bye_t / FRAME_S), n_fr - 1)
        elif c.anim_frame is not None:  # the state picks the frame (water bucket clutch)
            self.frame = c.anim_frame % n_fr
            self._bye_t = 0.0
        else:
            self._bye_t = 0.0
            if STATES[self.sm.state.name].anim != self._last_anim:
                self._last_anim, self.t_anim = STATES[self.sm.state.name].anim, 0.0  # sequences start at frame 0
            self.t_anim += dt
            self.frame = int(self.t_anim / FRAME_S) % n_fr
        self._refresh()
        c.size = (self.width(), self.height())
        self._place()
        fps = self.cfg["idle_fps"] if self.sm.state.name in SLOW else self.cfg["fps"]
        iv = 1000 // max(fps, 1)
        if self._timer.interval() != iv:
            self._timer.setInterval(iv)

    def quit_with_bye(self):
        if self._quit_t is not None:
            return  # idempotent
        self._quit_t, self._air_t = 0.0, 0.0
        self.sm.force('bye')  # airborne: redirected to fall, bye starts on landing (see _quit_step)

    def _quit_step(self, dt):
        if self._quit_sent:
            return
        self._quit_t += dt
        grounded = self._grounded()
        self._air_t = 0.0 if grounded else self._air_t + dt
        if grounded and self.sm.state.name != 'bye':
            self.sm.force('bye')
        if self.ctx.bye_done and self.sm.state.name == 'bye' or self._quit_t > BYE_FRAMES * FRAME_S + 3 or self._air_t > 2:
            self._quit_sent = True  # quit exactly once
            self._app.quit()

    def _grounded(self):
        c = self.ctx
        return (c.surface == 'floor' and self.sm.state.name not in ('fall', 'dragged')
                and c.body.y >= c.bounds.bottom - c.size[1] - 1)

    def _play(self, name):
        if self._quit_t is not None:
            return  # don't interrupt goodbye
        self.sm.force(name)

    def _cancel_drag(self):
        self._dragging, self._press = False, None
        self.ctx.drag_alive = True
        self.sm.force('fall')

    def focusOutEvent(self, e):
        if self._dragging:
            self._cancel_drag()
        super().focusOutEvent(e)

    # --- mouse ---
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            g = e.globalPosition().toPoint()
            self._press = (g, e.position().toPoint())
            self._pre = self.sm.state.name  # release forces 'react' before a double-click arrives
            self.ctx.drag_alive = True

    def mouseMoveEvent(self, e):
        if not self._press or not (e.buttons() & Qt.MouseButton.LeftButton):
            return
        g = e.globalPosition().toPoint()
        if not self._dragging and (g - self._press[0]).manhattanLength() > 6:
            self._dragging = True
            self._samples.clear()
            self.sm.force('dragged')
        if self._dragging:
            self.ctx.body.x = g.x() - self._press[1].x()
            self.ctx.body.y = g.y() - self._press[1].y()
            self.ctx.drag_alive = True
            self._samples.append((time.monotonic(), self.ctx.body.x, self.ctx.body.y))

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton or not self._press:
            return
        was_drag, self._dragging, self._press = self._dragging, False, None
        if was_drag:
            self._samples.append((time.monotonic(), self.ctx.body.x, self.ctx.body.y))  # holding still = no throw
            self.ctx.body.vx, self.ctx.body.vy = throw_velocity(list(self._samples))
            self.sm.force('fall')  # Fall keeps the velocity: flies along the throw
        else:
            self.sm.force('react')
        self._samples.clear()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.sm.force('idle' if getattr(self, '_pre', '') == 'sit' else
                          self.ctx.rng.choice(('react', 'sit')))

    def contextMenuEvent(self, e):
        self._menu.popup(e.globalPos())
