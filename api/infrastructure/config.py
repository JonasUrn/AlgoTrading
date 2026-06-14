from datetime import datetime, timezone
from functools import lru_cache
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "quant"

    jwt_secret: str = "change-me-in-prod"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    invite_codes: Annotated[list[str], NoDecode] = []
    frontend_origin: str = "http://localhost:3000"

    cookie_name: str = "session"
    cookie_secure: bool = True
    cookie_samesite: str = "none"

    password_min_length: int = 8
    track_interval_hours: int = 4

    # Forward-test cutoff: signals opened before this are purged on startup and never
    # shown. Defaults to June 13, 2026 so the pre-deploy signals are cleared automatically
    # without any manual DB/Render setup. Override via FORWARD_TEST_START (ISO timestamp).
    forward_test_start: datetime = datetime(2026, 6, 13, tzinfo=timezone.utc)

    @field_validator("invite_codes", mode="before")
    @classmethod
    def split_codes(cls, v):
        if isinstance(v, str):
            return [c.strip() for c in v.split(",") if c.strip()]
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
