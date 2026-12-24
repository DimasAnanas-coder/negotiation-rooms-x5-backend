from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from .pagination import Pagination


class CreateEquipmentRequest(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class AssignEquipmentRequest(BaseModel):
    equipment_id: int = Field(ge=1, le=2**63 - 1, json_schema_extra={"format": "int64"})


class EquipmentResponse(BaseModel):
    id: int = Field(json_schema_extra={"format": "int64"})
    name: str


class EquipmentListResponse(BaseModel):
    data: list[EquipmentResponse]
    pagination: Pagination
