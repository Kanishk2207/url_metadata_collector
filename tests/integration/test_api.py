"""Integration tests exercising the full API through the ASGI transport."""

from __future__ import annotations

import asyncio

import httpx
import pytest


@pytest.mark.asyncio
class TestHealthEndpoint:
    async def test_health_returns_200(self, app_client: httpx.AsyncClient) -> None:
        resp = await app_client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] in ("healthy", "degraded")


@pytest.mark.asyncio
class TestPostMetadata:
    async def test_post_creates_metadata(self, app_client: httpx.AsyncClient) -> None:
        resp = await app_client.post(
            "/api/v1/metadata", json={"url": "https://example.com"}
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["normalized_url"] == "https://example.com/"
        assert data["status"] == "completed"
        assert data["page_source"] != ""
        assert "id" in data

    async def test_post_returns_headers_and_cookies(
        self, app_client: httpx.AsyncClient
    ) -> None:
        resp = await app_client.post(
            "/api/v1/metadata", json={"url": "https://example.com/page"}
        )
        assert resp.status_code == 201
        data = resp.json()
        assert "content-type" in data["headers"]
        assert len(data["cookies"]) >= 1
        assert data["cookies"][0]["name"] == "sid"

    async def test_post_idempotent_for_same_url(
        self, app_client: httpx.AsyncClient
    ) -> None:
        resp1 = await app_client.post(
            "/api/v1/metadata", json={"url": "https://example.com/idem"}
        )
        resp2 = await app_client.post(
            "/api/v1/metadata", json={"url": "https://example.com/idem"}
        )
        assert resp1.status_code == 201
        assert resp2.status_code == 201
        assert resp1.json()["id"] == resp2.json()["id"]

    async def test_post_invalid_url_returns_422(
        self, app_client: httpx.AsyncClient
    ) -> None:
        resp = await app_client.post("/api/v1/metadata", json={"url": "not-a-url"})
        assert resp.status_code == 422

    async def test_post_missing_body_returns_422(
        self, app_client: httpx.AsyncClient
    ) -> None:
        resp = await app_client.post("/api/v1/metadata", json={})
        assert resp.status_code == 422


@pytest.mark.asyncio
class TestGetMetadata:
    async def test_get_existing_returns_200(
        self, app_client: httpx.AsyncClient
    ) -> None:
        await app_client.post(
            "/api/v1/metadata", json={"url": "https://example.com/get-test"}
        )
        resp = await app_client.get(
            "/api/v1/metadata", params={"url": "https://example.com/get-test"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "completed"

    async def test_get_missing_returns_202(self, app_client: httpx.AsyncClient) -> None:
        resp = await app_client.get(
            "/api/v1/metadata",
            params={"url": "https://never-seen.com"},
        )
        assert resp.status_code == 202
        data = resp.json()
        assert "accepted" in data["message"].lower()

    async def test_get_after_background_fetch_returns_200(
        self, app_client: httpx.AsyncClient
    ) -> None:
        resp = await app_client.get(
            "/api/v1/metadata",
            params={"url": "https://bg-fetch-test.com"},
        )
        assert resp.status_code == 202

        # Give background worker time to process
        await asyncio.sleep(0.3)

        resp2 = await app_client.get(
            "/api/v1/metadata",
            params={"url": "https://bg-fetch-test.com"},
        )
        assert resp2.status_code == 200
        assert resp2.json()["status"] == "completed"

    async def test_get_invalid_url_returns_400(
        self, app_client: httpx.AsyncClient
    ) -> None:
        resp = await app_client.get(
            "/api/v1/metadata", params={"url": "ftp://bad-scheme.com"}
        )
        assert resp.status_code == 400

    async def test_get_normalises_equivalent_urls(
        self, app_client: httpx.AsyncClient
    ) -> None:
        await app_client.post(
            "/api/v1/metadata",
            json={"url": "https://example.com/norm-test?b=2&a=1"},
        )
        resp = await app_client.get(
            "/api/v1/metadata",
            params={"url": "HTTPS://Example.COM/norm-test?a=1&b=2"},
        )
        assert resp.status_code == 200
