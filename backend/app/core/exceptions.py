from typing import Any, Optional


class AppError(Exception):
    def __init__(
        self,
        message: str,
        code: str = "APP_ERROR",
        status_code: int = 400,
        details: Optional[Any] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Authentication required") -> None:
        super().__init__(message=message, code="UNAUTHORIZED", status_code=401)


class ForbiddenError(AppError):
    def __init__(self, message: str = "Access denied") -> None:
        super().__init__(message=message, code="FORBIDDEN", status_code=403)


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found") -> None:
        super().__init__(message=message, code="NOT_FOUND", status_code=404)


class ConflictError(AppError):
    def __init__(self, message: str = "Resource conflict") -> None:
        super().__init__(message=message, code="CONFLICT", status_code=409)


class RateLimitError(AppError):
    def __init__(self, message: str = "Too many requests. Please try again shortly.") -> None:
        super().__init__(message=message, code="RATE_LIMITED", status_code=429)


class ValidationAppError(AppError):
    def __init__(self, message: str, details: Optional[Any] = None) -> None:
        super().__init__(message=message, code="VALIDATION_ERROR", status_code=422, details=details)
