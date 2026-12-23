from app.core.exceptions import DataValidationError, ErrorDetailData


class InvalidPaginationLimitError(DataValidationError):
    def __init__(self):
        super().__init__(
            details=[
                ErrorDetailData("limit", "minimum", "Размер страницы должен быть не меньше 1")
            ]
        )


class InvalidPaginationOffsetError(DataValidationError):
    def __init__(self):
        super().__init__(
            details=[
                ErrorDetailData(
                    "offset", "minimum", "Смещение страницы не может быть отрицательным"
                )
            ]
        )
