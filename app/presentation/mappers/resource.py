from app.presentation.schemas.pagination import Pagination
from app.presentation.schemas.resource import (
    CreateResourceRequest,
    ResourceListResponse,
    ResourceResponse,
)
from app.services.models import CreateResourceData, Resource, ResourcePage


def to_service(request: CreateResourceRequest) -> CreateResourceData:
    return CreateResourceData(
        name=request.name, capacity=request.capacity, is_active=request.is_active
    )


def to_response(resource: Resource) -> ResourceResponse:
    return ResourceResponse(
        id=resource.id,
        name=resource.name,
        capacity=resource.capacity,
        is_active=resource.is_active,
        created_at=resource.created_at,
    )


def to_list_response(page: ResourcePage) -> ResourceListResponse:
    return ResourceListResponse(
        data=[to_response(resource) for resource in page.data],
        pagination=Pagination(
            total=page.total,
            limit=page.limit,
            offset=page.offset,
            has_more=page.has_more,
        ),
    )
