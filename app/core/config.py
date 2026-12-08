from typing import Annotated, Literal

from pydantic import Field, SecretStr, StringConstraints
from pydantic_settings import BaseSettings, SettingsConfigDict


class _DotEnvSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )


class PostgresSettings(_DotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="POSTGRES_")

    user: Annotated[str, Field(min_length=1)]
    password: Annotated[SecretStr, Field(min_length=1)]
    db: Annotated[str, Field(min_length=1)]
    port: Annotated[int, Field(ge=1, le=65535)] = 55432

    def __init__(self) -> None:
        super().__init__()


class AuthSettings(_DotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="AUTH_")

    session_ttl_hours: Annotated[int, Field(ge=1)] = 24


class LoggingSettings(_DotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="LOG_")

    level: Literal[
        "TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"
    ] = "INFO"


CorsOrigin = Annotated[
    str,
    StringConstraints(
        pattern=r"^https?://(?:[a-zA-Z0-9.-]+|\[[a-fA-F0-9:]+\])(?::[0-9]+)?$",
    ),
]


class CorsSettings(_DotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="CORS_")

    allowed_origins: tuple[CorsOrigin, ...] = ()
