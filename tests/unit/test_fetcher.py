import httpx
import pytest
import pytest_asyncio

from app.core.exceptions import URLFetchError
from app.services.fetcher import HttpFetcher


@pytest_asyncio.fixture
async def fetcher():
    f = HttpFetcher(timeout=5.0, max_connections=5)
    yield f
    await f.close()


@pytest.mark.asyncio
class TestHttpFetcher:
    async def test_fetch_returns_fetch_result(self, fetcher: HttpFetcher) -> None:
        transport = httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                text="<html>Hello</html>",
                headers={"Content-Type": "text/html"},
            )
        )
        fetcher._client = httpx.AsyncClient(transport=transport)

        result = await fetcher.fetch("https://example.com")
        assert result.status_code == 200
        assert result.page_source == "<html>Hello</html>"
        assert "content-type" in result.headers
        assert result.content_type == "text/html"

    async def test_fetch_captures_cookies(self, fetcher: HttpFetcher) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                text="ok",
                headers=[("set-cookie", "session=abc123; Path=/; Domain=example.com")],
            )

        fetcher._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        result = await fetcher.fetch("https://example.com")
        assert len(result.cookies) >= 1
        cookie = result.cookies[0]
        assert cookie["name"] == "session"
        assert cookie["value"] == "abc123"

    async def test_fetch_timeout_raises_url_fetch_error(
        self, fetcher: HttpFetcher
    ) -> None:
        async def timeout_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("read timed out")

        fetcher._client = httpx.AsyncClient(
            transport=httpx.MockTransport(timeout_handler)
        )

        with pytest.raises(URLFetchError, match="timed out"):
            await fetcher.fetch("https://slow-site.com")

    async def test_fetch_http_error_raises_url_fetch_error(
        self, fetcher: HttpFetcher
    ) -> None:
        async def error_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection refused")

        fetcher._client = httpx.AsyncClient(
            transport=httpx.MockTransport(error_handler)
        )

        with pytest.raises(URLFetchError):
            await fetcher.fetch("https://unreachable.com")

    async def test_close_does_not_raise(self, fetcher: HttpFetcher) -> None:
        await fetcher.close()
