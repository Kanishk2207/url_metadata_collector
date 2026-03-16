"""Business-logic orchestration for URL metadata operations.

Depends on repository and fetcher protocols — never on concrete
implementations — so it can be unit-tested in isolation.
"""

from __future__ import annotations

from datetime import datetime, timezone

from app.core.exceptions import URLFetchError
from app.core.logging import get_logger
from app.models.metadata import CookieData, MetadataStatus, URLMetadata
from app.repositories.metadata_repository import MetadataRepositoryProtocol
from app.services.fetcher import FetcherProtocol
from app.services.url_normalizer import normalize_url

logger = get_logger(__name__)


class MetadataService:
    """Coordinates fetching, normalising, and persisting URL metadata."""

    def __init__(
        self,
        repository: MetadataRepositoryProtocol,
        fetcher: FetcherProtocol,
    ) -> None:
        self._repo = repository
        self._fetcher = fetcher

    async def get_metadata(self, raw_url: str) -> URLMetadata | None:
        """Look up metadata by normalised URL.  Returns ``None`` on cache miss."""
        normalized = normalize_url(raw_url)
        return await self._repo.find_by_normalized_url(normalized)

    async def create_metadata(self, raw_url: str) -> URLMetadata:
        """Fetch metadata for *raw_url* synchronously and persist it.

        Used by the POST endpoint for immediate resolution.
        """
        normalized = normalize_url(raw_url)

        existing = await self._repo.find_by_normalized_url(normalized)
        if existing and existing.status == MetadataStatus.COMPLETED:
            return existing

        metadata = URLMetadata(url=raw_url, normalized_url=normalized)

        try:
            result = await self._fetcher.fetch(normalized)
            metadata.status = MetadataStatus.COMPLETED
            metadata.headers = result.headers
            metadata.cookies = [CookieData(**c) for c in result.cookies]
            metadata.page_source = result.page_source
            metadata.status_code = result.status_code
            metadata.content_type = result.content_type
            metadata.fetched_at = datetime.now(timezone.utc)
        except URLFetchError as exc:
            logger.warning("Fetch failed for %s: %s", normalized, exc.message)
            metadata.status = MetadataStatus.FAILED
            metadata.error = exc.message

        metadata.updated_at = datetime.now(timezone.utc)
        return await self._repo.upsert_by_normalized_url(metadata)

    async def fetch_and_store(self, normalized_url: str) -> None:
        """Background worker handler — fetch and persist metadata.

        Designed to be passed as the *handler* callback to ``TaskQueue.start``.
        """
        logger.info("Background fetch started for %s", normalized_url)
        metadata = await self._repo.find_by_normalized_url(normalized_url)

        if metadata is None:
            metadata = URLMetadata(url=normalized_url, normalized_url=normalized_url)

        try:
            result = await self._fetcher.fetch(normalized_url)
            metadata.status = MetadataStatus.COMPLETED
            metadata.headers = result.headers
            metadata.cookies = [CookieData(**c) for c in result.cookies]
            metadata.page_source = result.page_source
            metadata.status_code = result.status_code
            metadata.content_type = result.content_type
            metadata.fetched_at = datetime.now(timezone.utc)
            metadata.error = None
        except URLFetchError as exc:
            logger.warning(
                "Background fetch failed for %s: %s", normalized_url, exc.message
            )
            metadata.status = MetadataStatus.FAILED
            metadata.error = exc.message

        metadata.updated_at = datetime.now(timezone.utc)
        await self._repo.upsert_by_normalized_url(metadata)
        logger.info(
            "Background fetch completed for %s (status=%s)",
            normalized_url,
            metadata.status,
        )

    def normalize(self, raw_url: str) -> str:
        """Expose normalisation so the API layer can use it."""
        return normalize_url(raw_url)
