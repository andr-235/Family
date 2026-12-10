from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, StringConstraints
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)


class _EnvAndDotEnvSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )


class _DotEnvOnlySettings(_EnvAndDotEnvSettings):
    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Keep the Pydantic hook signature, but do not consult any other source.
        return (dotenv_settings,)


class PostgresSettings(_EnvAndDotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="POSTGRES_")

    user: Annotated[str, Field(min_length=1)]
    password: Annotated[SecretStr, Field(min_length=1)]
    db: Annotated[str, Field(min_length=1)]
    host: Annotated[str, Field(min_length=1)] = "127.0.0.1"
    port: Annotated[int, Field(ge=1, le=65535)] = 55432

    def __init__(self) -> None:
        super().__init__()


class AuthSettings(_DotEnvOnlySettings):
    model_config = SettingsConfigDict(env_prefix="AUTH_")

    session_ttl_hours: Annotated[int, Field(ge=1)]

    def __init__(self) -> None:
        super().__init__()


class RedisSettings(_EnvAndDotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="REDIS_")

    url: SecretStr | None = None
    login_max_failures: Annotated[int, Field(ge=1)] = 5
    login_window_seconds: Annotated[int, Field(ge=1)] = 300
    timeout_seconds: Annotated[float, Field(gt=0, le=5)] = 0.25


class LoggingSettings(_DotEnvOnlySettings):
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


class CorsSettings(_EnvAndDotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="CORS_")

    allowed_origins: tuple[HttpOrigin, ...] = ()


class InvitationSettings(_DotEnvOnlySettings):
    model_config = SettingsConfigDict(env_prefix="INVITATION_")

    public_origin: HttpOrigin

    def __init__(self) -> None:
        super().__init__()


class PushSettings(_EnvAndDotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="PUSH_")

    public_key: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{87}$")] | None = None
    private_key: SecretStr | None = None
    subject: Annotated[str, Field(pattern=r"^mailto:[^\s@]+@[^\s@]+$")] | None = None


class MaintenanceSettings(_EnvAndDotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="MAINTENANCE_")

    cleanup_interval_seconds: Annotated[int, Field(ge=1)] = 3600


class MediaSettings(_EnvAndDotEnvSettings):
    model_config = SettingsConfigDict(env_prefix="MEDIA_")

    root: Path = Path("var/photos")
