import pytest
import pytest_asyncio
from mongomock_motor import AsyncMongoMockClient

from app.models.metadata import MetadataStatus, URLMetadata
from app.repositories.metadata_repository import MetadataRepository


@pytest_asyncio.fixture
async def repo():
    client = AsyncMongoMockClient()
    db = client["test_db"]
    repository = MetadataRepository(db)
    yield repository
    client.close()


def _make_metadata(**overrides) -> URLMetadata:
    defaults = {
        "url": "https://example.com",
        "normalized_url": "https://example.com/",
    }
    defaults.update(overrides)
    return URLMetadata(**defaults)


@pytest.mark.asyncio
class TestMetadataRepository:
    async def test_create_and_find_by_normalized_url(
        self, repo: MetadataRepository
    ) -> None:
        meta = _make_metadata()
        await repo.create(meta)

        found = await repo.find_by_normalized_url("https://example.com/")
        assert found is not None
        assert found.id == meta.id
        assert found.url == "https://example.com"

    async def test_find_by_normalized_url_returns_none_when_missing(
        self, repo: MetadataRepository
    ) -> None:
        result = await repo.find_by_normalized_url("https://nonexistent.com/")
        assert result is None

    async def test_find_by_id(self, repo: MetadataRepository) -> None:
        meta = _make_metadata()
        await repo.create(meta)

        found = await repo.find_by_id(meta.id)
        assert found is not None
        assert found.normalized_url == meta.normalized_url

    async def test_find_by_id_returns_none_when_missing(
        self, repo: MetadataRepository
    ) -> None:
        result = await repo.find_by_id("nonexistent-id")
        assert result is None

    async def test_upsert_creates_new_document(self, repo: MetadataRepository) -> None:
        meta = _make_metadata()
        await repo.upsert_by_normalized_url(meta)

        found = await repo.find_by_normalized_url(meta.normalized_url)
        assert found is not None
        assert found.id == meta.id

    async def test_upsert_updates_existing_document(
        self, repo: MetadataRepository
    ) -> None:
        meta = _make_metadata()
        await repo.create(meta)

        meta.status = MetadataStatus.COMPLETED
        meta.page_source = "<html>updated</html>"
        await repo.upsert_by_normalized_url(meta)

        found = await repo.find_by_normalized_url(meta.normalized_url)
        assert found is not None
        assert found.status == MetadataStatus.COMPLETED
        assert found.page_source == "<html>updated</html>"
