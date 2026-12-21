class ApplicationError(Exception):
    pass


class TokenConfigurationError(ApplicationError):
    pass


class InvalidAccessTokenError(ApplicationError):
    pass
