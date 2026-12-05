# Grok X Sentinel

按话题查询 X 上的公开讨论，输出情绪分数（−1 到 1）、主要讨论脉络、值得关注的信号和摘要。报告保留 Grok Responses API 注释中返回的原帖链接。分数描述本轮检索样本中的讨论倾向。证据不足时摘要会说明情况。[X Search 文档](https://docs.grok.com/developers/tools/x-search) · [引用文档](https://docs.grok.com/developers/tools/citations)

## 本地运行

下载 ZIP 后可在解压目录执行 `python install.py`。脚本会创建独立环境并首次生成 `.env`，完成后按输出的命令进行配置检查。使用源码时，可在仓库根目录执行 `python scripts/install.py grok-x-sentinel`。运行和测试时使用该环境中的 Python。以下命令也支持已有的 Python 环境。

在 `grok-x-sentinel` 目录执行以下命令。使用任意 Python 3.11 或更新版本的环境。

```sh
python -m pip install -r requirements.txt
```

将 `.env.example` 复制为 `.env`，填写 `XAI_API_KEY`，并按需设置监测话题。采用默认配置时，报告以每行一个 JSON 对象的形式输出到标准输出，运行日志写入标准错误。

```sh
python -m src.main --check-config
python -m src.main --preview
python -m src.main
python -m src.main --watch
```

`--check-config` 在本地校验配置和必填项。`--preview` 调用 Grok 搜索一次并输出 JSON，跳过所有通知渠道，仍会计入 API 用量。普通运行执行一轮并按配置投递。`--watch` 在每轮结束后等待 `INTERVAL_SECONDS` 再开始下一轮。可用 `--env-file` 指定配置文件路径，同名进程环境变量优先。

单次运行中，任一话题分析或通知投递失败的退出码为 `1`。配置或状态文件错误的退出码为 `2`。搜索请求遇到临时网络故障、限流或服务端错误时最多尝试三次。多个通知渠道并行投递，各渠道的失败会分别记入日志。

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
| `XAI_TIMEOUT_SECONDS` | `120` | 每个话题分析的总时间上限，包含请求和重试等待，单位为秒 |
| `NOTIFICATION_TIMEOUT_SECONDS` | `15` | 每个通知请求的总时间上限，单位为秒 |
| `DEDUP_WINDOW_SECONDS` | `21600` | 连续模式的通知去重窗口，设为 `0` 可关闭 |
| `DELIVERY_STATE_PATH` | `.sentinel-state/deliveries.sqlite3` | 去重状态路径。Compose 默认使用 `/app/state/deliveries.sqlite3` |
| `WEBHOOK_URL` | 空 | 接收完整 JSON 报告的 HTTP 端点 |
| `DISCORD_WEBHOOK_URL` | 空 | 接收文本摘要的 Discord Webhook |
| `TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID` | 空 | 发送文本摘要所需的 Telegram 机器人令牌和目标聊天 ID，须同时配置 |

通用 Webhook 接收 `topic`、`from_date`、`to_date`、`sentiment_score`、`key_narratives`、`notable_signals`、`executive_summary` 和 `source_urls`。Discord 和 Telegram 消息在文本长度限制内最多附带三条原帖链接。

## 连续运行与通知恢复

连续模式按目标保存成功投递的记录。同一报告内容在窗口内再次出现时，跳过已成功送达的目标，失败目标仍可接收下一轮的报告。搜索日期变化和原帖链接排序变化不会单独触发通知。单次运行和预览不会保存投递记录。状态文件只保存目标与报告内容的哈希及成功时间。

每个部署实例使用自己的状态文件。外部渠道接收请求到本地写入成功记录之间若发生进程中断，下轮可能重复投递。使用 Compose 时保留 `sentinel-state` 命名卷即可保留去重状态。

## Docker Compose

准备好 `.env` 后，在本目录运行。容器默认使用连续模式。

```sh
docker compose run --rm grok-sentinel python -m src.main --check-config
docker compose up --build -d
docker compose logs -f
docker compose down
```

## 测试

```sh
python -m unittest discover -s tests -v
```

测试覆盖搜索请求、重试、结构化报告和三个通知渠道，使用本地替身响应。

| 故障表现 | 排查方式 |
| --- | --- |
| 配置检查失败 | 检查 `.env` 所在路径、JSON 格式的话题数组，以及 Telegram 令牌和聊天 ID 是否成对填写 |
| Grok 返回 `401` 或 `403` | 在部署方账户中检查密钥、访问权限和 API 根地址 |
| Grok 返回 `429` | 检查账户限额，减少 `MAX_CONCURRENCY` 或延长 `INTERVAL_SECONDS` |
| 通知渠道投递失败 | 核对失败渠道的地址、机器人权限和聊天 ID，随后用单次运行检查 |
| 通知状态文件无法使用 | 检查当前用户对状态目录的写权限。使用 Compose 时确认命名卷挂载到 `/app/state` |
