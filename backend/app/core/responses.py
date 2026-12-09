from contextvars import ContextVar
from typing import Any, Optional
from fastapi.responses import JSONResponse

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")


def api_success(
    data: Any = None,
    message: str = "Request successful",
    status_code: int = 200,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "success": True,
            "message": message,
            "data": data,
            "request_id": request_id_ctx.get(""),
        },
    )


def api_error(
    message: str,
    code: str = "ERROR",
    status_code: int = 400,
    details: Optional[Any] = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "message": message,
            "error": {
                "code": code,
                "details": details,
            },
            "request_id": request_id_ctx.get(""),
        },
    )
