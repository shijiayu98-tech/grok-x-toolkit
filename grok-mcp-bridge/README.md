# Grok MCP Bridge

通过标准输入输出（stdio）向 MCP 客户端提供两个工具。项目使用支持 Python 3.11 的 MCP Python SDK 1.x 接口。[MCP Python SDK](https://py.sdk.modelcontextprotocol.io/v1/)

## 安装与连接

下载 ZIP 后，在解压目录执行 `python install.py`。脚本创建独立环境，首次生成 `.env`，并输出带有绝对路径的 `mcp-client.json`。填写密钥并按脚本输出的命令完成自检后，将该 JSON 中的服务器项合并到客户端配置。使用源码时，可在仓库根目录执行 `python scripts/install.py grok-mcp-bridge`。重复安装会保留已有 `.env`，重新生成的客户端配置跟随当前目录。

在 `grok-mcp-bridge` 目录执行以下命令。

```sh
python -m pip install -r requirements.txt
```

将 `.env.example` 复制为 `server.py` 同目录下的 `.env`，填写 `XAI_API_KEY`。客户端显式传入的同名环境变量优先。`XAI_BASE_URL` 默认是 `https://api.x.ai/v1`，`GROK_MODEL` 默认是 `grok-4.7`。

连接客户端前可先运行 `python server.py --check-config` 校验配置和必填项。该命令不访问网络。`XAI_TIMEOUT_SECONDS` 默认为 `120`，用于设置 Grok 请求的总时间上限。使用其他配置文件时，可在命令和客户端的 `args` 中加入 `--env-file` 及配置文件绝对路径。

在 Cursor、Claude Desktop 或其他支持 `mcpServers` 的 MCP 客户端中加入以下配置。两处绝对路径分别指向安装了依赖的 Python 解释器和本项目的 `server.py`。Windows 路径可用 `/`，或在 JSON 中将每个反斜杠写成 `\\`。

```json
{
  "mcpServers": {
    "grok-bridge": {
      "command": "/absolute/path/to/python",
      "args": ["/absolute/path/to/grok-mcp-bridge/server.py"]
    }
  }
}
```

客户端会启动 `server.py` 并建立 stdio 会话。用终端直接运行 `python server.py` 时，进程会等待 MCP 协议消息。

## 工具

| 工具 | 输入 | 输出 |
| --- | --- | --- |
| `ask_grok_analyst` | `query` 为问题，`reference_data` 为可选资料。`search_x` 为可选布尔值，默认为 `false` | 分析文本。启用 X 搜索时，响应可包含原帖引用 |
| `grok_structured_extractor` | `raw_text` 为待提取文本，`schema_description` 为 JSON Schema 字符串 | 通过本地 JSON Schema 校验的结构化对象 |

提取工具接收根类型为 `object` 的 JSON Schema。建议显式列出 `properties` 和 `required`，并设置 `additionalProperties: false`。可空字段使用包含 `null` 的类型。使用本地 `$defs` 和 `#/…` 引用组织嵌套结构。可用的约束取决于 Grok API 支持的 Schema 子集。[结构化输出文档](https://docs.grok.com/developers/model-capabilities/text/structured-outputs)

调用 `grok_structured_extractor` 的参数示例。

```json
{
  "raw_text": "库存有三件。",
  "schema_description": "{\"type\":\"object\",\"properties\":{\"quantity\":{\"type\":\"integer\"}},\"required\":[\"quantity\"],\"additionalProperties\":false}"
}
```

期望结构为 `{"quantity": 3}`。配置错误、上游请求失败或结构校验失败时，工具通过 MCP 返回错误状态。

工具只能解析以 `#` 开头的 Schema 引用。传入的查询与资料会发送到配置的 Grok API 地址。客户端连接后可先列出两个工具，再用上述示例验收提取流程。

## 测试

```sh
python -m unittest discover -s tests -v
```

测试启动真实的 stdio 子进程，验证客户端能够发现并调用两个工具。上游响应由本地 HTTP 服务提供。

| 故障表现 | 排查方式 |
| --- | --- |
| 客户端发现不到工具 | 确认 `command` 指向安装过本项目依赖的 Python，`args` 指向正确的 `server.py`，随后重新连接客户端 |
| 配置错误或请求返回 `401` | 用客户端所用的 Python 执行 `--check-config`，检查 `.env`、环境变量优先级和密钥权限 |
| 请求返回 `429` 或超时 | 检查账户限额，降低并发调用，或根据运行环境调整 `XAI_TIMEOUT_SECONDS` |
| Schema 校验失败 | 核对 `required`、字段类型与 `additionalProperties`，并将外部定义放入本地 `$defs` |
