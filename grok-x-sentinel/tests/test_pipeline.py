import asyncio
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch

import httpx
from pydantic import ValidationError
from tenacity import wait_none

from src.config import Settings
from src.delivery_history import DeliveryHistory
from src.grok_client import GrokClient, TopicReport
from src.main import run_pipeline
from src.notifier import format_message, send_alerts

ANALYSIS = {
    "sentiment_score": 0.25,
    "key_narratives": ["接口更新"],
    "notable_signals": ["文档开始迁移"],
    "executive_summary": "讨论集中在接口变更。",
}
SOURCE = "https://x.com/example/status/123"


def upstream_reply(score=0.25, searched=True):
    return {
        "status": "completed",
        "usage": {"server_side_tool_usage_details": {"x_search_calls": int(searched)}},
        "output": [{"type": "message", "content": [{
            "type": "output_text",
            "text": json.dumps(dict(ANALYSIS, sentiment_score=score)),
            "annotations": [
                {"type": "url_citation", "url": SOURCE},
                {"type": "url_citation", "url": SOURCE},
                {"type": "url_citation", "url": "https://example.org/status/123"},
            ],
        }]}],
    }


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        environment = patch.dict("os.environ", {}, clear=True)
        environment.start()
        self.addCleanup(environment.stop)

    async def test_slow_topic_does_not_block_other_reports(self):
        async def respond(request):
            payload = json.loads(request.content)
            topic = json.loads(payload["input"][1]["content"])["topic"]
            if topic == "超时":
                await asyncio.Event().wait()
            return httpx.Response(200, json=upstream_reply())

        settings = Settings(xai_api_key="local-test", target_topics=["超时", "正常"], _env_file=None)
        settings = settings.model_copy(update={"xai_timeout_seconds": 0.02})
        output = io.StringIO()
        with redirect_stdout(output), self.assertLogs("src.main", "ERROR") as errors:
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                self.assertFalse(await run_pipeline(settings, client))
        self.assertEqual(json.loads(output.getvalue())["topic"], "正常")
        self.assertIn("超过总时间限制", errors.output[0])

    async def test_slow_notification_does_not_block_other_destinations(self):
        async def respond(request):
            if request.url.host == "example.org":
                await asyncio.Event().wait()
            return httpx.Response(204)

        settings = Settings(xai_api_key="local-test", webhook_url="https://example.org/hook",
                            discord_webhook_url="https://discord.com/api/webhooks/test", _env_file=None)
        settings = settings.model_copy(update={"notification_timeout_seconds": 0.02})
        report = TopicReport(**ANALYSIS, topic="接口", from_date="2026-12-01", to_date="2026-12-02",
                             source_urls=[SOURCE])
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            self.assertEqual(await send_alerts(client, settings, report), ["Webhook TimeoutError"])

    async def test_retries_search_and_writes_report(self):
        requests = []

        def respond(request):
            requests.append(request)
            if len(requests) == 1:
                return httpx.Response(429)
            reply = upstream_reply(searched=False)
            reply["output"].insert(0, {"type": "custom_tool_call", "call_id": "xs_local_test"})
            return httpx.Response(200, json=reply)

        settings = Settings(xai_api_key="local-test", target_topics=["接口", " 接口 "], _env_file=None)
        output = io.StringIO()
        with patch.object(GrokClient._search.retry, "wait", wait_none()), redirect_stdout(output):
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                self.assertTrue(await run_pipeline(settings, client))

        self.assertEqual(len(requests), 2)
        self.assertTrue(all(request.url.path == "/v1/responses" for request in requests))
        self.assertEqual(requests[0].headers["Authorization"], "Bearer local-test")
        payload = json.loads(requests[0].content)
        search = payload["tools"][0]
        self.assertEqual(search["type"], "x_search")
        self.assertEqual((date.fromisoformat(search["to_date"]) - date.fromisoformat(search["from_date"])).days, 1)
        self.assertTrue(payload["text"]["format"]["strict"])
        report = json.loads(output.getvalue())
        self.assertEqual(report["source_urls"], [SOURCE])
        self.assertEqual(report["sentiment_score"], 0.25)

    async def test_destinations_are_independent_and_validated(self):
        deliveries = {}

        def respond(request):
            if request.url.host == "api.x.ai":
                return httpx.Response(200, json=upstream_reply())
            self.assertNotIn("Authorization", request.headers)
            deliveries[request.url.host] = json.loads(request.content)
            if request.url.host == "discord.com":
                return httpx.Response(403)
            if request.url.host == "api.telegram.org":
                return httpx.Response(200, json={"ok": False})
            return httpx.Response(204)

        settings = Settings(
            xai_api_key="local-test", target_topics=["接口"], webhook_url="https://example.org/webhook",
            discord_webhook_url="https://discord.com/api/webhooks/test", telegram_bot_token="test-token",
            telegram_chat_id="-123", _env_file=None,
        )
        with self.assertLogs("src.main", "ERROR") as errors:
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                self.assertFalse(await run_pipeline(settings, client))
        self.assertIn("Discord HTTP 403", errors.output[0])
        self.assertIn("Telegram 返回发送失败", errors.output[1])
        self.assertEqual(deliveries["example.org"]["source_urls"], [SOURCE])
        self.assertEqual(deliveries["discord.com"]["allowed_mentions"], {"parse": []})
        self.assertEqual(deliveries["api.telegram.org"]["chat_id"], "-123")

    async def test_bad_reports_and_unauthorized_topics_do_not_notify(self):
        responses = iter([
            httpx.Response(401),
            httpx.Response(200, json=upstream_reply(searched=False)),
            httpx.Response(200, json=upstream_reply(score=2)),
            httpx.Response(200, json={"status": "completed", "output": [None]}),
        ])

        def respond(request):
            self.assertEqual(request.url.host, "api.x.ai")
            return next(responses)

        settings = Settings(
            xai_api_key="local-test", target_topics=["一", "二", "三", "四"], max_concurrency=1,
            webhook_url="https://example.org/hook", _env_file=None,
        )
        with self.assertLogs("src.main", "ERROR") as errors:
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                self.assertFalse(await run_pipeline(settings, client))
        self.assertEqual(len(errors.output), 4)
        for message, expected in zip(errors.output, ("HTTP 401", "未确认执行 X 搜索", "格式无效", "格式无效")):
            self.assertIn(expected, message)

    async def test_preview_skips_configured_destinations(self):
        def respond(request):
            self.assertEqual(request.url.host, "api.x.ai")
            return httpx.Response(200, json=upstream_reply())

        settings = Settings(xai_api_key="local-test", target_topics=["接口"],
                            webhook_url="https://example.org/hook", _env_file=None)
        output = io.StringIO()
        with redirect_stdout(output):
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                self.assertTrue(await run_pipeline(settings, client, preview=True))
        self.assertEqual(json.loads(output.getvalue())["topic"], "接口")

    async def test_delivery_history_survives_restart_and_only_skips_successes(self):
        deliveries = []

        def respond(request):
            deliveries.append(request.url.host)
            status = 503 if request.url.host == "discord.com" and deliveries.count("discord.com") == 1 else 204
            return httpx.Response(status)

        settings = Settings(xai_api_key="local-test", webhook_url="https://example.org/hook",
                            discord_webhook_url="https://discord.com/api/webhooks/test", _env_file=None)
        report = TopicReport(**ANALYSIS, topic="接口", from_date="2026-12-01", to_date="2026-12-02",
                             source_urls=[SOURCE])
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "state" / "delivery.sqlite3"
                with patch("src.delivery_history.time.time", return_value=1000):
                    with DeliveryHistory.open(path, 60) as history:
                        self.assertEqual(await send_alerts(client, settings, report, history), ["Discord HTTP 503"])
                with patch("src.delivery_history.time.time", return_value=1010):
                    with DeliveryHistory.open(path, 60) as history:
                        shifted = report.model_copy(update={"to_date": "2026-12-03"})
                        self.assertEqual(await send_alerts(client, settings, shifted, history), [])
                        self.assertEqual(await send_alerts(client, settings, shifted, history), [])
                with patch("src.delivery_history.time.time", return_value=1080):
                    with DeliveryHistory.open(path, 60) as history:
                        history.prune()
                        self.assertEqual(await send_alerts(client, settings, report, history), [])
        self.assertEqual(deliveries, ["example.org", "discord.com", "discord.com", "example.org", "discord.com"])

    def test_requires_both_telegram_settings(self):
        with self.assertRaises(ValidationError):
            Settings(xai_api_key="local-test", telegram_chat_id="-123", _env_file=None)

    def test_truncates_without_dropping_sources(self):
        report = TopicReport(
            **dict(ANALYSIS, executive_summary="🚀" * 2100), topic="接口", from_date="2026-12-01",
            to_date="2026-12-02", source_urls=[SOURCE],
        )
        message = format_message(report, 1900)
        self.assertLessEqual(len(message.encode("utf-16-le")) // 2, 1900)
        self.assertTrue(message.endswith("…\n" + SOURCE))
