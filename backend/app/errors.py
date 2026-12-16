from typing import Any


class AppError(Exception):
    """An expected failure. `code` is stable and the client turns it into a translated message."""

    def __init__(self, status: int, code: str, message: str, **details: Any) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details


def not_found(what: str = "item") -> AppError:
    return AppError(404, "not_found", f"That {what} does not exist, or you do not have access to it.")
