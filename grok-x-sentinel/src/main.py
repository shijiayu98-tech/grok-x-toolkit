import argparse
import asyncio
import logging
import sqlite3
import sys
from contextlib import nullcontext
from pathlib import Path

import httpx
from pydantic import ValidationError
from pydantic_settings import SettingsError

from .config import Settings
from .delivery_history import DeliveryHistory
from .grok_client import GrokClient, ReportError
from .notifier import print_report, send_alerts

LOGGER = logging.getLogger(__name__)


async def run_pipeline(
    settings: Settings, client: httpx.AsyncClient, *, preview: bool = False, history: DeliveryHistory | None = None
) -> bool:
    grok = GrokClient(client, settings)
    semaphore = asyncio.Semaphore(settings.max_concurrency)

    async def process_topic(topic: str) -> bool:
        async with semaphore:
            try:
                async with asyncio.timeout(settings.xai_timeout_seconds):
                    report = await grok.analyze_realtime_topic(topic)
                if preview:
                    print_report(report)
                    return True
                failures = await send_alerts(client, settings, report, history)
            except httpx.HTTPStatusError as error:
                LOGGER.error("话题 %r 请求失败（HTTP %d）", topic, error.response.status_code)
                return False
            except ReportError as error:
                LOGGER.error("话题 %r 处理失败（%s）", topic, error)
                return False
            except TimeoutError:
                LOGGER.error("话题 %r 分析超过总时间限制", topic)
                return False
            except httpx.HTTPError as error:
                LOGGER.error("话题 %r 处理失败（%s）", topic, type(error).__name__)
                return False
            for failure in failures:
                LOGGER.error("话题 %r 通知失败（%s）", topic, failure)
            return not failures

    results = await asyncio.gather(*(process_topic(topic) for topic in settings.target_topics))
    return all(results)


async def run(settings: Settings, watch: bool, preview: bool = False) -> int:
    timeout = httpx.Timeout(settings.xai_timeout_seconds, connect=min(10, settings.xai_timeout_seconds))
    has_channels = any((settings.webhook_url, settings.discord_webhook_url, settings.telegram_bot_token))
    state = (
        DeliveryHistory.open(settings.delivery_state_path, settings.dedup_window_seconds)
        if watch and has_channels and settings.dedup_window_seconds else nullcontext()
    )
    with state as history:
        async with httpx.AsyncClient(timeout=timeout) as client:
            while True:
                if history is not None:
                    history.prune()
                success = await run_pipeline(settings, client, preview=preview, history=history)
                if not watch:
                    return int(not success)
                await asyncio.sleep(settings.interval_seconds)


def main() -> int:
    parser = argparse.ArgumentParser(description="监测 X 话题并发送舆情报告")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--watch", action="store_true", help="按 INTERVAL_SECONDS 连续运行")
    modes.add_argument("--preview", action="store_true", help="检索一次并输出 JSON，跳过通知")
    modes.add_argument("--check-config", action="store_true", help="检查本地配置，跳过网络请求")
    parser.add_argument("--env-file", type=Path, help="配置文件路径")
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    try:
        if arguments.env_file is not None and not arguments.env_file.is_file():
            parser.error("指定的配置文件不存在")
        settings = Settings(_env_file=arguments.env_file or Path(".env"))
    except ValidationError as error:
        for issue in error.errors(include_input=False):
            field = ".".join(str(part).upper() for part in issue["loc"]) or "通知配置"
            LOGGER.error("配置 %s 无效（%s）", field, issue["msg"])
        return 2
    except (SettingsError, OSError, UnicodeError):
        LOGGER.error("环境变量格式无效，请检查 .env 中的 JSON 列表")
        return 2
    if arguments.check_config:
        print(f"配置通过，监测话题数 {len(settings.target_topics)}。")
        return 0
    try:
        return asyncio.run(run(settings, arguments.watch, arguments.preview))
    except (OSError, sqlite3.Error) as error:
        LOGGER.error("无法使用通知状态文件（%s）", type(error).__name__)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
