from app.core.exceptions import ApplicationError


class ServiceError(ApplicationError):
    pass


class InvalidCredentialsError(ServiceError):
    pass


class AuthenticationRequiredError(ServiceError):
    pass
