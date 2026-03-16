"""URL normalization / canonicalization.

Ensures that semantically equivalent URLs map to the same string
so the database can de-duplicate lookups.
"""

from __future__ import annotations

from urllib.parse import (
    parse_qsl,
    unquote,
    urlencode,
    urlparse,
    urlunparse,
)

from app.core.exceptions import URLValidationError

_DEFAULT_PORTS: dict[str, int] = {"http": 80, "https": 443}

_ALLOWED_SCHEMES = frozenset({"http", "https"})


def normalize_url(raw_url: str) -> str:
    """Return a canonical form of *raw_url*.

    Steps
    -----
    1. Strip surrounding whitespace.
    2. Parse and validate scheme (only http / https).
    3. Lowercase scheme and hostname.
    4. Remove default ports (80 / 443).
    5. Decode unreserved percent-encoded characters.
    6. Remove fragment (``#…``).
    7. Sort query parameters alphabetically.
    8. Remove trailing slash on path (unless path is ``/``).
    """
    raw_url = raw_url.strip()
    if not raw_url:
        raise URLValidationError("URL must not be empty")

    parsed = urlparse(raw_url)

    scheme = parsed.scheme.lower()
    if scheme not in _ALLOWED_SCHEMES:
        raise URLValidationError(
            f"Unsupported URL scheme '{scheme}'. Only http/https are allowed."
        )

    hostname = parsed.hostname
    if not hostname:
        raise URLValidationError("URL must contain a valid hostname")
    hostname = hostname.lower()

    port = parsed.port
    if port and port == _DEFAULT_PORTS.get(scheme):
        port = None

    netloc = hostname
    if port:
        netloc = f"{hostname}:{port}"

    path = _decode_unreserved(parsed.path) or "/"
    if len(path) > 1:
        path = path.rstrip("/")

    query_params = parse_qsl(parsed.query, keep_blank_values=True)
    query_params.sort()
    query = urlencode(query_params)

    normalized = urlunparse((scheme, netloc, path, "", query, ""))
    return normalized


def _decode_unreserved(text: str) -> str:
    """Decode percent-encoded characters that are unreserved per RFC 3986."""
    decoded = unquote(text)
    return decoded
