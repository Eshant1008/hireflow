from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from app.core.config import settings
from app.core.database import check_db_ready
from app.schemas.health import HealthCheckResponse
from app.services.storage_service import get_storage_backend

router = APIRouter()


@router.get("/health", response_model=HealthCheckResponse, tags=["Health"])
async def get_health():
    """Liveness probe returning basic service metadata (no secrets)."""
    return HealthCheckResponse(
        status="ok",
        service=settings.PROJECT_NAME,
        environment=settings.ENVIRONMENT,
        version=settings.APP_VERSION,
    )


@router.get("/health/ready", tags=["Health"])
async def get_readiness():
    """Readiness probe checking database connectivity, storage writability, and AI config presence."""
    db_ok, db_status = await check_db_ready()
    storage_ok, storage_status = get_storage_backend().health_check()
    ai_configured = bool(settings.effective_gemini_api_key)

    ready = db_ok and storage_ok
    payload = {
        "status": "ready" if ready else "not_ready",
        "environment": settings.ENVIRONMENT,
        "version": settings.APP_VERSION,
        "checks": {
            "database": db_status,
            "storage": storage_status,
            "gemini_configured": ai_configured,
            "gemini_model": settings.GEMINI_MODEL,
            "auth_enabled": settings.AUTH_ENABLED,
        },
    }
    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload,
    )
