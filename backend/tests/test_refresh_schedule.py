"""Exercise the production lifespan loop without contacting the bank."""
import asyncio
import threading
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app, currency, lifespan


def test_rate_refresh_repeats_without_requests(monkeypatch):
    attempts = []
    repeated = threading.Event()

    def refresh(force):
        attempts.append(force)
        if len(attempts) == 2:
            repeated.set()

    monkeypatch.setattr(currency, "refresh", refresh)
    monkeypatch.setattr(currency, "refresh_seconds", 0.02)

    async def exercise():
        async with lifespan(app):
            assert await asyncio.to_thread(repeated.wait, 2)
        assert attempts[:2] == [True, True]
        assert not currency.scheduled

    asyncio.run(exercise())
