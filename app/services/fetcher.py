"""HTTP fetcher — retrieves headers, cookies, and page source for a URL."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import certifi
import httpx

from app.core.exceptions import URLFetchError
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass(frozen=True)
class FetchResult:
    """Immutable container for the data retrieved from a URL."""

    status_code: int
    headers: dict[str, Any]
    cookies: list[dict[str, Any]]
    page_source: str
    content_type: str | None = None


class FetcherProtocol(Protocol):
    """Interface for URL fetching — allows swapping implementations in tests."""

    async def fetch(self, url: str) -> FetchResult: ...
    async def close(self) -> None: ...


class HttpFetcher:
    """Production fetcher backed by ``httpx.AsyncClient``."""

    def __init__(
        self,
        timeout: float = 30.0,
        max_connections: int = 20,
    ) -> None:
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout, connect=10.0),
            limits=httpx.Limits(
                max_connections=max_connections,
                max_keepalive_connections=10,
            ),
            verify=certifi.where(),
            follow_redirects=True,
            headers={"User-Agent": "URLMetadataService/1.0"},
        )

    async def fetch(self, url: str) -> FetchResult:
        try:
            response = await self._client.get(url)
            cookies = [
                {
                    "name": cookie.name,
                    "value": cookie.value,
                    "domain": cookie.domain,
                    "path": cookie.path,
                }
                for cookie in response.cookies.jar
            ]
            content_type = response.headers.get("content-type")

            return FetchResult(
                status_code=response.status_code,
                headers=dict(response.headers),
                cookies=cookies,
                page_source=response.text,
                content_type=content_type,
            )
        except httpx.TimeoutException as exc:
            logger.warning("Timeout fetching %s: %s", url, exc)
            raise URLFetchError(url, "Request timed out") from exc
        except httpx.HTTPError as exc:
            logger.warning("HTTP error fetching %s: %s", url, exc)
            raise URLFetchError(url, str(exc)) from exc
        except Exception as exc:
            logger.error("Unexpected error fetching %s: %s", url, exc)
            raise URLFetchError(url, f"Unexpected error: {exc}") from exc

    async def close(self) -> None:
        await self._client.aclose()
        logger.debug("HttpFetcher client closed")
