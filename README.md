# Grok X Toolkit

这个仓库包含两个可独立安装和运行的 Python 项目，分别用于 X 平台舆情监测和通过 MCP 调用 Grok。

| 项目 | 功能 | 运行方式 |
| --- | --- | --- |
| [grok-x-sentinel](grok-x-sentinel/) | 按话题搜索 X 的公开讨论，汇总情绪、讨论脉络和原帖链接，可推送到 Webhook、Discord 或 Telegram | Python 命令行、Docker Compose |
| [grok-mcp-bridge](grok-mcp-bridge/) | 通过 MCP 提供问答分析、可选 X 搜索，以及按 JSON Schema 提取字段 | MCP 客户端启动本地 stdio 服务 |

两个项目均需要 Python 3.11 或更新版本，分别提供依赖清单、`.env.example`、启动说明和无需外部密钥的测试。正式运行时，在对应项目中配置 `XAI_API_KEY`。调用 Grok 和 X 搜索可能产生 API 用量。[Grok API 模型与价格](https://docs.grok.com/developers/models)

## 获取代码

```sh
git clone https://github.com/shijiayu98-tech/grok-x-toolkit.git
cd grok-x-toolkit
```

## 许可

[MIT](LICENSE)
