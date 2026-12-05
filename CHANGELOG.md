# 版本记录

## v1.1.0

- Sentinel 新增配置自检、报告预览、独立通知超时和按目标保存的 SQLite 去重状态。Docker Compose 的命名卷保存跨容器重启所需的状态。
- MCP Bridge 新增配置自检和指定配置文件，复用会话内的 HTTP 连接，并在请求上游前拒绝外部 Schema 引用。
- 两个项目采用已验证的直接依赖版本。持续集成覆盖 Ubuntu、Windows、Python 3.11 与 3.13，并检查独立交付包的启动入口和 Sentinel 容器状态卷。
- GitHub Releases 分别提供两个项目的 ZIP 和 SHA-256 校验清单。
