import json

from minepet import config


def _load(tmp_path, monkeypatch, data):
    p = tmp_path / "c.json"
    p.write_text(data if isinstance(data, str) else json.dumps(data))
    monkeypatch.setattr(config, "_path", lambda: p)
    return config.load()


def test_defaults_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "_path", lambda: tmp_path / "none.json")
    assert config.load() == config.DEFAULTS


def test_clamp(tmp_path, monkeypatch):
    c = _load(tmp_path, monkeypatch, {"scale": 99, "speed": 0, "fps": 500, "idle_fps": 900})
    assert (c["scale"], c["speed"], c["fps"], c["idle_fps"]) == (16, 0.1, 120, 120)


def test_bad_types(tmp_path, monkeypatch):
    c = _load(tmp_path, monkeypatch, {"scale": "x", "speed": True, "fps": None, "idle_fps": 2.5,
                                      "skin": 7, "model": "huge", "click_through": "yes"})
    assert c["skin"] == "" and c["model"] == "auto" and c["click_through"] is True
    assert c == config.DEFAULTS
    assert _load(tmp_path, monkeypatch, "[1]") == config.DEFAULTS


def test_idle_le_fps(tmp_path, monkeypatch):
    c = _load(tmp_path, monkeypatch, {"fps": 10, "idle_fps": 1})
    assert c["fps"] == 10 and c["idle_fps"] == 5


def test_text_options(tmp_path, monkeypatch):
    c = _load(tmp_path, monkeypatch, {"skin": " alex.png ", "model": "SLIM", "name": "", "click_through": False})
    assert c["skin"] == "alex.png" and c["model"] == "slim" and c["name"] == "" and c["click_through"] is False


def test_save_roundtrip_keeps_unknown_keys(config_dir):
    (config_dir / "config.json").write_text(json.dumps({"scale": 6, "my_note": "hi"}))
    assert config.save({"speed": 2.0, "skin": "alex.png"})
    on_disk = json.loads((config_dir / "config.json").read_text())
    assert on_disk["my_note"] == "hi" and on_disk["scale"] == 6  # untouched
    c = config.load()
    assert (c["speed"], c["skin"], c["scale"]) == (2.0, "alex.png", 6)


def test_save_reports_failure(config_dir, monkeypatch):
    monkeypatch.setattr(config.Path, "mkdir", lambda *a, **k: (_ for _ in ()).throw(OSError("read-only")))
    assert config.save({"speed": 1.5}) is False


def test_config_dir_follows_the_env(config_dir):
    assert config.config_dir() == config_dir
