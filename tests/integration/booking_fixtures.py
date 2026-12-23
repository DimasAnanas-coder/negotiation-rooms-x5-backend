from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest_asyncio
from sqlalchemy import delete

from app.infrastructure.database import engine, session_factory
from app.infrastructure.models import Booking, BookingIdempotency, Resource, User

START = datetime(2030, 1, 1, 10, tzinfo=timezone.utc)
END = START + timedelta(hours=1)


@pytest_asyncio.fixture
async def booking_factory():
    prefix = f"booking-check-{uuid4().hex}"

    try:
        async with session_factory.begin() as session:
            user = User(username=prefix, password_hash="unused")
            room = Resource(name=f"{prefix}-first", capacity=10)
            other_room = Resource(name=f"{prefix}-second", capacity=10)
            session.add_all([user, room, other_room])
            await session.flush()
            user_id = user.id
            resource_ids = [room.id, other_room.id]

        def make_booking(**overrides):
            fields = {
                "resource_id": resource_ids[0],
                "user_id": user_id,
                "starts_at": START,
                "ends_at": END,
            }
            fields.update(overrides)
            return Booking(**fields)

        try:
            yield make_booking, resource_ids
        finally:
            async with session_factory.begin() as session:
                await session.execute(
                    delete(BookingIdempotency).where(BookingIdempotency.user_id == user_id)
                )
                await session.execute(
                    delete(Booking).where(Booking.resource_id.in_(resource_ids))
                )
                await session.execute(
                    delete(Resource).where(Resource.id.in_(resource_ids))
                )
                await session.execute(delete(User).where(User.id == user_id))
    finally:
        await engine.dispose()
