import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .grok_client import TopicReport


class DeliveryHistory:
    def __init__(self, connection: sqlite3.Connection, window_seconds: int):
        self.connection = connection
        self.window_seconds = window_seconds
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS deliveries (
                    delivery_key TEXT PRIMARY KEY,
                    delivered_at INTEGER NOT NULL
                )
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS deliveries_expiry ON deliveries (delivered_at)
            """)

    @classmethod
    @contextmanager
    def open(cls, path: Path, window_seconds: int):
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
        try:
            yield cls(connection, window_seconds)
        finally:
            connection.close()

    def prune(self) -> None:
        with self.connection:
            self.connection.execute(
                "DELETE FROM deliveries WHERE delivered_at <= ?", (int(time.time()) - self.window_seconds,)
            )

    @staticmethod
    def key(channel: str, destination: str, recipient: str, report: TopicReport) -> str:
        content = report.model_dump(exclude={"from_date", "to_date", "source_urls"})
        content["source_urls"] = sorted(report.source_urls)
        value = json.dumps([channel, destination, recipient, content], sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(value.encode()).hexdigest()

    def was_delivered(self, key: str) -> bool:
        record = self.connection.execute(
            "SELECT 1 FROM deliveries WHERE delivery_key = ? AND delivered_at > ?",
            (key, int(time.time()) - self.window_seconds),
        ).fetchone()
        return record is not None

    def record(self, key: str) -> None:
        with self.connection:
            self.connection.execute("""
                INSERT INTO deliveries (delivery_key, delivered_at) VALUES (?, ?)
                ON CONFLICT(delivery_key) DO UPDATE SET delivered_at = excluded.delivered_at
            """, (key, int(time.time())))
