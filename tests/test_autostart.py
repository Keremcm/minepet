import sys

import pytest

from minepet import autostart


@pytest.mark.skipif(sys.platform == "win32", reason="Linux-only: systemd, XDG and install.sh")
def test_desktop_fallback_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(autostart, "_has_unit", lambda: False)
    assert not autostart.is_enabled()
    assert autostart.set_enabled(True) and autostart.is_enabled()
    assert "Exec=" in (tmp_path / "autostart" / "minepet.desktop").read_text()
    assert autostart.set_enabled(False) and not autostart.is_enabled()


@pytest.mark.skipif(sys.platform == "win32", reason="Linux-only: systemd, XDG and install.sh")
def test_systemd_path_uses_enable_disable(monkeypatch):
    calls = []

    class R:
        returncode = 0

    monkeypatch.setattr(autostart, "_has_unit", lambda: True)
    monkeypatch.setattr(autostart, "_systemctl", lambda *a: calls.append(a) or R())
    assert autostart.set_enabled(True) and autostart.set_enabled(False)
    assert calls == [("enable", "minepet.service"), ("disable", "minepet.service")]


def test_windows_run_key(monkeypatch):
    import sys
    import types
    store = {}

    class K:
        def __enter__(self): return self
        def __exit__(self, *a): return False

    fake = types.SimpleNamespace(
        HKEY_CURRENT_USER=0, KEY_SET_VALUE=2, REG_SZ=1,
        OpenKey=lambda *a: K(),
        SetValueEx=lambda k, n, r, t, v: store.__setitem__(n, v),
        QueryValueEx=lambda k, n: (store[n], 1) if n in store else (_ for _ in ()).throw(FileNotFoundError()),
        DeleteValue=lambda k, n: store.pop(n),
    )
    monkeypatch.setitem(sys.modules, "winreg", fake)
    monkeypatch.setattr(sys, "platform", "win32")
    assert not autostart.is_enabled()
    assert autostart.set_enabled(True) and autostart.is_enabled()
    assert "MinePet" in store
    assert autostart.set_enabled(False) and not autostart.is_enabled()
