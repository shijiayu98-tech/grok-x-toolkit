import argparse
import asyncio
import logging
import sys

import httpx
from pydantic import ValidationError
from pydantic_settings import SettingsError

from .config import Settings
from .grok_client import GrokClient, ReportError
from .notifier import send_alerts

LOGGER = logging.getLogger(__name__)


async def run_pipeline(settings: Settings, client: httpx.AsyncClient) -> bool:
    grok = GrokClient(client, settings)
    semaphore = asyncio.Semaphore(settings.max_concurrency)

    async def process_topic(topic: str) -> bool:
        async with semaphore:
            try:
                report = await grok.analyze_realtime_topic(topic)
                failures = await send_alerts(client, settings, report)
            except httpx.HTTPStatusError as error:
                LOGGER.error("话题 %r 请求失败（HTTP %d）", topic, error.response.status_code)
                return False
            except ReportError as error:
                LOGGER.error("话题 %r 处理失败（%s）", topic, error)
                return False
            except httpx.HTTPError as error:
                LOGGER.error("话题 %r 处理失败（%s）", topic, type(error).__name__)
                return False
            for failure in failures:
                LOGGER.error("话题 %r 通知失败（%s）", topic, failure)
            return not failures

    results = await asyncio.gather(*(process_topic(topic) for topic in settings.target_topics))
    return all(results)


async def run(settings: Settings, watch: bool) -> int:
    async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=10)) as client:
        while True:
            success = await run_pipeline(settings, client)
            if not watch:
                return int(not success)
            await asyncio.sleep(settings.interval_seconds)


def main() -> int:
    parser = argparse.ArgumentParser(description="监测 X 话题并发送舆情报告")
    parser.add_argument("--watch", action="store_true", help="按 INTERVAL_SECONDS 连续运行")
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    try:
        settings = Settings()
    except ValidationError as error:
        for issue in error.errors(include_input=False):
            field = ".".join(str(part).upper() for part in issue["loc"]) or "通知配置"
            LOGGER.error("配置 %s 无效（%s）", field, issue["msg"])
        return 2
    except SettingsError:
        LOGGER.error("环境变量格式无效，请检查 .env 中的 JSON 列表")
        return 2
    try:
        return asyncio.run(run(settings, arguments.watch))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
