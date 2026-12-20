"""User settings: read from and written back to a small JSON file.

Unknown keys are kept on save, so a hand-edited file never loses comments-by-convention or
settings a newer version adds.
"""
import json
import os
from pathlib import Path

DEFAULTS = {
    "scale": 4,            # screen pixels per skin pixel
    "speed": 1.0,          # walking speed multiplier
    "fps": 60,
    "idle_fps": 20,        # used while standing, sitting or falling asleep
    "skin": "",            # skin name or path; "" = the bundled default
    "model": "auto",       # auto | classic | slim  (arm width)
    "name": "auto",        # name tag above the head; "auto" = the skin's file name, "" = no tag
    "click_through": True,  # let clicks on transparent pixels reach the window underneath
}
APP_DIR = "minepet"


def config_dir() -> Path:
    env = os.environ.get("MINEPET_CONFIG_DIR")
    if env:
        return Path(env)
    try:
        from PyQt6.QtCore import QStandardPaths
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
        if base:
            b = Path(base)
            # Qt may already end the path with the application name
            return b if b.name.lower() == APP_DIR else b / APP_DIR
    except ImportError:
        pass
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / APP_DIR


def _path() -> Path:
    return config_dir() / "config.json"


def _num(v, kind, lo, hi, default):
    # bool is an int subclass; reject it explicitly
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return default
    if kind is int and isinstance(v, float) and not v.is_integer():
        return default
    return min(max(kind(v), lo), hi)


def _text(v, default, allowed=None):
    if not isinstance(v, str):
        return default
    v = v.strip()
    if allowed is not None and v.lower() not in allowed:
        return default
    return v


def _raw() -> dict:
    try:
        data = json.loads(_path().read_text())
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def load() -> dict:
    cfg = dict(DEFAULTS)
    data = _raw()
    d = DEFAULTS
    cfg["scale"] = _num(data.get("scale"), int, 1, 16, d["scale"])
    cfg["speed"] = _num(data.get("speed"), float, 0.1, 5.0, d["speed"])
    cfg["fps"] = _num(data.get("fps"), int, 10, 120, d["fps"])
    cfg["idle_fps"] = _num(data.get("idle_fps"), int, 5, cfg["fps"], min(d["idle_fps"], cfg["fps"]))
    cfg["skin"] = _text(data.get("skin"), d["skin"])
    cfg["model"] = _text(data.get("model"), d["model"], {"auto", "classic", "slim"}).lower()
    cfg["name"] = data.get("name") if isinstance(data.get("name"), str) else d["name"]
    cv = data.get("click_through")
    cfg["click_through"] = cv if isinstance(cv, bool) else d["click_through"]
    return cfg


def save(values: dict) -> bool:
    """Merge values into the config file. Returns success; never raises."""
    data = _raw()
    data.update(values)
    p = _path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        tmp.replace(p)  # atomic: a crash mid-write never leaves half a config
        return True
    except OSError:
        return False
