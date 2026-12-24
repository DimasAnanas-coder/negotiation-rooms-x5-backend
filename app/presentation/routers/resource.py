from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from pydantic import Field

from app.dependencies.auth import get_current_user
from app.dependencies.resource import get_resource_service
from app.presentation.mappers.resource import (
    to_availability_response,
    to_list_response,
    to_response,
    to_service,
)
from app.presentation.schemas.errors import ErrorResponse
from app.presentation.schemas.resource import (
    AvailabilityResponse,
    CreateResourceRequest,
    ResourceListResponse,
    ResourceResponse,
)
from app.services.models import User
from app.services.resource import ResourceService

router = APIRouter(
    prefix="/resources",
    tags=["resources"],
    dependencies=[Depends(get_current_user)],
)


@router.get(
    "",
    response_model=ResourceListResponse,
    operation_id="listResources",
    summary="Список переговорок",
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
async def list_resources(
    service: Annotated[ResourceService, Depends(get_resource_service)],
    limit: Annotated[
        int,
        Query(
            ge=1,
            description="Размер страницы. Значения больше 100 приводятся к максимуму.",
            json_schema_extra={"maximum": 100},
        ),
    ] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    is_active: Annotated[bool | None, Query()] = None,
    equipment_id: Annotated[
        Annotated[int, Field(ge=1, le=2**63 - 1, json_schema_extra={"format": "int64"})] | None,
        Query(
            description=(
                "Показывает переговорки, к которым привязано указанное оборудование. "
                "Для неизвестного ID возвращается пустая страница."
            ),
        ),
    ] = None,
) -> ResourceListResponse:
    page = await service.list(limit, offset, is_active, equipment_id=equipment_id)
    return to_list_response(page)


@router.get(
    "/{resource_id}",
    response_model=ResourceResponse,
    operation_id="getResource",
    summary="Получить переговорку",
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def get_resource(
    resource_id: Annotated[int, Path(ge=1, le=2**63 - 1)],
    service: Annotated[ResourceService, Depends(get_resource_service)],
) -> ResourceResponse:
    resource = await service.get_by_id(resource_id)
    return to_response(resource)


@router.get(
    "/{resource_id}/availability",
    response_model=AvailabilityResponse,
    operation_id="getResourceAvailability",
    summary="Свободные интервалы переговорки на дату",
    description="Возвращает интервалы, не занятые активными бронями, в пределах указанных суток.",
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def get_resource_availability(
    resource_id: Annotated[int, Path(ge=1, le=2**63 - 1)],
    day: Annotated[date, Query(alias="date")],
    service: Annotated[ResourceService, Depends(get_resource_service)],
) -> AvailabilityResponse:
    return to_availability_response(await service.get_availability(resource_id, day))


@router.post(
    "",
    response_model=ResourceResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createResource",
    summary="Создать переговорку",
    description="Доступно только пользователю с ролью admin.",
    responses={
        201: {
            "headers": {
                "Location": {
                    "description": "URL созданной переговорки",
                    "schema": {"type": "string", "format": "uri-reference"},
                }
            }
        },
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def create_resource(
    payload: CreateResourceRequest,
    request: Request,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ResourceService, Depends(get_resource_service)],
) -> ResourceResponse:
    resource = await service.create(current_user, to_service(payload))
    response.headers["Location"] = str(
        request.url_for("get_resource", resource_id=resource.id)
    )
    return to_response(resource)
