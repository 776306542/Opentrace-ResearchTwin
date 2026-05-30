"""Health check endpoint."""

from fastapi import APIRouter

from app.config import settings
from app.schemas.capture import HealthResponse

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version="0.2.0",
        vault_path=str(settings.vault_path),
        llm_provider=settings.llm_provider,
        server_port_hint=settings.port,
    )
