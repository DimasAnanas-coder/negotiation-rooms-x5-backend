import asyncio

from sqlalchemy.dialects.postgresql import insert

from app.core.logger import configure_logging, logger
from app.core.security import hash_password
from app.infrastructure.database import engine, session_factory
from app.infrastructure.models import User
from app.services.models import UserRole

INITIAL_USERS = (
    ("alice", "alice-secret", UserRole.EMPLOYEE),
    ("bob", "bob-secret", UserRole.EMPLOYEE),
    ("admin", "admin-secret", UserRole.ADMIN),
)


async def seed_users() -> int:
    users = [
        {
            "username": username,
            "password_hash": await asyncio.to_thread(hash_password, password),
            "role": role,
        }
        for username, password, role in INITIAL_USERS
    ]

    statement = (
        insert(User)
        .values(users)
        .on_conflict_do_nothing(index_elements=[User.username])
        .returning(User.id)
    )

    async with session_factory.begin() as session:
        created_ids = await session.scalars(statement)
        return len(created_ids.all())


async def main() -> None:
    configure_logging()
    try:
        created_count = await seed_users()
        logger.info("Initial users created: %d", created_count)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
