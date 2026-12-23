from typing import Annotated

from fastapi import APIRouter, Depends

from app.dependencies.auth import get_auth_service
from app.presentation.schemas.auth import TokenRequest, TokenResponse
from app.presentation.schemas.errors import ErrorResponse
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/token",
    response_model=TokenResponse,
    operation_id="issueToken",
    summary="Получить токен доступа",
    responses={
        401: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def issue_token(
    request: TokenRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> TokenResponse:
    access_token = await auth_service.authenticate(
        request.username,
        request.password.get_secret_value(),
    )
    return TokenResponse(access_token=access_token, token_type="bearer")
