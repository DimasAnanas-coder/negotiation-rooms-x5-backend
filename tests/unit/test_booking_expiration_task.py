import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock, call

import pytest
from fastapi import FastAPI

from app.core.config import settings
from app.lifespan import lifespan
from app.services.ports import CalendarPort
from app.tasks.booking import run_booking_expiration

pytestmark = pytest.mark.asyncio


async def test_expiration_retries_after_error_with_fresh_session(monkeypatch, caplog):
    opened = []
    closed = []
    calendar = AsyncMock(spec=CalendarPort)

    @asynccontextmanager
    async def session_factory():
        session = object()
        opened.append(session)
        try:
            yield session
        finally:
            closed.append(session)

    first = Mock(cancel_expired_pending=AsyncMock(side_effect=RuntimeError("DB unavailable")))
    second = Mock(cancel_expired_pending=AsyncMock(return_value=2))
    unit_of_works = [object(), object()]
    unit_of_work_factory = Mock(side_effect=unit_of_works)
    service_factory = Mock(side_effect=[first, second])
    sleep = AsyncMock(side_effect=[None, asyncio.CancelledError()])
    monkeypatch.setattr("app.tasks.booking.session_factory", session_factory)
    monkeypatch.setattr("app.tasks.booking.SqlAlchemyUnitOfWork", unit_of_work_factory)
    monkeypatch.setattr("app.tasks.booking.BookingService", service_factory)
    monkeypatch.setattr("app.tasks.booking.asyncio", Mock(sleep=sleep))

    with caplog.at_level("INFO"), pytest.raises(asyncio.CancelledError):
        await run_booking_expiration(calendar, interval_seconds=10)

    assert len(opened) == 2
    assert opened[0] is not opened[1]
    assert closed == opened
    assert unit_of_work_factory.call_args_list == [call(session) for session in opened]
    assert service_factory.call_args_list == [
        call(unit_of_work, calendar) for unit_of_work in unit_of_works
    ]
    first.cancel_expired_pending.assert_awaited_once_with()
    second.cancel_expired_pending.assert_awaited_once_with()
    assert sleep.await_args_list == [call(10), call(10)]
    assert "Ошибка автоматической отмены просроченных броней" in caplog.text
    assert "Автоматически отменено броней: 2" in caplog.text


async def test_cancelling_expiration_closes_active_session(monkeypatch, caplog):
    started = asyncio.Event()
    closed = asyncio.Event()

    @asynccontextmanager
    async def session_factory():
        try:
            yield object()
        finally:
            closed.set()

    async def cancel_expired():
        started.set()
        await asyncio.Event().wait()

    service = Mock(cancel_expired_pending=cancel_expired)
    monkeypatch.setattr("app.tasks.booking.session_factory", session_factory)
    monkeypatch.setattr("app.tasks.booking.SqlAlchemyUnitOfWork", Mock())
    monkeypatch.setattr("app.tasks.booking.BookingService", Mock(return_value=service))
    task = asyncio.create_task(run_booking_expiration(AsyncMock(spec=CalendarPort), 10))
    try:
        await asyncio.wait_for(started.wait(), timeout=1)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert closed.is_set()
    assert "Ошибка автоматической отмены" not in caplog.text


async def test_lifespan_stops_expiration_before_disposing_engine(monkeypatch):
    started = asyncio.Event()
    stopped = asyncio.Event()
    application = FastAPI()

    async def expire(calendar, interval_seconds):
        assert calendar is application.state.calendar
        assert interval_seconds == settings.booking_expiration_check_interval
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    async def dispose():
        assert stopped.is_set()
        assert application.state.calendar.client.is_closed

    dispose_engine = AsyncMock(side_effect=dispose)
    monkeypatch.setattr("app.lifespan.run_booking_expiration", expire)
    monkeypatch.setattr("app.lifespan.engine", Mock(dispose=dispose_engine))

    async with lifespan(application):
        await asyncio.wait_for(started.wait(), timeout=1)
        assert not stopped.is_set()

    assert stopped.is_set()
    dispose_engine.assert_awaited_once_with()
