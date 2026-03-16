"""MongoDB data-access layer for URL metadata documents."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol

from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ASCENDING, IndexModel
from pymongo.errors import PyMongoError

from app.core.exceptions import DatabaseError
from app.core.logging import get_logger
from app.models.metadata import URLMetadata

logger = get_logger(__name__)

COLLECTION_NAME = "url_metadata"


class MetadataRepositoryProtocol(Protocol):
    """Interface that the service layer depends on."""

    async def find_by_normalized_url(
        self, normalized_url: str
    ) -> URLMetadata | None: ...
    async def find_by_id(self, record_id: str) -> URLMetadata | None: ...
    async def upsert_by_normalized_url(self, metadata: URLMetadata) -> URLMetadata: ...
    async def create(self, metadata: URLMetadata) -> URLMetadata: ...


class MetadataRepository:
    """Concrete MongoDB implementation of ``MetadataRepositoryProtocol``."""

    def __init__(self, db: AsyncIOMotorDatabase) -> None:
        self._collection = db[COLLECTION_NAME]

    async def ensure_indexes(self) -> None:
        indexes = [
            IndexModel([("id", ASCENDING)], unique=True),
            IndexModel([("normalized_url", ASCENDING)], unique=True),
            IndexModel([("status", ASCENDING), ("created_at", ASCENDING)]),
        ]
        try:
            await self._collection.create_indexes(indexes)
            logger.info("MongoDB indexes ensured on '%s'", COLLECTION_NAME)
        except PyMongoError as exc:
            logger.error("Failed to create indexes: %s", exc)
            raise DatabaseError(f"Index creation failed: {exc}") from exc

    async def find_by_normalized_url(self, normalized_url: str) -> URLMetadata | None:
        try:
            doc = await self._collection.find_one({"normalized_url": normalized_url})
            if doc is None:
                return None
            return URLMetadata.from_mongo_dict(doc)
        except PyMongoError as exc:
            raise DatabaseError(f"Lookup failed: {exc}") from exc

    async def find_by_id(self, record_id: str) -> URLMetadata | None:
        try:
            doc = await self._collection.find_one({"id": record_id})
            if doc is None:
                return None
            return URLMetadata.from_mongo_dict(doc)
        except PyMongoError as exc:
            raise DatabaseError(f"Lookup by id failed: {exc}") from exc

    async def create(self, metadata: URLMetadata) -> URLMetadata:
        try:
            await self._collection.insert_one(metadata.to_mongo_dict())
            logger.debug("Created metadata record id=%s", metadata.id)
            return metadata
        except PyMongoError as exc:
            raise DatabaseError(f"Insert failed: {exc}") from exc

    async def upsert_by_normalized_url(self, metadata: URLMetadata) -> URLMetadata:
        """Insert or fully replace the document matched by ``normalized_url``."""
        try:
            update_data = metadata.to_mongo_dict()
            update_data["updated_at"] = datetime.now(timezone.utc).isoformat()

            created_at_value = update_data.pop("created_at")

            await self._collection.update_one(
                {"normalized_url": metadata.normalized_url},
                {
                    "$set": update_data,
                    "$setOnInsert": {"created_at": created_at_value},
                },
                upsert=True,
            )
            logger.debug("Upserted metadata for url=%s", metadata.normalized_url)
            return metadata
        except PyMongoError as exc:
            raise DatabaseError(f"Upsert failed: {exc}") from exc
