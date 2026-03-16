"""FastAPI dependency tree.

Singletons (db, fetcher, task_queue) live on ``app.state`` — they hold
connection pools or running tasks and must be created once.

Everything else (repositories, services) is composed per-request via
``Depends()`` chaining.  Adding a new service = adding one function here.
No registry, no dict, no manual wiring.
"""

from __future__ import annotations

from fastapi import Depends, Request
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.config import get_settings
from app.repositories.metadata_repository import (
    MetadataRepository,
    MetadataRepositoryProtocol,
)
from app.services.fetcher import FetcherProtocol
from app.services.metadata_service import MetadataService
from app.workers.base import TaskQueueProtocol

# ---- Singleton leaves (from app.state) ----


def get_db(request: Request) -> AsyncIOMotorDatabase:
    settings = get_settings()
    return request.app.state.db_client[settings.mongodb_db_name]


def get_fetcher(request: Request) -> FetcherProtocol:
    return request.app.state.fetcher


def get_task_queue(request: Request) -> TaskQueueProtocol:
    return request.app.state.task_queue


# ---- Composed per-request (stateless) ----


def get_metadata_repository(
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> MetadataRepositoryProtocol:
    return MetadataRepository(db)


def get_metadata_service(
    repo: MetadataRepositoryProtocol = Depends(get_metadata_repository),
    fetcher: FetcherProtocol = Depends(get_fetcher),
) -> MetadataService:
    return MetadataService(repository=repo, fetcher=fetcher)
