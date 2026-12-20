import argparse
import os
import signal
import sys


def _args(argv):
    p = argparse.ArgumentParser(prog="minepet", description="A Minecraft-skin pet that lives on your desktop.")
    p.add_argument("--skin", metavar="NAME|PATH", help="skin to use (a name from --list-skins, or a PNG path)")
    p.add_argument("--name", metavar="TEXT", help='name tag above the head ("" for none)')
    p.add_argument("--model", choices=("auto", "classic", "slim"), help="arm width (default: auto-detected)")
    p.add_argument("--scale", type=int, metavar="N", help="screen pixels per skin pixel (1-16)")
    p.add_argument("--save", action="store_true", help="write the options above to the config file")
    p.add_argument("--list-skins", action="store_true", help="list the skins found and exit")
    p.add_argument("--config", action="store_true", help="print the config file path and exit")
    return p.parse_args(argv)


def main(argv=None) -> int:
    a = _args(sys.argv[1:] if argv is None else argv)

    from minepet import platform
    platform.prepare_env()  # must run before Qt is imported

    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication

    from minepet import config, skins

    if a.config:
        print(config.config_dir() / "config.json")
        return 0

    app = QApplication(sys.argv[:1])  # QImage needs an application for its image plugins

    over = {k: v for k, v in (("skin", a.skin), ("name", a.name), ("model", a.model), ("scale", a.scale))
            if v is not None}
    if a.skin:
        found = skins.find(a.skin)
        if found is None:
            ok, msg = skins.check(a.skin)
            print(msg if not ok else f"{a.skin}: no such skin (see --list-skins)", file=sys.stderr)
            return 2
        over["skin"] = str(found)
    if over and a.save and not config.save(over):
        print("could not write the config file", file=sys.stderr)

    if a.list_skins:
        for s in skins.available():
            print(f"{s.stem:<20} {s}")
        print(f"\nDrop more 64x64 skin PNGs into {skins.user_dir()}")
        return 0

    app.setQuitOnLastWindowClosed(False)  # the tray icon keeps the app alive
    from PyQt6.QtCore import QLockFile, QStandardPaths

    from minepet.window import MinePetWindow
    tmp = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation)
    who = os.getuid() if hasattr(os, "getuid") else os.environ.get("USERNAME", "user")
    lock = QLockFile(os.path.join(tmp, f"minepet-{who}.lock"))  # one pet per user; stale locks are found by PID
    if not lock.tryLock(0):
        print("minepet is already running", file=sys.stderr)
        return 0
    win = MinePetWindow(app, overrides=over)
    win.show()
    quit_ms = os.environ.get("MINEPET_QUIT_MS")  # for headless smoke runs
    if quit_ms:
        QTimer.singleShot(int(quit_ms), app.quit)
    # service stop must be instant: no goodbye animation on signals
    for name in ("SIGTERM", "SIGINT", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is not None:
            signal.signal(sig, lambda *_: app.quit())
    tick = QTimer()  # wakes the interpreter so Python signal handlers run
    tick.start(200)
    tick.timeout.connect(lambda: None)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
