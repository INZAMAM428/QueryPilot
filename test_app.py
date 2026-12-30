import sqlite3
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import app, sources
from benchmark import benchmark
from database import execute


class Checks(unittest.TestCase):
    def setUp(self):
        self.c = TestClient(app)

    def test_schema(self):
        self.assertEqual(
            set(self.c.get("/api/sources").json()["Retail demo"]),
            {"customers", "products", "orders"},
        )

    def test_rejection(self):
        for sql in [
            "DELETE FROM orders",
            "select 1; select 2",
            "PRAGMA user_version",
            'ATTACH DATABASE ":memory:" AS other',
            'SELECT load_extension("missing")',
            "WITH c AS (SELECT 1) DELETE FROM products",
            "SELECT * FROM sqlite_master",
            "update orders set quantity=1",
        ]:
            with self.subTest(sql=sql):
                self.assertEqual(
                    self.c.post("/api/run", json={"sql": sql}).status_code, 400
                )
        self.assertEqual(
            self.c.post("/api/run", json={"sql": "select count(*) from orders"}).json()[
                "rows"
            ],
            [[1600]],
        )

    def test_timeout(self):
        with self.assertRaises(sqlite3.OperationalError):
            execute(
                sources["Retail demo"],
                "SELECT count(*) FROM orders a CROSS JOIN orders b",
                timeout=0,
            )

    def test_preview(self):
        data = self.c.post("/api/plan", json={"sql": "select * from orders"}).json()
        self.assertIn("detail", data["columns"])

    def test_limit(self):
        d = self.c.post(
            "/api/run", json={"sql": "select * from orders", "limit": 4}
        ).json()
        self.assertTrue(d["truncated"])
        self.assertEqual(len(d["rows"]), 4)

    def test_cte(self):
        r = self.c.post(
            "/api/run",
            json={
                "sql": "WITH a AS (SELECT product FROM products) SELECT count(*) FROM a"
            },
        )
        self.assertEqual(r.json()["rows"], [[8]])

    def test_cross_origin(self):
        self.assertEqual(
            self.c.post(
                "/api/run",
                json={"sql": "select 1"},
                headers={"Origin": "https://another.invalid"},
            ).status_code,
            403,
        )

    def test_unknown(self):
        self.assertEqual(
            self.c.post(
                "/api/run", json={"source": "unknown", "sql": "select 1"}
            ).status_code,
            404,
        )

    def test_repair(self):
        with patch(
            "assistant.ollama",
            side_effect=[
                "select missing from products",
                "select product from products",
            ],
        ):
            data = self.c.post(
                "/api/generate", json={"model": "mock", "question": "product names"}
            ).json()
            self.assertTrue(data["repaired"])

    def test_benchmark(self):
        self.assertGreaterEqual(benchmark()["matched"], 17)

    def test_question(self):
        self.assertEqual(
            self.c.post(
                "/api/generate", json={"question": "delete all orders"}
            ).status_code,
            400,
        )
