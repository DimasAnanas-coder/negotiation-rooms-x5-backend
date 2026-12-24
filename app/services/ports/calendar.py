from datetime import date
from typing import Protocol

from app.services.models import CalendarDay


class CalendarPort(Protocol):
    async def get_day(self, day: date) -> CalendarDay:
        ...
