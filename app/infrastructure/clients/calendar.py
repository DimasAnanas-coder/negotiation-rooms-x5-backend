import asyncio
import random
from datetime import date

import httpx

from app.core.logger import logger
from app.services.models import CalendarDay


class CalendarClient:
    def __init__(
        self,
        client: httpx.AsyncClient,
        max_attempts: int,
        retry_base_delay: float,
        retry_jitter: float,
    ):
        self.client = client
        self.max_attempts = max_attempts
        self.retry_base_delay = retry_base_delay
        self.retry_jitter = retry_jitter
        self._cache: dict[date, CalendarDay] = {}
        self._in_flight: dict[date, asyncio.Task[CalendarDay]] = {}

    async def get_day(self, day: date) -> CalendarDay:
        if day in self._cache:
            return self._cache[day]

        task = self._in_flight.get(day)
        if task is None:
            task = asyncio.create_task(self._fetch_and_cache(day))
            self._in_flight[day] = task
        return await asyncio.shield(task)

    async def _fetch_and_cache(self, day: date) -> CalendarDay:
        try:
            result = await self._fetch_day(day)
            if not result.is_stale:
                self._cache[day] = result
            return result
        finally:
            self._in_flight.pop(day, None)

    async def cancel_pending_requests(self) -> None:
        tasks = tuple(self._in_flight.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._in_flight.clear()

    async def _fetch_day(self, day: date) -> CalendarDay:
        path = day.strftime("%Y%m%d")
        for attempt in range(self.max_attempts):
            try:
                response = await self.client.get(path)
            except (
                httpx.TimeoutException,
                httpx.NetworkError,
                httpx.RemoteProtocolError,
            ):
                pass
            except httpx.RequestError:
                break
            else:
                if response.status_code == 200:
                    value = response.text.strip()
                    if value == "0":
                        return CalendarDay(is_working_day=True)
                    if value == "1":
                        return CalendarDay(is_working_day=False)
                    break
                if not 500 <= response.status_code < 600:
                    break

            if attempt + 1 < self.max_attempts:
                delay = self.retry_base_delay * 2**attempt
                delay += random.uniform(0, self.retry_jitter)
                await asyncio.sleep(delay)

        logger.warning("Calendar unavailable for %s; using weekday fallback", day)
        return CalendarDay(is_working_day=day.weekday() < 5, is_stale=True)
