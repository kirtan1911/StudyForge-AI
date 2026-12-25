import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.core.config import get_settings
from app.core.database import Base, engine
from app.core.exceptions import AppError
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.responses import api_error, api_success
import app.models  # noqa: F401
from app.modules.analytics.router import router as analytics_router
from app.modules.auth.router import router as auth_router
from app.modules.clips.router import router as clips_router
from app.modules.community.router import router as community_router
from app.modules.courses.router import router as courses_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.lessons.router import router as lessons_router
from app.modules.notes.router import router as notes_router
from app.modules.placement.router import router as placement_router
from app.modules.planner.router import router as planner_router
from app.modules.quizzes.router import router as quizzes_router
from app.modules.reviews.router import router as reviews_router
from app.modules.roadmaps.router import router as roadmaps_router
from app.modules.tutor.router import router as tutor_router
from app.modules.users.router import router as users_router

settings = get_settings()
configure_logging(debug=settings.DEBUG)
logger = logging.getLogger("studyforge.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=f"{settings.APP_NAME} API",
        version="1.0.0",
        description="Versioned REST API for STUDYFORGE AI personalized learning platform.",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key", "X-Request-ID"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError):
        return api_error(
            message=exc.message,
            code=exc.code,
            status_code=exc.status_code,
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_request: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(p) for p in err["loc"]), "message": err["msg"]}
            for err in exc.errors()
        ]
        return api_error(
            message="Invalid request payload.",
            code="VALIDATION_ERROR",
            status_code=422,
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_request: Request, exc: StarletteHTTPException):
        return api_error(
            message=str(exc.detail),
            code=f"HTTP_{exc.status_code}",
            status_code=exc.status_code,
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled server exception: %s", exc)
        return api_error(
            message="An unexpected internal error occurred. Please try again.",
            code="INTERNAL_SERVER_ERROR",
            status_code=500,
        )

    @app.get("/health")
    @app.get("/api/v1/health")
    def health():
        return api_success(
            data={"status": "healthy", "env": settings.APP_ENV},
            message="STUDYFORGE AI API is healthy",
        )

    api_prefix = "/api/v1"
    for r in [
        auth_router,
        users_router,
        dashboard_router,
        courses_router,
        lessons_router,
        placement_router,
        notes_router,
        quizzes_router,
        reviews_router,
        planner_router,
        roadmaps_router,
        tutor_router,
        community_router,
        analytics_router,
        clips_router,
    ]:
        app.include_router(r, prefix=api_prefix)

    return app


app = create_app()
