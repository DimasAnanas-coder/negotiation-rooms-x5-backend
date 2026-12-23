import asyncio

from app.core.logger import configure_logging, logger
from app.core.security import hash_password
from app.infrastructure.database import engine, session_factory
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.services.models import CreateUserData, UserRole

INITIAL_USERS = (
    ("alice", "alice-secret", UserRole.EMPLOYEE),
    ("bob", "bob-secret", UserRole.EMPLOYEE),
    ("admin", "admin-secret", UserRole.ADMIN),
)


async def seed_users() -> int:
    users = [
        CreateUserData(
            username=username,
            password_hash=await asyncio.to_thread(hash_password, password),
            role=role,
        )
        for username, password, role in INITIAL_USERS
    ]

    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        async with unit_of_work.begin():
            created_users = await unit_of_work.users.create_many_if_absent(users)
            return len(created_users)


async def main() -> None:
    configure_logging()
    try:
        created_count = await seed_users()
        logger.info("Initial users created: %d", created_count)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
