from fastapi import Request

from app.services.ports import CalendarPort


def get_calendar(request: Request) -> CalendarPort:
    return request.app.state.calendar
