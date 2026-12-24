from app.infrastructure.models import Equipment as EquipmentORM
from app.services.models import Equipment


def to_service(model: EquipmentORM) -> Equipment:
    return Equipment(id=model.id, name=model.name)
