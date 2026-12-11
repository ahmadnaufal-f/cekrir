from functools import lru_cache
from pathlib import Path
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from cekrir.validation.devices import TuyaDeviceId


class CctvForwardTarget(BaseModel):
    location_id: UUID
    camera_id: UUID


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CEKRIR_",
        env_file=(
            Path(__file__).resolve().parents[4] / ".env",
            Path(__file__).resolve().parents[2] / ".env",
        ),
        extra="ignore",
        populate_by_name=True,
    )

    database_url: str = Field(
        default="postgresql://cekrir:cekrir@127.0.0.1:5432/cekrir",
        validation_alias="DATABASE_URL",
    )
    redis_url: str = "redis://127.0.0.1:6379/0"
    jwt_secret_key: SecretStr = Field(default_factory=lambda: SecretStr(token_urlsafe(48)))
    jwt_issuer: str = "cekrir-api"
    bootstrap_admin_email: str | None = None
    bootstrap_admin_full_name: str = Field(default="Administrator", min_length=1, max_length=200)
    bootstrap_admin_password: SecretStr | None = None
    email_provider: Literal["smtp", "resend"] = "smtp"
    resend_api_key: SecretStr | None = None
    resend_from: str | None = None
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "ssl", "plain"] = "starttls"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    verification_url: HttpUrl | None = None
    cors_origins: list[str] = [
        "https://cekrir.arkaes.dev",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "capacitor://localhost",
        "http://localhost",
        "https://localhost",
    ]
    tracking_provider: Literal["binderbyte", "demo", "http"] = "binderbyte"
    tracking_api_url: HttpUrl | None = None
    tracking_api_key: SecretStr | None = None
    ingest_api_key: SecretStr | None = None
    environment: Literal["production", "staging"] = "production"
    installation_price: int = Field(default=100000, gt=0, le=10000000)
    staging_allow_unauthenticated_esp: bool = False
    midtrans_server_key: SecretStr | None = None
    midtrans_environment: Literal["sandbox", "production"] = "sandbox"
    binderbyte_api_key: SecretStr | None = None
    # TODO: Configure the courier for automatic BinderByte detection lookups.
    binderbyte_detection_courier: str = ""
    openai_api_key: SecretStr | None = None
    screenshot_model: str = Field(default="gpt-6-luna", min_length=1)
    cctv_encryption_key: SecretStr | None = None
    firebase_credentials_file: str | None = None
    cctv_rtsp_url: str | None = None
    cctv_username: str | None = None
    cctv_password: SecretStr | None = None
    cctv_photo_dir: Path = Path(__file__).resolve().parents[4] / "data" / "cctv-photos"
    cctv_forward_base_url: HttpUrl | None = None
    cctv_forward_ingest_key: SecretStr | None = None
    cctv_forward_targets: dict[UUID, CctvForwardTarget] = Field(default_factory=dict)
    tuya_api_key: SecretStr | None = Field(default=None, validation_alias="TUYA_API_KEY")
    tuya_api_endpoint: HttpUrl | None = Field(default=None, validation_alias="TUYA_API_ENDPOINT")
    tuya_cctv_device_id: TuyaDeviceId | None = Field(
        default=None, validation_alias="TUYA_CCTV_DEVICE_ID"
    )
    tuya_location_devices: dict[UUID, set[TuyaDeviceId]] = Field(
        default_factory=dict, validation_alias="TUYA_LOCATION_DEVICES"
    )

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        if not value.startswith(("postgresql://", "postgres://", "postgresql+psycopg://")):
            raise ValueError("DATABASE_URL must be a PostgreSQL connection URL")
        return value

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("CEKRIR_JWT_SECRET_KEY must contain at least 32 characters")
        return value

    @field_validator("bootstrap_admin_full_name", mode="before")
    @classmethod
    def normalize_bootstrap_admin_full_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_provider(self) -> "Settings":
        if self.cctv_forward_targets and (
            not self.cctv_forward_base_url or not self.cctv_forward_ingest_key
            or not self.cctv_forward_ingest_key.get_secret_value()
        ):
            raise ValueError("CCTV forwarding requires a VM URL and ingestion key")
        if self.cctv_forward_base_url and (
            self.cctv_forward_base_url.scheme != "https"
            or self.cctv_forward_base_url.path not in (None, "/")
            or self.cctv_forward_base_url.query
            or self.cctv_forward_base_url.fragment
            or self.cctv_forward_base_url.username
            or self.cctv_forward_base_url.password
        ):
            raise ValueError(
                "CCTV forwarding requires an HTTPS VM origin without credentials or path"
            )
        if self.staging_allow_unauthenticated_esp and self.environment != "staging":
            raise ValueError("Unauthenticated ESP uploads are allowed only in staging")
        if self.tracking_provider == "http" and self.tracking_api_url is None:
            raise ValueError("CEKRIR_TRACKING_API_URL is required for the http provider")
        if bool(self.bootstrap_admin_email) != bool(self.bootstrap_admin_password):
            raise ValueError(
                "CEKRIR_BOOTSTRAP_ADMIN_EMAIL and CEKRIR_BOOTSTRAP_ADMIN_PASSWORD "
                "must be configured together"
            )
        if bool(self.smtp_username) != bool(self.smtp_password):
            raise ValueError("CEKRIR_SMTP_USERNAME and CEKRIR_SMTP_PASSWORD must be set together")
        if self.tuya_api_key:
            if not self.tuya_api_endpoint:
                raise ValueError("TUYA_API_ENDPOINT is required with TUYA_API_KEY")
            if self.tuya_api_endpoint.scheme != "https":
                raise ValueError("TUYA_API_ENDPOINT must use HTTPS")
        elif self.tuya_api_endpoint or self.tuya_cctv_device_id or self.tuya_location_devices:
            raise ValueError("TUYA_API_KEY is required for Tuya CCTV capture")
        device_ids = [
            device for devices in self.tuya_location_devices.values() for device in devices
        ]
        if len(device_ids) != len(set(device_ids)):
            raise ValueError("Each Tuya device ID must belong to only one location")
        return self

    @field_validator("bootstrap_admin_password")
    @classmethod
    def validate_bootstrap_admin_password(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None:
            password = value.get_secret_value()
            if len(password) < 12 or len(password.encode("utf-8")) > 72:
                raise ValueError("Bootstrap admin password must be 12 to 72 UTF-8 bytes")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
