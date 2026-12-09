from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, StringConstraints
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)


class _DotEnvSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )


class _FileOnlySettings(_DotEnvSettings):
    @classmethod
    def settings_customise_sources(
        cls,
        *args: object,
        **sources: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        del args
        return (sources["dotenv_settings"],)


class PostgresSettings(_DotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="POSTGRES_")

    user: Annotated[str, Field(min_length=1)]
    password: Annotated[SecretStr, Field(min_length=1)]
    db: Annotated[str, Field(min_length=1)]
    host: Annotated[str, Field(min_length=1)] = "127.0.0.1"
    port: Annotated[int, Field(ge=1, le=65535)] = 55432

    def __init__(self) -> None:
        super().__init__()


class AuthSettings(_FileOnlySettings):
    model_config = SettingsConfigDict(env_prefix="AUTH_")

    session_ttl_hours: Annotated[int, Field(ge=1)]

    def __init__(self) -> None:
        super().__init__()


class RedisSettings(_DotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="REDIS_")

    url: SecretStr | None = None
    login_max_failures: Annotated[int, Field(ge=1)] = 5
    login_window_seconds: Annotated[int, Field(ge=1)] = 300


class LoggingSettings(_FileOnlySettings):
    model_config = SettingsConfigDict(env_prefix="LOG_")

    level: Literal["TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL"]

    def __init__(self) -> None:
        super().__init__()


HttpOrigin = Annotated[
    str,
    StringConstraints(
        pattern=r"^https?://(?:[a-zA-Z0-9.-]+|\[[a-fA-F0-9:]+\])(?::[0-9]+)?$",
    ),
]


class CorsSettings(_DotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="CORS_")

    allowed_origins: tuple[HttpOrigin, ...] = ()


class InvitationSettings(_FileOnlySettings):
    model_config = SettingsConfigDict(env_prefix="INVITATION_")

    public_origin: HttpOrigin

    def __init__(self) -> None:
        super().__init__()


class MediaSettings(_DotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="MEDIA_")

    root: Path = Path("var/photos")
