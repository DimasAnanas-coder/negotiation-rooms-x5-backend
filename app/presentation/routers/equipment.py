from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status

from app.dependencies.auth import get_current_user
from app.dependencies.equipment import get_equipment_service
from app.presentation.mappers.equipment import to_list_response, to_response
from app.presentation.schemas.equipment import (
    AssignEquipmentRequest,
    CreateEquipmentRequest,
    EquipmentListResponse,
    EquipmentResponse,
)
from app.presentation.schemas.errors import ErrorResponse
from app.services.equipment import EquipmentService
from app.services.models import User

router = APIRouter(
    tags=["equipment"],
    dependencies=[Depends(get_current_user)],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)


@router.get(
    "/equipment",
    response_model=EquipmentListResponse,
    operation_id="listEquipment",
    summary="Список оборудования",
)
async def list_equipment(
    service: Annotated[EquipmentService, Depends(get_equipment_service)],
    limit: Annotated[
        int, Query(ge=1, json_schema_extra={"maximum": 100})
    ] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> EquipmentListResponse:
    return to_list_response(await service.list(limit=limit, offset=offset))


@router.post(
    "/equipment",
    response_model=EquipmentResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createEquipment",
    summary="Добавить оборудование в каталог",
    description="Доступно только пользователю с ролью admin.",
    responses={
        201: {
            "headers": {
                "Location": {
                    "description": "URL созданной записи оборудования",
                    "schema": {"type": "string", "format": "uri-reference"},
                }
            }
        },
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse, "description": "Название оборудования уже занято"},
    },
)
async def create_equipment(
    payload: CreateEquipmentRequest,
    request: Request,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[EquipmentService, Depends(get_equipment_service)],
) -> EquipmentResponse:
    equipment = await service.create(current_user, payload.name)
    response.headers["Location"] = str(request.url_for("get_equipment", equipment_id=equipment.id))
    return to_response(equipment)


@router.get(
    "/equipment/{equipment_id}",
    response_model=EquipmentResponse,
    operation_id="getEquipment",
    summary="Получить оборудование",
    responses={404: {"model": ErrorResponse}},
)
async def get_equipment(
    equipment_id: Annotated[int, Path(ge=1, le=2**63 - 1, json_schema_extra={"format": "int64"})],
    service: Annotated[EquipmentService, Depends(get_equipment_service)],
) -> EquipmentResponse:
    return to_response(await service.get_by_id(equipment_id))


@router.get(
    "/resources/{resource_id}/equipment",
    response_model=list[EquipmentResponse],
    operation_id="listResourceEquipment",
    summary="Список оборудования переговорной",
    responses={404: {"model": ErrorResponse}},
)
async def list_resource_equipment(
    resource_id: Annotated[int, Path(ge=1, le=2**63 - 1, json_schema_extra={"format": "int64"})],
    service: Annotated[EquipmentService, Depends(get_equipment_service)],
) -> list[EquipmentResponse]:
    equipment = await service.list_for_resource(resource_id)
    return [to_response(item) for item in equipment]


@router.post(
    "/resources/{resource_id}/equipment",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    operation_id="assignEquipment",
    summary="Привязать оборудование к переговорной",
    description="Доступно только пользователю с ролью admin.",
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse, "description": "Оборудование уже привязано"},
    },
)
async def assign_equipment(
    resource_id: Annotated[int, Path(ge=1, le=2**63 - 1, json_schema_extra={"format": "int64"})],
    payload: AssignEquipmentRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[EquipmentService, Depends(get_equipment_service)],
) -> Response:
    await service.assign(current_user, resource_id, payload.equipment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
