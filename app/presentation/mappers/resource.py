from app.presentation.schemas.pagination import Pagination
from app.presentation.schemas.resource import (
    AvailabilityResponse,
    AvailabilitySlot,
    CreateResourceRequest,
    ResourceListResponse,
    ResourceResponse,
)
from app.services.models import CreateResourceData, Page, Resource, ResourceAvailability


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


def to_list_response(page: Page[Resource]) -> ResourceListResponse:
    return ResourceListResponse(
        data=[to_response(resource) for resource in page.data],
        pagination=Pagination(
            total=page.total,
            limit=page.limit,
            offset=page.offset,
            has_more=page.has_more,
        ),
    )


def to_availability_response(availability: ResourceAvailability) -> AvailabilityResponse:
    return AvailabilityResponse(
        resource_id=availability.resource_id,
        date=availability.day,
        slots=[
            AvailabilitySlot(starts_at=slot.starts_at, ends_at=slot.ends_at)
            for slot in availability.slots
        ],
    )
