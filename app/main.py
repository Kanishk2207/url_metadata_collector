"""FastAPI application factory, lifespan management, and global error handling."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from app.api.v1.router import router as v1_router
from app.api.v1.schemas import HealthResponse
from app.config import get_settings
from app.core.database import close_mongodb, connect_to_mongodb
from app.core.exceptions import (
    AppError,
    DatabaseConnectionError,
    URLFetchError,
    URLValidationError,
)
from app.core.logging import LoggerSetup, get_logger
from app.repositories.metadata_repository import MetadataRepository
from app.services.fetcher import HttpFetcher
from app.services.metadata_service import MetadataService
from app.workers.task_queue import AsyncTaskQueue

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()

    LoggerSetup(level=settings.log_level, json_output=settings.log_json).configure()
    logger.info("Starting %s", settings.app_name)

    db_client = await connect_to_mongodb(settings)
    db = db_client[settings.mongodb_db_name]

    repo = MetadataRepository(db)
    await repo.ensure_indexes()

    fetcher = HttpFetcher(
        timeout=settings.http_timeout,
        max_connections=settings.http_max_connections,
    )

    # The task queue handler needs a service instance for background work.
    # This is the only place a service is built manually — request-path
    # services are composed automatically via the Depends() chain.
    worker_service = MetadataService(repository=repo, fetcher=fetcher)

    task_queue = AsyncTaskQueue(max_size=settings.max_queue_size)
    await task_queue.start(
        num_workers=settings.worker_count,
        handler=worker_service.fetch_and_store,
    )

    # Only true singletons on app.state — things with connection pools
    # or running background tasks.  Services are NOT stored here.
    app.state.db_client = db_client
    app.state.fetcher = fetcher
    app.state.task_queue = task_queue

    logger.info("%s is ready", settings.app_name)
    yield

    logger.info("Shutting down %s…", settings.app_name)
    await task_queue.shutdown()
    await fetcher.close()
    await close_mongodb()
    logger.info("Shutdown complete")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        description=(
            "Collects and serves HTTP metadata (headers, cookies, page source) "
            "for any given URL."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    _register_exception_handlers(app)
    app.include_router(v1_router)
    app.add_api_route("/health", _health_check, methods=["GET"], tags=["health"])

    return app


# ---- Exception handlers ----


def _register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(URLValidationError)
    async def url_validation_handler(
        _request: Request, exc: URLValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content={"detail": exc.message},
        )

    @app.exception_handler(URLFetchError)
    async def url_fetch_handler(_request: Request, exc: URLFetchError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={"detail": exc.message},
        )

    @app.exception_handler(DatabaseConnectionError)
    async def db_connection_handler(
        _request: Request, exc: DatabaseConnectionError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": exc.message},
        )

    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": exc.message},
        )

    @app.exception_handler(Exception)
    async def unhandled_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal error occurred"},
        )


# ---- Health check ----


async def _health_check(request: Request) -> HealthResponse:
    db_status = "unavailable"
    try:
        client = request.app.state.db_client
        await client.admin.command("ping")
        db_status = "connected"
    except (PyMongoError, AttributeError):
        pass

    status_text = "healthy" if db_status == "connected" else "degraded"
    return HealthResponse(status=status_text, database=db_status)


app = create_app()
