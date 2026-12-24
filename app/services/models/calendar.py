from dataclasses import dataclass


@dataclass(frozen=True)
class CalendarDay:
    is_working_day: bool
    is_stale: bool = False
