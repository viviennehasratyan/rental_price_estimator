from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from scraper.config import Settings

RUN_TIME = datetime(2026, 12, 3, 10, 30, tzinfo=ZoneInfo("Asia/Yerevan"))


@pytest.fixture
def settings(tmp_path) -> Settings:
    """Default settings, but every file goes into a temporary folder."""
    return Settings(output_dir=tmp_path / "output", log_dir=tmp_path / "logs")


@pytest.fixture
def clock():
    """A frozen clock so file names and timestamps are predictable."""
    return lambda: RUN_TIME
