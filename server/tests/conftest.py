from pathlib import Path

import pytest

from immich_multi_sync import config, immich
from immich_multi_sync.db import init_db

pytest_plugins = ["tests.api_helpers"]


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """An empty database in its own folder."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "SECRET_KEY", "test")
    engine = init_db()
    yield engine
    engine.dispose()


@pytest.fixture
def no_waiting(monkeypatch: pytest.MonkeyPatch):
    """Failed requests are repeated without a pause."""
    monkeypatch.setattr(immich, "RETRY_DELAYS", [0, 0])
