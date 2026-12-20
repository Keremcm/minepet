import os
import shutil
import subprocess
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"  # Windows: per-user login entries

DESKTOP = (
    "[Desktop Entry]\nType=Application\nName=MinePet\nExec={exec}\n"
    "X-GNOME-Autostart-enabled=true\nNoDisplay=true\n"
)


def _desktop_path() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "minepet.desktop"


def _systemctl(*args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None


def _has_unit() -> bool:
    r = _systemctl("cat", "minepet.service")
    return r is not None and r.returncode == 0


def _win_command() -> str:
    if getattr(sys, "frozen", False):  # PyInstaller build: the exe itself
        return f'"{sys.executable}"'
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")  # no console window
    return f'"{w if w.exists() else exe}" -m minepet.app'


def _win_enabled() -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, "MinePet")
        return True
    except OSError:
        return False


def _win_set(on: bool) -> bool:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, "MinePet", 0, winreg.REG_SZ, _win_command())
            else:
                try:
                    winreg.DeleteValue(k, "MinePet")
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


def is_enabled() -> bool:
    if sys.platform == "win32":
        return _win_enabled()
    if _has_unit():
        r = _systemctl("is-enabled", "minepet.service")
        return r is not None and r.returncode == 0
    return _desktop_path().exists()


def set_enabled(on: bool) -> bool:
    """Start the pet at login. Windows: registry Run key. Linux: the systemd user unit, else an XDG autostart entry. Returns success."""
    if sys.platform == "win32":
        return _win_set(on)
    if _has_unit():
        r = _systemctl("enable" if on else "disable", "minepet.service")  # no --now: the running pet stays as is
        return r is not None and r.returncode == 0
    p = _desktop_path()
    try:
        if on:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(DESKTOP.format(exec=shutil.which("minepet") or f"{sys.executable} -m minepet.app"))
        else:
            p.unlink(missing_ok=True)
        return True
    except OSError:
        return False
