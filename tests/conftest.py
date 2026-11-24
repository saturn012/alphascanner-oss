import pytest

from alphascanner import config
from alphascanner.db import connect


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.delenv("ALPHASCANNER_DB", raising=False)
    c = config.load()
    c["database"] = str(tmp_path / "t.db")
    return c


@pytest.fixture
def conn(cfg):
    return connect(cfg["database"])
