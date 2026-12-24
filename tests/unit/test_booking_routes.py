from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.dependencies.auth import get_current_user
from app.dependencies.booking import get_booking_service
from app.main import app
from app.services.booking import BookingService
from app.services.models import (
    Booking,
    BookingFilters,
    BookingSort,
    BookingStatus,
    Page,
    User,
    UserRole,
)

USER = User(42, "alice", "unused", UserRole.EMPLOYEE)


@pytest.fixture
def client(monkeypatch):
    service = AsyncMock(spec=BookingService)
    monkeypatch.setitem(app.dependency_overrides, get_current_user, lambda: USER)
    monkeypatch.setitem(app.dependency_overrides, get_booking_service, lambda: service)
    with TestClient(app) as client:
        yield client, service


def test_list_maps_query_aliases_and_sort(client):
    http, service = client
    service.list.return_value = Page([], total=0, limit=100, offset=3)

    response = http.get(
        "/api/v1/bookings",
        params={
            "from": "2030-01-01T10:00:00Z",
            "to": "2030-01-02T10:00:00Z",
            "resource_id": 7,
            "status": "confirmed",
            "sort": "-created_at",
            "limit": 999,
            "offset": 3,
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "data": [],
        "pagination": {"total": 0, "limit": 100, "offset": 3, "has_more": False},
    }
    service.list.assert_awaited_once_with(
        USER,
        limit=999,
        offset=3,
        filters=BookingFilters(
            resource_id=7,
            status=BookingStatus.CONFIRMED,
            starts_from=datetime(2030, 1, 1, 10, tzinfo=timezone.utc),
            starts_to=datetime(2030, 1, 2, 10, tzinfo=timezone.utc),
        ),
        sort=BookingSort.CREATED_AT_DESC,
    )


def test_invalid_idempotency_key_is_rejected(client):
    http, service = client
    response = http.post(
        "/api/v1/bookings",
        headers={"Idempotency-Key": "invalid"},
        json={
            "resource_id": 7,
            "starts_at": "2030-01-01T10:00:00Z",
            "ends_at": "2030-01-01T11:00:00Z",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "Idempotency-Key"
    service.create.assert_not_awaited()


def test_get_returns_booking_response(client):
    http, service = client
    starts_at = datetime(2030, 1, 1, 10, tzinfo=timezone.utc)
    ends_at = starts_at.replace(hour=11)
    service.get_by_id.return_value = Booking(
        id=11,
        resource_id=7,
        user_id=USER.id,
        starts_at=starts_at,
        ends_at=ends_at,
        status=BookingStatus.PENDING,
        comment=None,
        created_at=starts_at,
        calendar_data_stale=True,
    )

    response = http.get("/api/v1/bookings/11")

    assert response.status_code == 200
    assert response.json() == {
        "id": 11,
        "resource_id": 7,
        "user_id": USER.id,
        "starts_at": "2030-01-01T10:00:00Z",
        "ends_at": "2030-01-01T11:00:00Z",
        "status": "pending",
        "comment": None,
        "created_at": "2030-01-01T10:00:00Z",
        "calendar_data_stale": True,
    }
    service.get_by_id.assert_awaited_once_with(USER, 11)
