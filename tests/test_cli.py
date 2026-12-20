import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(*args, **env):
    e = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(ROOT), **env}
    return subprocess.run([sys.executable, "-m", "minepet.app", *args], capture_output=True, text=True,
                          cwd=ROOT, env=e, timeout=120)


def test_help():
    r = _run("--help")
    assert r.returncode == 0 and "--skin" in r.stdout and "--list-skins" in r.stdout


def test_list_skins_shows_the_default():
    r = _run("--list-skins")
    assert r.returncode == 0, r.stderr
    assert "default" in r.stdout and "Drop more" in r.stdout


def test_config_path(tmp_path):
    r = _run("--config", MINEPET_CONFIG_DIR=str(tmp_path))
    assert r.returncode == 0 and r.stdout.strip() == str(tmp_path / "config.json")


def test_bad_skin_is_refused(tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_text("nope")
    r = _run("--skin", str(bad), "--save", MINEPET_CONFIG_DIR=str(tmp_path))
    assert r.returncode == 2 and "not a readable image" in r.stderr
    assert not (tmp_path / "config.json").exists()  # nothing was saved


def test_save_writes_the_options(tmp_path):
    r = _run("--name", "Pet", "--scale", "6", "--save", "--config", MINEPET_CONFIG_DIR=str(tmp_path))
    assert r.returncode == 0  # --config prints and exits before the window opens
    r = _run("--name", "Pet", "--scale", "6", "--save", "--list-skins", MINEPET_CONFIG_DIR=str(tmp_path))
    assert r.returncode == 0, r.stderr
    import json
    saved = json.loads((tmp_path / "config.json").read_text())
    assert saved["name"] == "Pet" and saved["scale"] == 6


def test_the_pet_starts_and_quits():
    r = _run(MINEPET_QUIT_MS="900")
    assert r.returncode == 0, r.stderr
