import pytest

from app.core.exceptions import URLValidationError
from app.services.url_normalizer import normalize_url


class TestNormalizeURL:
    """Unit tests for URL normalization."""

    def test_basic_normalization(self) -> None:
        assert normalize_url("https://Example.COM/path") == "https://example.com/path"

    def test_removes_default_http_port(self) -> None:
        assert normalize_url("http://example.com:80/page") == "http://example.com/page"

    def test_removes_default_https_port(self) -> None:
        assert (
            normalize_url("https://example.com:443/page") == "https://example.com/page"
        )

    def test_keeps_non_default_port(self) -> None:
        assert (
            normalize_url("https://example.com:8080/page")
            == "https://example.com:8080/page"
        )

    def test_removes_fragment(self) -> None:
        assert (
            normalize_url("https://example.com/page#section")
            == "https://example.com/page"
        )

    def test_sorts_query_parameters(self) -> None:
        result = normalize_url("https://example.com/search?z=1&a=2&m=3")
        assert result == "https://example.com/search?a=2&m=3&z=1"

    def test_removes_trailing_slash(self) -> None:
        assert normalize_url("https://example.com/path/") == "https://example.com/path"

    def test_preserves_root_path(self) -> None:
        assert normalize_url("https://example.com/") == "https://example.com/"

    def test_lowercases_scheme_and_host(self) -> None:
        assert normalize_url("HTTP://WWW.EXAMPLE.COM/") == "http://www.example.com/"

    def test_decodes_unreserved_percent_encoding(self) -> None:
        result = normalize_url("https://example.com/%7Euser")
        assert result == "https://example.com/~user"

    def test_strips_whitespace(self) -> None:
        assert normalize_url("  https://example.com  ") == "https://example.com/"

    def test_empty_url_raises(self) -> None:
        with pytest.raises(URLValidationError, match="must not be empty"):
            normalize_url("")

    def test_whitespace_only_raises(self) -> None:
        with pytest.raises(URLValidationError, match="must not be empty"):
            normalize_url("   ")

    def test_unsupported_scheme_raises(self) -> None:
        with pytest.raises(URLValidationError, match="Unsupported URL scheme"):
            normalize_url("ftp://example.com/file")

    def test_missing_hostname_raises(self) -> None:
        with pytest.raises(URLValidationError):
            normalize_url("https://")

    def test_equivalent_urls_normalise_identically(self) -> None:
        urls = [
            "HTTPS://Example.COM:443/path?b=2&a=1#frag",
            "https://example.com/path?a=1&b=2",
            "https://example.com:443/path/?a=1&b=2#other",
        ]
        normalised = {normalize_url(u) for u in urls}
        assert len(normalised) == 1

    def test_keeps_blank_query_values(self) -> None:
        result = normalize_url("https://example.com/search?q=&lang=en")
        assert "q=" in result
        assert "lang=en" in result
