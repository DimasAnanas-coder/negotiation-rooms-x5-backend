from pydantic import BaseModel, Field


class Pagination(BaseModel):
    total: int = Field(ge=0)
    limit: int
    offset: int
    has_more: bool
