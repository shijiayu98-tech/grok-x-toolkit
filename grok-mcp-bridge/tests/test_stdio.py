import json
import os
import sys
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SCHEMA = {
    "type": "object",
    "properties": {"quantity": {"type": "integer"}},
    "required": ["quantity"],
    "additionalProperties": False,
}


class LocalProvider(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/v1/responses" or self.headers.get("Authorization") != "Bearer local-test":
            self.send_error(401)
            return
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        request = json.loads(body["input"][1]["content"])
        self.server.requests.append((request, body))
        if "text" in body:
            output = '{"quantity":"三"}' if request["raw_text"] == "错误类型" else '{"quantity":3}'
        else:
            output = "讨论集中在计划日期。"
        payload = json.dumps({
            "status": "completed",
            "usage": {"server_side_tool_usage_details": {"x_search_calls": int("tools" in body)}},
            "output": [{"type": "message", "content": [{"type": "output_text", "text": output}]}],
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_args):
        pass


class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_client_lists_and_calls_both_tools(self):
        provider = ThreadingHTTPServer(("127.0.0.1", 0), LocalProvider)
        provider.requests = []
        thread = Thread(target=provider.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(provider.server_close)
        self.addCleanup(provider.shutdown)

        env = {
            "XAI_API_KEY": "local-test",
            "XAI_BASE_URL": f"http://127.0.0.1:{provider.server_port}/v1",
            "GROK_MODEL": "local-test-model",
            "NO_PROXY": "127.0.0.1",
            "PYTHONUTF8": "1",
        }
        if "PYTHONPATH" in os.environ:
            env["PYTHONPATH"] = os.environ["PYTHONPATH"]
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(Path(__file__).resolve().parents[1] / "server.py")],
            env=env,
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                self.assertEqual({tool.name for tool in tools.tools}, {
                    "ask_grok_analyst", "grok_structured_extractor",
                })
                for tool in tools.tools:
                    self.assertNotIn("ctx", tool.inputSchema["properties"])
                analysis = await session.call_tool("ask_grok_analyst", {
                    "query": "讨论焦点是什么？", "reference_data": "预计下周发布", "search_x": True,
                })
                self.assertFalse(analysis.isError)
                self.assertEqual(analysis.content[0].text, "讨论集中在计划日期。")
                self.assertEqual(provider.requests[0][0]["reference_data"], "预计下周发布")
                self.assertEqual(provider.requests[0][1]["tools"], [{"type": "x_search"}])

                fields = await session.call_tool("grok_structured_extractor", {
                    "raw_text": "库存有三件", "schema_description": json.dumps(SCHEMA),
                })
                self.assertFalse(fields.isError)
                self.assertEqual(fields.structuredContent, {"quantity": 3})
                self.assertEqual(provider.requests[1][1]["text"]["format"]["schema"], SCHEMA)

                invalid_output = await session.call_tool("grok_structured_extractor", {
                    "raw_text": "错误类型", "schema_description": json.dumps(SCHEMA),
                })
                self.assertTrue(invalid_output.isError)
                self.assertIn("未通过 JSON Schema 校验", invalid_output.content[0].text)

                invalid_schema = await session.call_tool("grok_structured_extractor", {
                    "raw_text": "库存有三件", "schema_description": '{"type":"array"}',
                })
                self.assertTrue(invalid_schema.isError)
                self.assertIn("根类型为 object", invalid_schema.content[0].text)
                remote_schema = dict(SCHEMA, properties={"quantity": {"$ref": "https://example.org/schema"}})
                blocked = await session.call_tool("grok_structured_extractor", {
                    "raw_text": "库存有三件", "schema_description": json.dumps(remote_schema),
                })
                self.assertTrue(blocked.isError)
                self.assertIn("本地定义", blocked.content[0].text)
                self.assertEqual(len(provider.requests), 3)

                local_schema = dict(SCHEMA, properties={"quantity": {"$ref": "#/$defs/count"}},
                                    **{"$defs": {"count": {"type": "integer"}}})
                result = await session.call_tool("grok_structured_extractor", {
                    "raw_text": "库存有三件", "schema_description": json.dumps(local_schema),
                })
                self.assertFalse(result.isError)
                self.assertEqual(result.structuredContent, {"quantity": 3})
