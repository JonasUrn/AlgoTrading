import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from auth.router import router as auth_router
from infrastructure import mongo, scheduler
from infrastructure.config import get_settings
from strategies.router import router as strategies_router
from strategies.service import track_all

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    mongo.connect()
    await mongo.ensure_indexes()
    purged = await mongo.purge_before(settings.forward_test_start)
    logger.info(
        "purged %d signal(s) opened before forward_test_start=%s",
        purged,
        settings.forward_test_start.isoformat(),
    )
    scheduler.start(track_all)
    yield
    scheduler.shutdown()
    mongo.close()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Quant Strategy API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth_router)
    app.include_router(strategies_router)

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
