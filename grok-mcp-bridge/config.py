import os
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from dotenv import dotenv_values

DEFAULT_ENV_FILE = Path(__file__).with_name(".env")


@dataclass(frozen=True)
class Settings:
    api_key: str = field(repr=False)
    base_url: str
    model: str
    timeout_seconds: int

    @classmethod
    def load(cls, env_file: Path | None = None) -> "Settings":
        if env_file is not None and not env_file.is_file():
            raise ValueError("指定的配置文件不存在")
        values = dotenv_values(env_file or DEFAULT_ENV_FILE, encoding="utf-8")

        def get(key: str, default: str = "") -> str:
            return (os.environ.get(key, values.get(key)) or "").strip() or default

        try:
            url = httpx.URL(get("XAI_BASE_URL", "https://api.x.ai/v1"))
        except httpx.InvalidURL:
            raise ValueError("XAI_BASE_URL 格式无效") from None
        if url.scheme not in ("http", "https") or not url.host or url.userinfo or url.query or url.fragment:
            raise ValueError("XAI_BASE_URL 须为不含用户信息、查询参数和片段的 HTTP(S) 地址")
        try:
            timeout = int(get("XAI_TIMEOUT_SECONDS", "120"))
            if timeout < 1:
                raise ValueError
        except ValueError:
            raise ValueError("XAI_TIMEOUT_SECONDS 必须是正整数") from None
        return cls(get("XAI_API_KEY"), str(url).rstrip("/"), get("GROK_MODEL", "grok-4.7"), timeout)

    def require_key(self) -> None:
        if not self.api_key:
            raise ValueError("请在客户端环境或项目 .env 中配置 XAI_API_KEY")
