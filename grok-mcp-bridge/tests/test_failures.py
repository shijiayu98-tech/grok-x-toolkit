import asyncio
import unittest

import httpx

from config import Settings
from grok_engine import GrokEngine


class FailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_request_deadline_cancels_slow_upstream(self):
        cancelled = asyncio.Event()

        async def respond(request):
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        settings = Settings("local-test", "https://example.org/v1", "test", 0.02)
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            with self.assertRaisesRegex(ValueError, "TimeoutError"):
                await GrokEngine(settings, client).deep_reason("问题", "")
        self.assertTrue(cancelled.is_set())

    async def test_malformed_and_incomplete_responses_are_tool_errors(self):
        for body in (None, [], {"status": "incomplete"}, {"status": "completed", "output": [None]}):
            with self.subTest(body=body):
                async with httpx.AsyncClient(transport=httpx.MockTransport(
                    lambda request: httpx.Response(200, json=body)
                )) as client:
                    engine = GrokEngine(Settings("local-test", "https://example.org/v1", "test", 1), client)
                    with self.assertRaisesRegex(ValueError, "响应未完成或格式无效"):
                        await engine.deep_reason("问题", "")

    async def test_http_failure_hides_response_body_and_credentials(self):
        async with httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(401, text="private-response-body")
        )) as client:
            engine = GrokEngine(Settings("private-key", "https://example.org/v1", "test", 1), client)
            with self.assertRaises(ValueError) as error:
                await engine.deep_reason("问题", "")
        self.assertEqual(str(error.exception), "Grok 请求失败（HTTP 401）")
