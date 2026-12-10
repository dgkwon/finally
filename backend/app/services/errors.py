"""The one error type the services raise; routers turn it into an HTTP error."""


class ServiceError(Exception):
    """A business-rule failure. `detail` is the exact PLAN.md message."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)
