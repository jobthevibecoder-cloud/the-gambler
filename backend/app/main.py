# Main FastAPI application
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging
import sys

from app.config import get_settings
from app.api import fixtures, predictions, signals, health, ledger, model, replay, v2_analysis
from app.services.prediction import create_prediction_service
from app.models.registry import initialize_models
from app.providers.factory import close_providers


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    logger = logging.getLogger(__name__)
    logger.info(f"Starting Probabilitz API in {settings.app_env} mode")
    logger.info(f"Football data provider: {settings.football_data_provider}")
    logger.info(f"Odds provider: {settings.odds_provider}")
    
    # Initialize database
    from app.storage.database import init_db
    init_db()
    logger.info("Database initialized")
    
    # Initialize models
    initialize_models()
    logger.info("Models initialized")
    
    # Start prediction service (background task)
    # prediction_service = create_prediction_service()
    # asyncio.create_task(prediction_service.generate_predictions_for_live_fixtures())
    
    yield
    # Shutdown
    logger.info("Shutting down Probabilitz API")
    await close_providers()
    logger.info("Providers closed")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Probabilitz API",
        description="Live football probability and odds-intelligence platform",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.is_development else None,
        redoc_url="/redoc" if settings.is_development else None,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_url] if not settings.is_production else ["https://your-domain.com"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include routers
    app.include_router(health.router, prefix="/api/v1", tags=["health"])
    app.include_router(fixtures.router, prefix="/api/v1", tags=["fixtures"])
    app.include_router(predictions.router, prefix="/api/v1", tags=["predictions"])
    app.include_router(signals.router, prefix="/api/v1", tags=["signals"])
    app.include_router(ledger.router, prefix="/api/v1", tags=["ledger"])
    app.include_router(model.router, prefix="/api/v1", tags=["model"])
    app.include_router(replay.router, prefix="/api/v1", tags=["replay"])
    app.include_router(v2_analysis.router, prefix="/api/v2", tags=["V2 Analysis"])

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.is_development,
    )