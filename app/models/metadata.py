"""Domain models for URL metadata records."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class MetadataStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_id() -> str:
    return uuid.uuid4().hex


class CookieData(BaseModel):
    name: str
    value: str
    domain: str = ""
    path: str = ""
    expires: str | None = None
    secure: bool = False
    http_only: bool = False

    model_config = {"extra": "allow"}


class URLMetadata(BaseModel):
    """Core domain model persisted in MongoDB."""

    id: str = Field(default_factory=_new_id)
    url: str
    normalized_url: str
    status: MetadataStatus = MetadataStatus.PENDING
    headers: dict[str, Any] = Field(default_factory=dict)
    cookies: list[CookieData] = Field(default_factory=list)
    page_source: str = ""
    status_code: int | None = None
    content_type: str | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
    fetched_at: datetime | None = None

    def to_mongo_dict(self) -> dict[str, Any]:
        """Serialise for MongoDB insertion (excludes Mongo ``_id``)."""
        data = self.model_dump(mode="json")
        return data

    @classmethod
    def from_mongo_dict(cls, data: dict[str, Any]) -> URLMetadata:
        """Reconstruct from a MongoDB document."""
        data.pop("_id", None)
        return cls.model_validate(data)
