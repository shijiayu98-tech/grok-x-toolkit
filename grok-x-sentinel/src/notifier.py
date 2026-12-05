import asyncio

import httpx

from .config import Settings
from .delivery_history import DeliveryHistory
from .grok_client import TopicReport


def alert_text(report: TopicReport) -> str:
    separator = "、"
    return "\n".join((
        f"话题监测 · {report.topic}",
        f"范围 {report.from_date} 至 {report.to_date}（UTC）",
        f"讨论情绪 {report.sentiment_score:+.2f}",
        f"摘要 {report.executive_summary}",
        f"主要讨论 {separator.join(report.key_narratives) or '暂无'}",
        f"值得关注 {separator.join(report.notable_signals) or '暂无'}",
    ))


def format_message(report: TopicReport, limit: int) -> str:
    sources = "".join(f"\n{url}" for url in report.source_urls[:3])
    available = limit - len(sources)
    encoded = alert_text(report).encode("utf-16-le")
    if len(encoded) <= available * 2:
        return encoded.decode("utf-16-le") + sources
    message = encoded[:(available - 1) * 2].decode("utf-16-le", errors="ignore") + "…"
    return message + sources


def print_report(report: TopicReport) -> None:
    print(report.model_dump_json(), flush=True)


async def send_alerts(
    client: httpx.AsyncClient, settings: Settings, report: TopicReport, history: DeliveryHistory | None = None
) -> list[str]:
    destinations = []
    body = report.model_dump(mode="json")
    if settings.webhook_url:
        destinations.append(("Webhook", str(settings.webhook_url), body))
    if settings.discord_webhook_url:
        destinations.append(("Discord", str(settings.discord_webhook_url), {
            "content": format_message(report, 1900), "allowed_mentions": {"parse": []},
        }))
    if settings.telegram_bot_token:
        token = settings.telegram_bot_token.get_secret_value()
        destinations.append(("Telegram", f"https://api.telegram.org/bot{token}/sendMessage", {
            "chat_id": settings.telegram_chat_id, "text": format_message(report, 4000),
            "link_preview_options": {"is_disabled": True},
        }))
    if not destinations:
        print_report(report)
        return []

    async def deliver(channel: str, url: str, payload: dict) -> str | None:
        if history is not None:
            key = history.key(channel, url, payload.get("chat_id", ""), report)
            if history.was_delivered(key):
                return None
        try:
            response = await asyncio.wait_for(
                client.post(url, json=payload, timeout=settings.notification_timeout_seconds),
                timeout=settings.notification_timeout_seconds,
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            return f"{channel} HTTP {error.response.status_code}"
        except (httpx.HTTPError, httpx.InvalidURL, TimeoutError) as error:
            return f"{channel} {type(error).__name__}"
        if channel == "Telegram":
            try:
                if response.json().get("ok") is not True:
                    return "Telegram 返回发送失败"
            except (ValueError, AttributeError):
                return "Telegram 响应格式无效"
        if history is not None:
            history.record(key)
        return None

    results = await asyncio.gather(*(deliver(*destination) for destination in destinations))
    return [result for result in results if result is not None]
