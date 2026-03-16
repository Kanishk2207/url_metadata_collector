"""Shared test fixtures used across unit and integration tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest_asyncio
from fastapi import FastAPI
from mongomock_motor import AsyncMongoMockClient

from app.api.v1.router import router as v1_router
from app.config import Settings
from app.main import _health_check, _register_exception_handlers
from app.repositories.metadata_repository import MetadataRepository
from app.services.fetcher import FetchResult, HttpFetcher
from app.services.metadata_service import MetadataService
from app.workers.task_queue import AsyncTaskQueue


def _test_settings() -> Settings:
    return Settings(
        mongodb_url="mongodb://localhost:27017",
        mongodb_db_name="test_url_metadata",
        worker_count=2,
        max_queue_size=100,
        http_timeout=5.0,
        log_level="DEBUG",
    )


_MOCK_FETCH_RESULT = FetchResult(
    status_code=200,
    headers={"content-type": "text/html; charset=utf-8", "server": "TestServer"},
    cookies=[{"name": "sid", "value": "abc123", "domain": "example.com", "path": "/"}],
    page_source="<html><head><title>Test</title></head><body>Hello</body></html>",
    content_type="text/html; charset=utf-8",
)


@pytest_asyncio.fixture
async def mock_mongo_client():
    client = AsyncMongoMockClient()
    yield client
    client.close()


@pytest_asyncio.fixture
async def app_client(mock_mongo_client):
    """Full integration test client with mocked MongoDB and HTTP fetcher.

    Only true singletons are placed on app.state (db_client, fetcher,
    task_queue).  Services are composed per-request via the Depends() chain
    in dependencies.py — same as production.
    """
    settings = _test_settings()
    db = mock_mongo_client[settings.mongodb_db_name]

    fetcher = HttpFetcher(timeout=settings.http_timeout)

    with patch.object(
        fetcher, "fetch", new_callable=AsyncMock, return_value=_MOCK_FETCH_RESULT
    ):
        # Build a service instance for the background worker handler only
        repo = MetadataRepository(db)
        worker_service = MetadataService(repository=repo, fetcher=fetcher)

        task_queue = AsyncTaskQueue(max_size=settings.max_queue_size)
        await task_queue.start(
            num_workers=settings.worker_count,
            handler=worker_service.fetch_and_store,
        )

        app = FastAPI(title="Test URL Metadata Service")
        _register_exception_handlers(app)
        app.include_router(v1_router)
        app.add_api_route("/health", _health_check, methods=["GET"], tags=["health"])

        # Only singletons on state — matches production lifespan
        app.state.db_client = mock_mongo_client
        app.state.fetcher = fetcher
        app.state.task_queue = task_queue

        with patch("app.dependencies.get_settings", return_value=settings):
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://testserver"
            ) as client:
                yield client

        await task_queue.shutdown()
        await fetcher.close()
