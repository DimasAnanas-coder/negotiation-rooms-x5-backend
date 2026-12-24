from app.core.exceptions import ApplicationError, ErrorType


class ServiceError(ApplicationError):
    pass


class ForbiddenError(ServiceError):
    def __init__(self, message: str):
        super().__init__(ErrorType.FORBIDDEN, "FORBIDDEN", message)
