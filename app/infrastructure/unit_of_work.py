from sqlalchemy.ext.asyncio import AsyncSession, AsyncSessionTransaction

from app.infrastructure.repositories.booking import BookingRepository
from app.infrastructure.repositories.equipment import EquipmentRepository
from app.infrastructure.repositories.idempotency import BookingIdempotencyRepository
from app.infrastructure.repositories.resource import ResourceRepository
from app.infrastructure.repositories.user import UserRepository


class SqlAlchemyUnitOfWork:
    def __init__(self, session: AsyncSession):
        self.session = session
        self._users = UserRepository(session)
        self._resources = ResourceRepository(session)
        self._bookings = BookingRepository(session)
        self._idempotency = BookingIdempotencyRepository(session)
        self._equipment = EquipmentRepository(session)

    @property
    def users(self) -> UserRepository:
        return self._users

    @property
    def resources(self) -> ResourceRepository:
        return self._resources

    @property
    def bookings(self) -> BookingRepository:
        return self._bookings

    @property
    def idempotency(self) -> BookingIdempotencyRepository:
        return self._idempotency

    @property
    def equipment(self) -> EquipmentRepository:
        return self._equipment

    def begin(self) -> AsyncSessionTransaction:
        return self.session.begin()
