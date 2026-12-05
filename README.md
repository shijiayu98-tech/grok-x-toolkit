# Grok X Toolkit

这个仓库包含两个可独立安装和运行的 Python 项目，分别用于 X 平台舆情监测和通过 MCP 调用 Grok。

| 项目 | 功能 | 运行方式 |
| --- | --- | --- |
| [grok-x-sentinel](grok-x-sentinel/) | 按话题搜索 X 的公开讨论，汇总情绪、讨论脉络和原帖链接，可推送到 Webhook、Discord 或 Telegram | Python 命令行、Docker Compose |
| [grok-mcp-bridge](grok-mcp-bridge/) | 通过 MCP 提供问答分析、可选 X 搜索，以及按 JSON Schema 提取字段 | MCP 客户端启动本地 stdio 服务 |

两个项目均需要 Python 3.11 或更新版本，分别提供依赖清单、`.env.example`、启动说明和无需外部密钥的测试。正式运行时，在对应项目中配置 `XAI_API_KEY`。调用 Grok 和 X 搜索可能产生 API 用量。[Grok API 模型与价格](https://docs.grok.com/developers/models)

## 安装交付包

在 [GitHub Releases](https://github.com/shijiayu98-tech/grok-x-toolkit/releases) 下载需要的项目 ZIP 和 `SHA256SUMS.txt`，比对下载文件的 SHA-256 后解压。每个压缩包都带有安装说明、配置示例、测试和 MIT 许可证，可以单独使用。

在 Windows PowerShell 查看文件哈希。

```powershell
Get-FileHash .\grok-x-sentinel-v1.2.0.zip -Algorithm SHA256
```

在 Linux 校验同一目录下的两个压缩包。只下载了一个项目时，可用 `sha256sum 文件名`，再对照校验清单中对应的行。

```sh
sha256sum -c SHA256SUMS.txt
```

解压后，在项目目录运行 `python install.py`，自动创建 `.venv`、安装并检查依赖，以及首次生成 `.env`。安装脚本会输出对应平台的配置自检命令。MCP 项目还会生成带绝对路径的 `mcp-client.json`。填写部署方提供的密钥后执行自检，Sentinel 可以先预览报告，再启用通知。重复安装会保留已有 `.env`。

## 获取开发源码

```sh
git clone https://github.com/shijiayu98-tech/grok-x-toolkit.git
cd grok-x-toolkit
```

用 `python scripts/build_release.py v1.2.0` 从当前 Git 提交构建两个 ZIP 和校验清单。版本变更见 [CHANGELOG.md](CHANGELOG.md)。

## 许可

[MIT](LICENSE)
