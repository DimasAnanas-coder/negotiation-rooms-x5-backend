from app.infrastructure.models import Resource as ResourceORM
from app.services.models import Resource


def to_service(model: ResourceORM) -> Resource:
    return Resource(
        id=model.id,
        name=model.name,
        capacity=model.capacity,
        is_active=model.is_active,
        created_at=model.created_at,
    )
