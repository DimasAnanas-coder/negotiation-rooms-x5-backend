import asyncio

import pytest


@pytest.fixture(autouse=True)
def isolate_booking_expiration(monkeypatch):
    async def wait_for_shutdown(calendar, interval_seconds):
        await asyncio.Event().wait()

    monkeypatch.setattr("app.lifespan.run_booking_expiration", wait_for_shutdown)
