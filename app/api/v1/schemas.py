"""Request / response Pydantic schemas for the v1 API."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, HttpUrl


class MetadataRequest(BaseModel):
    url: HttpUrl = Field(
        ...,
        description="The URL to fetch metadata for",
        examples=["https://example.com"],
    )


class CookieResponse(BaseModel):
    name: str
    value: str
    domain: str = ""
    path: str = ""
    expires: str | None = None
    secure: bool = False
    http_only: bool = False


class MetadataResponse(BaseModel):
    id: str
    url: str
    normalized_url: str
    status: str
    headers: dict[str, Any] = Field(default_factory=dict)
    cookies: list[CookieResponse] = Field(default_factory=list)
    page_source: str = ""
    status_code: int | None = None
    content_type: str | None = None
    error: str | None = None
    created_at: datetime
    updated_at: datetime
    fetched_at: datetime | None = None


class AcceptedResponse(BaseModel):
    message: str = "Request accepted. Metadata is being collected."
    url: str
    normalized_url: str


class ErrorResponse(BaseModel):
    detail: str


class HealthResponse(BaseModel):
    status: str
    database: str
