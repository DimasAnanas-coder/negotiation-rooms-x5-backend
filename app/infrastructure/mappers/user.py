from app.infrastructure.models import User as UserORM
from app.services.models import User


def to_service(model: UserORM) -> User:
    return User(
        id=model.id,
        username=model.username,
        password_hash=model.password_hash,
        role=model.role,
    )
