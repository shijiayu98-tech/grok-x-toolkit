from pathlib import Path
from typing import Annotated

from pydantic import Field, HttpUrl, SecretStr, StringConstraints, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", env_ignore_empty=True)

    xai_api_key: SecretStr
    xai_base_url: HttpUrl = HttpUrl("https://api.x.ai/v1")
    grok_model: NonEmptyText = "grok-4.7"
    target_topics: list[NonEmptyText] = Field(
        default_factory=lambda: ["Grok API", "Model Context Protocol"], min_length=1
    )
    lookback_days: int = Field(default=1, ge=1)
    interval_seconds: int = Field(default=3600, ge=1)
    max_concurrency: int = Field(default=3, ge=1)
    xai_timeout_seconds: int = Field(default=120, ge=1)
    notification_timeout_seconds: int = Field(default=15, ge=1)
    dedup_window_seconds: int = Field(default=21600, ge=0)
    delivery_state_path: Path = Path(".sentinel-state/deliveries.sqlite3")
    webhook_url: HttpUrl | None = None
    discord_webhook_url: HttpUrl | None = None
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: NonEmptyText | None = None

    @field_validator("xai_api_key")
    @classmethod
    def validate_key(cls, value: SecretStr) -> SecretStr:
        key = value.get_secret_value().strip()
        if not key:
            raise ValueError("密钥不能为空")
        return SecretStr(key)

    @field_validator("target_topics")
    @classmethod
    def unique_topics(cls, topics: list[str]) -> list[str]:
        return list(dict.fromkeys(topics))

    @field_validator("xai_base_url", "webhook_url", "discord_webhook_url")
    @classmethod
    def validate_url(cls, url: HttpUrl | None, info: ValidationInfo) -> HttpUrl | None:
        if url is not None and (url.username or url.password or url.fragment):
            raise ValueError("地址不能包含用户信息或片段")
        if url is not None and info.field_name == "xai_base_url" and url.query:
            raise ValueError("API 根地址不能包含查询参数")
        return url

    @model_validator(mode="after")
    def validate_telegram(self) -> "Settings":
        if bool(self.telegram_bot_token) != bool(self.telegram_chat_id):
            raise ValueError("Telegram 机器人令牌和聊天 ID 必须同时配置")
        return self
