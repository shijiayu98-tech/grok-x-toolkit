import argparse
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from mcp.server.fastmcp import Context, FastMCP

from config import Settings
from grok_engine import GrokEngine


def create_server(settings: Settings | None = None) -> FastMCP:
    @asynccontextmanager
    async def lifespan(_server: FastMCP):
        configuration = settings or Settings.load()
        seconds = configuration.timeout_seconds
        async with httpx.AsyncClient(timeout=httpx.Timeout(seconds, connect=min(10, seconds))) as client:
            yield GrokEngine(configuration, client)

    server = FastMCP("Grok MCP Bridge", lifespan=lifespan)

    @server.tool()
    async def ask_grok_analyst(
        query: str, ctx: Context, reference_data: str = "", search_x: bool = False
    ) -> str:
        """分析问题与参考资料。启用 search_x 可查阅 X 的公开讨论。"""
        engine = ctx.request_context.lifespan_context
        return await engine.deep_reason(query, reference_data, search_x)

    @server.tool()
    async def grok_structured_extractor(raw_text: str, schema_description: str, ctx: Context) -> dict[str, Any]:
        """按 JSON Schema 提取字段。schema_description 接收 JSON Schema 字符串。"""
        engine = ctx.request_context.lifespan_context
        return await engine.extract(raw_text, schema_description)

    return server


mcp = create_server()


def main() -> int:
    parser = argparse.ArgumentParser(description="通过 stdio 启动 Grok MCP 服务")
    parser.add_argument("--env-file", type=Path, help="配置文件路径")
    parser.add_argument("--check-config", action="store_true", help="检查本地配置，跳过网络请求")
    arguments = parser.parse_args()
    logging.getLogger("httpx").setLevel(logging.WARNING)
    try:
        settings = Settings.load(arguments.env_file)
        if arguments.check_config:
            settings.require_key()
            print("配置通过。")
            return 0
    except (OSError, UnicodeError):
        print("无法读取配置文件。", file=sys.stderr)
        return 2
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    create_server(settings).run(transport="stdio")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
