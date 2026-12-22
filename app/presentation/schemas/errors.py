from pydantic import BaseModel


class ErrorDetail(BaseModel):
    field: str
    issue: str
    message: str


class Error(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail]
    request_id: str


class ErrorResponse(BaseModel):
    error: Error
