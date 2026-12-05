from typing import Any

from mcp.server.fastmcp import FastMCP

from grok_engine import GrokEngine

mcp = FastMCP("Grok MCP Bridge")


@mcp.tool()
async def ask_grok_analyst(query: str, reference_data: str = "", search_x: bool = False) -> str:
    """分析问题与参考资料。启用 search_x 可查阅 X 的公开讨论。"""
    return await GrokEngine().deep_reason(query, reference_data, search_x)


@mcp.tool()
async def grok_structured_extractor(raw_text: str, schema_description: str) -> dict[str, Any]:
    """按 JSON Schema 提取字段。schema_description 接收 JSON Schema 字符串。"""
    return await GrokEngine().extract(raw_text, schema_description)


if __name__ == "__main__":
    mcp.run(transport="stdio")
