import asyncio
from datetime import date
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from app.core.config import settings
from app.dependencies.calendar import get_calendar
from app.infrastructure.clients.calendar import CalendarClient
from app.main import app
from app.services.models import CalendarDay

WORKDAY = date(2030, 1, 1)
WEEKEND = date(2030, 1, 5)


def make_client(handler):
    return httpx.AsyncClient(
        base_url="http://calendar.test", transport=httpx.MockTransport(handler)
    )


def make_calendar(client, max_attempts=3):
    return CalendarClient(client, max_attempts, retry_base_delay=0, retry_jitter=0)


@pytest.mark.asyncio
async def test_calendar_uses_upstream_and_caches_each_date():
    paths = []

    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(200, text="1" if request.url.path == "/20300101" else "0")

    async with make_client(handler) as client:
        calendar = make_calendar(client)
        assert await calendar.get_day(WORKDAY) == CalendarDay(False)
        assert await calendar.get_day(WEEKEND) == CalendarDay(True)
        assert await calendar.get_day(WORKDAY) == CalendarDay(False)
        assert await calendar.get_day(WEEKEND) == CalendarDay(True)

    assert paths == ["/20300101", "/20300105"]


@pytest.mark.asyncio
async def test_calendar_retries_5xx_with_exponential_delay_and_jitter(monkeypatch):
    statuses = iter([503, 502, 200])
    sleep = AsyncMock()
    monkeypatch.setattr("app.infrastructure.clients.calendar.asyncio.sleep", sleep)
    monkeypatch.setattr(
        "app.infrastructure.clients.calendar.random.uniform", lambda a, b: b
    )

    def handler(request):
        return httpx.Response(next(statuses), text="0")

    async with make_client(handler) as client:
        calendar = CalendarClient(client, 3, retry_base_delay=0.1, retry_jitter=0.05)
        assert await calendar.get_day(WORKDAY) == CalendarDay(True)

    assert sleep.await_count == 2
    assert [call.args[0] for call in sleep.await_args_list] == pytest.approx([0.15, 0.25])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error_type", [httpx.ReadTimeout, httpx.ConnectError, httpx.RemoteProtocolError]
)
async def test_calendar_retries_transient_network_errors(error_type):
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        if calls < 3:
            raise error_type("temporary failure", request=request)
        return httpx.Response(200, text="0")

    async with make_client(handler) as client:
        assert await make_calendar(client).get_day(WORKDAY) == CalendarDay(True)

    assert calls == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status_code,body",
    [(400, "bad request"), (404, "missing"), (200, "100"), (200, "invalid")],
)
async def test_calendar_does_not_retry_permanent_errors(status_code, body):
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(status_code, text=body)

    async with make_client(handler) as client:
        result = await make_calendar(client).get_day(WEEKEND)

    assert result == CalendarDay(False, is_stale=True)
    assert calls == 1


@pytest.mark.asyncio
async def test_fallback_is_stale_and_can_recover_on_next_request():
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        if calls <= 3:
            return httpx.Response(503)
        return httpx.Response(200, text="1")

    async with make_client(handler) as client:
        calendar = make_calendar(client)
        assert await calendar.get_day(WORKDAY) == CalendarDay(True, is_stale=True)
        assert calls == 3
        assert await calendar.get_day(WORKDAY) == CalendarDay(False)
        assert await calendar.get_day(WORKDAY) == CalendarDay(False)

    assert calls == 4


@pytest.mark.asyncio
@pytest.mark.parametrize("upstream_status", [200, 503])
async def test_concurrent_requests_for_same_day_share_one_fetch(upstream_status):
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def handler(request):
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return httpx.Response(upstream_status, text="0")

    async with make_client(handler) as client:
        calendar = make_calendar(client, max_attempts=1)
        first = asyncio.create_task(calendar.get_day(WORKDAY))
        await asyncio.wait_for(started.wait(), timeout=1)
        second = asyncio.create_task(calendar.get_day(WORKDAY))
        await asyncio.sleep(0)
        release.set()
        results = await asyncio.gather(first, second)

    assert results == [CalendarDay(True, is_stale=upstream_status == 503)] * 2
    assert calls == 1


@pytest.mark.asyncio
async def test_cancelling_one_caller_does_not_cancel_shared_fetch():
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def handler(request):
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return httpx.Response(200, text="0")

    async with make_client(handler) as client:
        calendar = make_calendar(client)
        first = asyncio.create_task(calendar.get_day(WORKDAY))
        await asyncio.wait_for(started.wait(), timeout=1)
        second = asyncio.create_task(calendar.get_day(WORKDAY))
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        release.set()
        assert await second == CalendarDay(True)

    assert calls == 1


@pytest.mark.asyncio
async def test_shutdown_cancels_pending_calendar_requests():
    started = asyncio.Event()

    async def handler(request):
        started.set()
        await asyncio.Event().wait()
        return httpx.Response(200, text="0")

    async with make_client(handler) as client:
        calendar = make_calendar(client)
        pending = asyncio.create_task(calendar.get_day(WORKDAY))
        await asyncio.wait_for(started.wait(), timeout=1)
        await calendar.cancel_pending_requests()
        with pytest.raises(asyncio.CancelledError):
            await pending


def test_app_lifespan_owns_calendar_http_client():
    with TestClient(app):
        first = get_calendar(Request({"type": "http", "app": app}))
        assert first is app.state.calendar
        assert not first.client.is_closed
        assert first.client.timeout.connect == settings.calendar_connect_timeout
        assert first.client.timeout.read == settings.calendar_read_timeout
    assert first.client.is_closed

    with TestClient(app):
        second = get_calendar(Request({"type": "http", "app": app}))
        assert second is not first
    assert second.client.is_closed
