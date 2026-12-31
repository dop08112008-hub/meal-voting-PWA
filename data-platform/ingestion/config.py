from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

DATA_PLATFORM_DIR = Path(__file__).resolve().parents[1]


class IngestionSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=DATA_PLATFORM_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    source_redis_url: str = "redis://localhost:6379/0"
    redis_stream_key: str = "events:mobile:raw"
    redis_consumer_group: str = "cg_redpanda_bridge"
    redis_consumer_name: str = "bridge-1"
    redis_socket_timeout: float = 5.0

    kafka_bootstrap_servers: str = "localhost:19092"
    kafka_events_topic: str = "mobile.touch.events"
    kafka_dlq_topic: str = "mobile.touch.dlq"
    kafka_consumer_group: str = "cg_bronze_writer"

    minio_endpoint: str = "http://localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin123"
    minio_bronze_bucket: str = "bronze"

    dwh_database_url: str = "postgresql+psycopg://dwh:dwh_dev_password@localhost:5433/cooking_dwh"

    weather_city: str = "TP. Hồ Chí Minh"
    weather_lat: float = 10.8231
    weather_lon: float = 106.6297


@lru_cache
def get_ingestion_settings() -> IngestionSettings:
    return IngestionSettings()
