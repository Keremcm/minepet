import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# never touch the real config file or skin folder from a test run
_CFG = tempfile.mkdtemp(prefix="minepet-test-config-")
os.environ["MINEPET_CONFIG_DIR"] = _CFG

import pytest  # noqa: E402


@pytest.fixture
def config_dir(tmp_path, monkeypatch):
    """A fresh config/skins directory for one test."""
    monkeypatch.setenv("MINEPET_CONFIG_DIR", str(tmp_path))
    return tmp_path
