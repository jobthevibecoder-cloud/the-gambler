# Health check endpoints
from fastapi import APIRouter
from pydantic import BaseModel
from datetime import datetime
from app.config import get_settings


router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    timestamp: datetime
    version: str
    environment: str
    providers: dict


@router.get("/health", response_model=HealthResponse)
async def health_check():
    settings = get_settings()
    return HealthResponse(
        status="healthy",
        timestamp=datetime.utcnow(),
        version="0.1.0",
        environment=settings.app_env,
        providers={
            "football_data": settings.football_data_provider,
            "odds": settings.odds_provider,
        },
    )


@router.get("/health/ready")
async def readiness_check():
    # TODO: Check database connection, provider connectivity, etc.
    return {"ready": True}