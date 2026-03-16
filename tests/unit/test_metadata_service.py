from __future__ import annotations

import pytest

from app.core.exceptions import URLFetchError
from app.models.metadata import MetadataStatus, URLMetadata
from app.services.fetcher import FetchResult
from app.services.metadata_service import MetadataService

# ---- Test doubles ----


class FakeRepository:
    """In-memory repository for unit testing."""

    def __init__(self) -> None:
        self._store: dict[str, URLMetadata] = {}

    async def find_by_normalized_url(self, normalized_url: str) -> URLMetadata | None:
        return self._store.get(normalized_url)

    async def find_by_id(self, record_id: str) -> URLMetadata | None:
        for m in self._store.values():
            if m.id == record_id:
                return m
        return None

    async def upsert_by_normalized_url(self, metadata: URLMetadata) -> URLMetadata:
        self._store[metadata.normalized_url] = metadata
        return metadata

    async def create(self, metadata: URLMetadata) -> URLMetadata:
        self._store[metadata.normalized_url] = metadata
        return metadata


class FakeFetcher:
    """Returns canned responses or raises on demand."""

    def __init__(
        self,
        result: FetchResult | None = None,
        error: URLFetchError | None = None,
    ) -> None:
        self._result = result
        self._error = error
        self.fetch_calls: list[str] = []

    async def fetch(self, url: str) -> FetchResult:
        self.fetch_calls.append(url)
        if self._error:
            raise self._error
        if self._result:
            return self._result
        return FetchResult(
            status_code=200,
            headers={"content-type": "text/html"},
            cookies=[],
            page_source="<html></html>",
            content_type="text/html",
        )

    async def close(self) -> None:
        pass


# ---- Fixtures ----


@pytest.fixture
def repo() -> FakeRepository:
    return FakeRepository()


@pytest.fixture
def fetcher() -> FakeFetcher:
    return FakeFetcher()


@pytest.fixture
def service(repo: FakeRepository, fetcher: FakeFetcher) -> MetadataService:
    return MetadataService(repository=repo, fetcher=fetcher)


# ---- Tests ----


@pytest.mark.asyncio
class TestMetadataService:
    async def test_get_metadata_returns_none_on_miss(
        self, service: MetadataService
    ) -> None:
        result = await service.get_metadata("https://example.com")
        assert result is None

    async def test_create_metadata_stores_and_returns(
        self, service: MetadataService, repo: FakeRepository
    ) -> None:
        result = await service.create_metadata("https://example.com")
        assert result.status == MetadataStatus.COMPLETED
        assert result.page_source == "<html></html>"

        stored = await repo.find_by_normalized_url(result.normalized_url)
        assert stored is not None

    async def test_create_metadata_returns_existing_completed(
        self,
        service: MetadataService,
        repo: FakeRepository,
        fetcher: FakeFetcher,
    ) -> None:
        existing = URLMetadata(
            url="https://example.com",
            normalized_url="https://example.com/",
            status=MetadataStatus.COMPLETED,
            page_source="cached",
        )
        await repo.create(existing)

        result = await service.create_metadata("https://example.com")
        assert result.page_source == "cached"
        assert len(fetcher.fetch_calls) == 0

    async def test_create_metadata_handles_fetch_failure(
        self,
        repo: FakeRepository,
    ) -> None:
        error_fetcher = FakeFetcher(
            error=URLFetchError("https://example.com/", "timeout")
        )
        svc = MetadataService(repository=repo, fetcher=error_fetcher)

        result = await svc.create_metadata("https://example.com")
        assert result.status == MetadataStatus.FAILED
        assert result.error is not None

    async def test_fetch_and_store_persists_result(
        self, service: MetadataService, repo: FakeRepository
    ) -> None:
        await service.fetch_and_store("https://example.com/")
        stored = await repo.find_by_normalized_url("https://example.com/")
        assert stored is not None
        assert stored.status == MetadataStatus.COMPLETED

    async def test_fetch_and_store_handles_failure(self, repo: FakeRepository) -> None:
        error_fetcher = FakeFetcher(
            error=URLFetchError("https://fail.com/", "connection refused")
        )
        svc = MetadataService(repository=repo, fetcher=error_fetcher)

        await svc.fetch_and_store("https://fail.com/")
        stored = await repo.find_by_normalized_url("https://fail.com/")
        assert stored is not None
        assert stored.status == MetadataStatus.FAILED

    async def test_normalize_delegates_correctly(
        self, service: MetadataService
    ) -> None:
        result = service.normalize("HTTPS://Example.COM:443/path#frag")
        assert result == "https://example.com/path"

    async def test_get_metadata_after_create(self, service: MetadataService) -> None:
        await service.create_metadata("https://example.com/page")
        result = await service.get_metadata("https://example.com/page")
        assert result is not None
        assert result.status == MetadataStatus.COMPLETED
