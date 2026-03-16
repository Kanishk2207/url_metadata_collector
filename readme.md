# URL Metadata Inventory Service

A production-grade async HTTP metadata collection service built with **FastAPI**, **MongoDB**, and **Docker Compose**. It fetches, stores, and serves headers, cookies, and page source for any given URL.

---

## Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Quick Start](#quick-start)
- [Configuration](#configuration)
- [API Reference](#api-reference)
- [Testing](#testing)
- [Design Decisions](#design-decisions)

---

## Features

- **POST endpoint** — immediately fetch and store metadata for a URL
- **GET endpoint** — retrieve cached metadata or trigger background collection (202 Accepted)
- **Background workers** — async task queue with `asyncio.create_task()`, deduplication, and graceful shutdown
- **URL normalization** — canonicalizes URLs so equivalent forms map to the same record
- **Resilient** — retry-on-startup for MongoDB, HTTP timeouts, per-worker error isolation
- **Swappable worker backend** — protocol-based design; drop in Celery without touching the service layer
- **Indexed MongoDB** — unique index on normalized URL, compound index on status + created_at
- **Structured logging** — class-based setup, JSON or human-readable output
- **Comprehensive tests** — 53 tests (unit + integration) using pytest-asyncio and mongomock-motor
- **Docker Compose** — single `docker-compose up` brings up API + MongoDB with health checks

---

## Architecture

```
                    ┌─────────────────────────────┐
                    │       Transport Layer        │
                    │  POST /api/v1/metadata       │
                    │  GET  /api/v1/metadata       │
                    │  GET  /health                │
                    └──────────┬──────────────────-┘
                               │
                    ┌──────────▼──────────────────-┐
                    │       Service Layer           │
                    │  MetadataService              │
                    │  ├── URLNormalizer            │
                    │  └── HttpFetcher (Protocol)   │
                    └──────────┬──────────────────-┘
                               │
              ┌────────────────┼────────────────┐
              │                │                │
   ┌──────────▼───────┐  ┌────▼─────┐  ┌───────▼──────┐
   │  Data Layer       │  │ Workers  │  │  Background  │
   │  MetadataRepo     │  │ Queue    │  │  Workers 1-N │
   │  (Protocol)       │  │(Protocol)│  │              │
   └──────────┬───────┘  └──────────┘  └──────────────┘
              │
     ┌────────▼────────┐
     │    MongoDB       │
     └─────────────────┘
```

**Key flow — GET with cache miss:**

1. Client sends `GET /api/v1/metadata?url=https://example.com`
2. Service normalizes the URL and queries MongoDB
3. Cache miss → enqueues the URL in the async task queue
4. Returns `202 Accepted` immediately (non-blocking)
5. A background worker picks up the URL, fetches metadata via `httpx`, and stores it
6. Subsequent GET requests return `200` with the full data

---

## Project Structure

```
url_metadata/
├── docker-compose.yml          # API + MongoDB orchestration
├── Dockerfile                  # Multi-stage, non-root user
├── requirements.txt            # Pinned dependencies
├── .env.example                # Template for environment variables
├── .env                        # Active environment config (gitignored)
├── pyproject.toml              # pytest / coverage config
├── README.md
├── app/
│   ├── main.py                 # App factory, lifespan, exception handlers
│   ├── config.py               # pydantic_settings (loads .env)
│   ├── dependencies.py         # FastAPI Depends() providers
│   ├── core/
│   │   ├── database.py         # Motor client with retry-on-startup
│   │   ├── logging.py          # Class-based LoggerSetup
│   │   └── exceptions.py       # Custom exception hierarchy
│   ├── models/
│   │   └── metadata.py         # Domain Pydantic models
│   ├── repositories/
│   │   └── metadata_repository.py  # MongoDB CRUD + indexing
│   ├── services/
│   │   ├── metadata_service.py # Business logic orchestration
│   │   ├── fetcher.py          # httpx wrapper (FetcherProtocol)
│   │   └── url_normalizer.py   # URL canonicalization
│   ├── workers/
│   │   ├── base.py             # TaskQueueProtocol (interface)
│   │   └── task_queue.py       # AsyncTaskQueue implementation
│   └── api/v1/
│       ├── router.py           # POST and GET endpoints
│       └── schemas.py          # Request/Response Pydantic models
└── tests/
    ├── conftest.py             # Shared fixtures
    ├── unit/                   # URL normalizer, service, fetcher, queue
    └── integration/            # Full API tests via ASGI transport
```

---

## Quick Start

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and [Docker Compose](https://docs.docker.com/compose/install/)

### Run the service

```bash
# Clone the repository
git clone <repo-url> && cd url_metadata

# Copy the environment template
cp .env.example .env

# Start everything
docker-compose up --build
```

The API is now available at **[http://localhost:8000](http://localhost:8000)**.

- **Swagger UI**: [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc**: [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **Health check**: [http://localhost:8000/health](http://localhost:8000/health)

### Stop the service

```bash
docker-compose down          # stop containers
docker-compose down -v       # stop + remove volumes
```

---

## Configuration

All settings are managed via environment variables loaded from `.env` by `pydantic_settings`. Override any value by setting the env var directly (e.g., in `docker-compose.yml`).


| Variable                     | Default                 | Description                                      |
| ---------------------------- | ----------------------- | ------------------------------------------------ |
| `APP_NAME`                   | URL Metadata Service    | Application name                                 |
| `DEBUG`                      | false                   | Enable debug mode                                |
| `LOG_LEVEL`                  | INFO                    | Logging level (DEBUG, INFO, WARNING, ERROR)      |
| `LOG_JSON`                   | false                   | JSON-formatted logs (recommended for production) |
| `MONGODB_URL`                | mongodb://mongodb:27017 | MongoDB connection string                        |
| `MONGODB_DB_NAME`            | url_metadata            | Database name                                    |
| `MONGODB_MAX_POOL_SIZE`      | 50                      | Max MongoDB connection pool size                 |
| `MONGODB_CONNECT_TIMEOUT_MS` | 5000                    | MongoDB connection timeout                       |
| `HTTP_TIMEOUT`               | 30.0                    | Timeout for outbound HTTP fetches (seconds)      |
| `HTTP_MAX_CONNECTIONS`       | 20                      | Max concurrent HTTP connections                  |
| `WORKER_COUNT`               | 4                       | Number of background worker coroutines           |
| `MAX_QUEUE_SIZE`             | 1000                    | Maximum pending items in the task queue          |


---

## API Reference

### POST /api/v1/metadata

Fetch and store metadata for a URL immediately.

**Request:**

```json
{
  "url": "https://example.com"
}
```

**Response (201 Created):**

```json
{
  "id": "a1b2c3d4...",
  "url": "https://example.com",
  "normalized_url": "https://example.com/",
  "status": "completed",
  "headers": { "content-type": "text/html", ... },
  "cookies": [{ "name": "session", "value": "abc", ... }],
  "page_source": "<html>...</html>",
  "status_code": 200,
  "content_type": "text/html",
  "created_at": "2026-03-16T12:00:00Z",
  "updated_at": "2026-03-16T12:00:00Z",
  "fetched_at": "2026-03-16T12:00:00Z"
}
```

### GET /api/v1/metadata?url=[https://example.com](https://example.com)

Retrieve stored metadata. Returns `202 Accepted` if not yet available.

**Response (200 OK):** Same schema as POST response.

**Response (202 Accepted):**

```json
{
  "message": "Request accepted. Metadata is being collected.",
  "url": "https://example.com",
  "normalized_url": "https://example.com/"
}
```

### GET /health

Returns service and database connectivity status.

```json
{
  "status": "healthy",
  "database": "connected"
}
```

---

## Testing

### Run tests locally

```bash
# Create virtual environment
python3 -m venv .venv && source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run the full test suite
pytest -v

# Run with coverage report
pytest --cov=app --cov-report=term-missing
```

### Test structure


| Directory            | What it tests                                                     | Mocking                                               |
| -------------------- | ----------------------------------------------------------------- | ----------------------------------------------------- |
| `tests/unit/`        | URL normalizer, metadata service, fetcher, task queue, repository | In-memory fakes, httpx MockTransport, mongomock-motor |
| `tests/integration/` | Full API endpoints, health check, background worker flow          | ASGI transport with mocked DB and fetcher             |


---

## Design Decisions

### SOLID Principles

- **Single Responsibility** — Each module owns one concern (fetching, storing, normalizing, queueing).
- **Open/Closed** — New fetcher or queue backends can be added without modifying existing code.
- **Liskov Substitution** — `typing.Protocol` defines interfaces (`FetcherProtocol`, `MetadataRepositoryProtocol`, `TaskQueueProtocol`); any conforming implementation is substitutable.
- **Interface Segregation** — Protocols are minimal; the repository doesn't know about HTTP, the fetcher doesn't know about the database.
- **Dependency Inversion** — `MetadataService` depends on protocols, not concrete classes. Wired via FastAPI's `Depends()`.

### URL Normalization

Ensures semantically equivalent URLs share a single database record:

- Lowercases scheme and hostname
- Removes default ports (80/443)
- Sorts query parameters
- Strips fragments and trailing slashes
- Decodes unnecessary percent-encoding

### MongoDB Indexing

- `id` (unique) — fast lookup by application ID
- `normalized_url` (unique) — primary query path, prevents duplicates
- `(status, created_at)` compound — efficient monitoring and potential batch reprocessing

