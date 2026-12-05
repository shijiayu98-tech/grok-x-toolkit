# Grok X Sentinel

按话题查询 X 上的公开讨论，输出情绪分数（−1 到 1）、主要讨论脉络、值得关注的信号和摘要。报告保留 Grok Responses API 注释中返回的原帖链接。分数描述本轮检索样本中的讨论倾向。证据不足时摘要会说明情况。[X Search 文档](https://docs.grok.com/developers/tools/x-search) · [引用文档](https://docs.grok.com/developers/tools/citations)

## 本地运行

在 `grok-x-sentinel` 目录执行以下命令。使用任意 Python 3.11 或更新版本的环境。

```sh
python -m pip install -r requirements.txt
```

将 `.env.example` 复制为 `.env`，填写 `XAI_API_KEY`，并按需设置监测话题。采用默认配置时，报告以每行一个 JSON 对象的形式输出到标准输出，运行日志写入标准错误。

```sh
python -m src.main
python -m src.main --watch
```

首条命令运行一轮。当任一话题分析失败或通知投递失败时，退出码为 `1`。配置错误时退出码为 `2`。第二条命令在每轮结束后等待 `INTERVAL_SECONDS`，再开始下一轮。搜索请求遇到临时网络故障、限流或服务端错误时最多尝试三次。多个通知渠道并行投递，同一轮的投递失败会记入日志。

## 配置

| 环境变量 | 默认值 | 用途 |
| --- | --- | --- |
| `XAI_API_KEY` | 必填 | Grok API 密钥 |
| `XAI_BASE_URL` | `https://api.x.ai/v1` | API 根地址，例如用于测试的兼容服务 |
| `GROK_MODEL` | `grok-4.7` | 支持 X Search 和结构化输出的模型 |
| `TARGET_TOPICS` | `["Grok API", "Model Context Protocol"]` | JSON 字符串数组，支持中文话题 |
| `LOOKBACK_DAYS` | `1` | X 搜索起始日期距当前 UTC 日期的天数 |
| `INTERVAL_SECONDS` | `3600` | 连续模式的轮间等待时间 |
| `MAX_CONCURRENCY` | `3` | 同时处理的话题数上限 |
| `WEBHOOK_URL` | 空 | 接收完整 JSON 报告的 HTTP 端点 |
| `DISCORD_WEBHOOK_URL` | 空 | 接收文本摘要的 Discord Webhook |
| `TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID` | 空 | 发送文本摘要所需的 Telegram 机器人令牌和目标聊天 ID，须同时配置 |

通用 Webhook 接收 `topic`、`from_date`、`to_date`、`sentiment_score`、`key_narratives`、`notable_signals`、`executive_summary` 和 `source_urls`。Discord 和 Telegram 消息在文本长度限制内最多附带三条原帖链接。

## Docker Compose

准备好 `.env` 后，在本目录运行。容器默认使用连续模式。

```sh
docker compose up --build -d
docker compose logs -f
docker compose down
```

## 测试

```sh
python -m unittest discover -s tests -v
```

测试覆盖搜索请求、重试、结构化报告和三个通知渠道，使用本地替身响应。
