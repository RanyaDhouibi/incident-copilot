import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from copilot.api.security import require_admin, require_reader
from copilot.api.v1 import answer, feedback, health, incidents, search, usage
from copilot.core.config import get_settings
from copilot.core.logging import setup_logging
from copilot.db.session import dispose_engine
from copilot.providers.warmup import warm_up

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    setup_logging(settings.log_level)
    logger.info("Starting %s (env=%s)", settings.app_name, settings.environment)
    if settings.preload_models:
        warm_up()
    yield
    dispose_engine()
    logger.info("Shutdown complete")


def create_app() -> FastAPI:
    settings = get_settings()
    # The interactive documentation is for development: production does not publish it.
    show_docs = settings.environment != "prod"
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if show_docs else None,
        redoc_url="/redoc" if show_docs else None,
        openapi_url="/openapi.json" if show_docs else None,
    )
    reader = [Depends(require_reader)]
    # Only the health routes are public. Everything else needs a key.
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(search.router, prefix="/api/v1", dependencies=reader)
    app.include_router(answer.router, prefix="/api/v1", dependencies=reader)
    app.include_router(feedback.router, prefix="/api/v1", dependencies=reader)
    app.include_router(incidents.router, prefix="/api/v1", dependencies=reader)
    app.include_router(usage.router, prefix="/api/v1", dependencies=[Depends(require_admin)])
    return app
