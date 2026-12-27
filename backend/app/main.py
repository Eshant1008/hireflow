import logging
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.database import init_db
from app.core.logging_config import configure_logging, request_id_ctx
from app.api.v1.router import api_v1_router
import app.models  # noqa: F401

configure_logging(settings.LOG_LEVEL)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.AUTO_CREATE_TABLES_ON_STARTUP:
        await init_db()
    logger.info(
        "HireFlow backend started (env=%s, auth_enabled=%s, storage=%s, model=%s)",
        settings.ENVIRONMENT,
        settings.AUTH_ENABLED,
        settings.STORAGE_BACKEND,
        settings.GEMINI_MODEL,
    )
    yield
    logger.info("HireFlow backend shutting down gracefully.")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.APP_VERSION,
    openapi_url=f"{settings.API_V1_STR}/openapi.json" if not settings.is_production else None,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    lifespan=lifespan,
)


@app.middleware("http")
async def request_correlation_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    token = request_id_ctx.set(req_id)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response
    finally:
        request_id_ctx.reset(token)


@app.exception_handler(Exception)
async def safe_unhandled_exception_handler(_request: Request, exc: Exception):
    logger.error("Unhandled server exception: %s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please check server logs with X-Request-ID."},
    )


if settings.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

app.include_router(api_v1_router, prefix=settings.API_V1_STR)


@app.get("/")
async def root():
    return {
        "message": "Welcome to HireFlow Backend API",
        "version": settings.APP_VERSION,
        "health": f"{settings.API_V1_STR}/health",
        "ready": f"{settings.API_V1_STR}/health/ready",
    }
