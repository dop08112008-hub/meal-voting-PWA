from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Hôm Nay Ăn Gì API"
    api_v1_prefix: str = "/api/v1"

    household_id: str = "family_main"
    family_pin: str = "1234"
    app_secret_key: str = "dev-family-secret-key-change-in-prod"
    cron_secret: str = "dev-cron-secret-change-in-prod"

    database_url: str = "sqlite:///./cooking_dev.db"
    db_pool_size: int = 3
    db_max_overflow: int = 2
    db_pool_timeout: int = 15
    db_pool_recycle: int = 300

    redis_url: str = ""
    redis_stream_key: str = "events:mobile:raw"
    redis_socket_timeout: float = 2.0
    redis_max_connections: int = 4
    redis_retry_cooldown_sec: int = 30

    weather_city: str = "TP. Hồ Chí Minh"
    weather_lat: float = 10.8231
    weather_lon: float = 106.6297

    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:family@example.com"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
