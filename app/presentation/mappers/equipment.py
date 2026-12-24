from app.presentation.schemas.equipment import EquipmentListResponse, EquipmentResponse
from app.presentation.schemas.pagination import Pagination
from app.services.models import Equipment, Page


def to_response(equipment: Equipment) -> EquipmentResponse:
    return EquipmentResponse(id=equipment.id, name=equipment.name)


def to_list_response(page: Page[Equipment]) -> EquipmentListResponse:
    return EquipmentListResponse(
        data=[to_response(equipment) for equipment in page.data],
        pagination=Pagination(
            total=page.total,
            limit=page.limit,
            offset=page.offset,
            has_more=page.has_more,
        ),
    )
