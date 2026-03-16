import asyncio

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError

from app.config import Settings
from app.core.exceptions import DatabaseConnectionError
from app.core.logging import get_logger

logger = get_logger(__name__)

_client: AsyncIOMotorClient | None = None


async def connect_to_mongodb(
    settings: Settings,
    max_retries: int = 5,
    base_delay: float = 1.0,
) -> AsyncIOMotorClient:
    """Connect to MongoDB with exponential-backoff retry.

    Returns the Motor client once a successful ``ping`` is confirmed.
    Raises ``DatabaseConnectionError`` after exhausting retries.
    """
    global _client

    client = AsyncIOMotorClient(
        settings.mongodb_url,
        maxPoolSize=settings.mongodb_max_pool_size,
        serverSelectionTimeoutMS=settings.mongodb_connect_timeout_ms,
    )

    for attempt in range(1, max_retries + 1):
        try:
            await client.admin.command("ping")
            logger.info("Connected to MongoDB (attempt %d)", attempt)
            _client = client
            return client
        except (ConnectionFailure, ServerSelectionTimeoutError) as exc:
            if attempt == max_retries:
                logger.error(
                    "Failed to connect to MongoDB after %d attempts", max_retries
                )
                raise DatabaseConnectionError(
                    f"Could not connect after {max_retries} attempts"
                ) from exc
            delay = base_delay * (2 ** (attempt - 1))
            logger.warning(
                "MongoDB connection attempt %d failed, retrying in %.1fs…",
                attempt,
                delay,
            )
            await asyncio.sleep(delay)

    raise DatabaseConnectionError("Unreachable")


def get_database(settings: Settings) -> AsyncIOMotorDatabase:
    """Return the application database handle.

    Must be called after ``connect_to_mongodb``.
    """
    if _client is None:
        raise DatabaseConnectionError("MongoDB client is not initialised")
    return _client[settings.mongodb_db_name]


async def close_mongodb() -> None:
    global _client
    if _client is not None:
        _client.close()
        logger.info("MongoDB connection closed")
        _client = None
