from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app.core.config import settings
from app.infrastructure.clients.calendar import CalendarClient
from app.infrastructure.database import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        timeout = httpx.Timeout(
            settings.calendar_read_timeout, connect=settings.calendar_connect_timeout
        )
        async with httpx.AsyncClient(
            base_url=settings.calendar_base_url, timeout=timeout
        ) as client:
            calendar = CalendarClient(
                client=client,
                max_attempts=settings.calendar_max_attempts,
                retry_base_delay=settings.calendar_retry_base_delay,
                retry_jitter=settings.calendar_retry_jitter,
            )
            app.state.calendar = calendar
            try:
                yield
            finally:
                await calendar.cancel_pending_requests()
    finally:
        await engine.dispose()
