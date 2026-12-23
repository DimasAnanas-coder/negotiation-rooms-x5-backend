from app.core.exceptions import DataValidationError


class InvalidPaginationLimitError(DataValidationError):
    def __init__(self):
        super().__init__("Размер страницы должен быть не меньше 1")


class InvalidPaginationOffsetError(DataValidationError):
    def __init__(self):
        super().__init__("Смещение страницы не может быть отрицательным")
