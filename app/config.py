from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    app_name: str = "URL Metadata Service"
    debug: bool = False
    log_level: str = "INFO"
    log_json: bool = False

    mongodb_url: str = "mongodb://mongodb:27017"
    mongodb_db_name: str = "url_metadata"
    mongodb_max_pool_size: int = 50
    mongodb_connect_timeout_ms: int = 5000

    http_timeout: float = 30.0
    http_max_connections: int = 20

    worker_count: int = 4
    max_queue_size: int = 1000


@lru_cache
def get_settings() -> Settings:
    return Settings()
