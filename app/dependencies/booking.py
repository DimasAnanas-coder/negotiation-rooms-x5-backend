from typing import Annotated

from fastapi import Depends

from app.services.booking import BookingService
from app.services.ports import CalendarPort, UnitOfWorkPort

from .calendar import get_calendar
from .unit_of_work import get_unit_of_work


def get_booking_service(
    unit_of_work: Annotated[UnitOfWorkPort, Depends(get_unit_of_work)],
    calendar: Annotated[CalendarPort, Depends(get_calendar)],
) -> BookingService:
    return BookingService(unit_of_work, calendar)
