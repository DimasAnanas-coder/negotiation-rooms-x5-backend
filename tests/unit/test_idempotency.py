from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.core.exceptions import DataValidationError
from app.services.exceptions import BookingTimezoneRequiredError
from app.services.idempotency import booking_request_hash
from app.services.models import CreateBookingData


@pytest.fixture
def data():
    starts_at = datetime(2030, 1, 1, 10, tzinfo=timezone.utc)
    return CreateBookingData(42, starts_at, starts_at + timedelta(hours=1))


def test_hash_is_stable_and_normalizes_timezones(data):
    moscow = timezone(timedelta(hours=3))
    equivalent = replace(
        data,
        starts_at=data.starts_at.astimezone(moscow),
        ends_at=data.ends_at.astimezone(moscow),
        comment=None,
    )

    fingerprint = booking_request_hash(data)

    assert len(fingerprint) == 64
    assert fingerprint == booking_request_hash(equivalent)
    assert fingerprint == booking_request_hash(data)


@pytest.mark.parametrize("field", ["resource_id", "starts_at", "ends_at", "comment"])
def test_hash_changes_if_request_data_changes(data, field):
    values = {
        "resource_id": 43,
        "starts_at": data.starts_at + timedelta(minutes=15),
        "ends_at": data.ends_at + timedelta(minutes=15),
        "comment": "New comment",
    }

    assert booking_request_hash(data) != booking_request_hash(
        replace(data, **{field: values[field]})
    )


@pytest.mark.parametrize("field", ["starts_at", "ends_at"])
def test_hash_rejects_naive_datetime(data, field):
    naive = getattr(data, field).replace(tzinfo=None)
    with pytest.raises(BookingTimezoneRequiredError) as error:
        booking_request_hash(replace(data, **{field: naive}))
    assert isinstance(error.value, DataValidationError)
    assert error.value.message == "Некорректные данные запроса"
    assert error.value.details[0].field == field
    assert error.value.details[0].issue == "format"
    assert error.value.details[0].message == f"Поле {field} должно содержать часовой пояс"
