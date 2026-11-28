"""Deployment smoke test that sends no inference requests."""
import http.client
import json
import unittest


class WorkspaceSmoke(unittest.TestCase):
    def request(self, path, method="GET", headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", 8080, timeout=15)
        try:
            connection.request(method, path, headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_static_routes_and_headers(self):
        self.assertEqual(self.request("/ready")[0], 200)
        for path in ("/", "/playground", "/traces", "/cache", "/benchmarks", "/system"):
            with self.subTest(path=path):
                status, headers, body = self.request(path)
                self.assertEqual(status, 200)
                self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
                self.assertEqual(headers["X-Frame-Options"], "DENY")
                self.assertIn(b'id="root"', body)

    def test_gateway_and_benchmark_proxy(self):
        status, _, body = self.request("/health")
        self.assertEqual(status, 200)
        health = json.loads(body)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["router"], "ready")
        status, _, body = self.request("/api/v1/benchmarks")
        self.assertEqual(status, 200)
        report = next(item for item in json.loads(body) if item["id"] == "held-out")
        self.assertGreater(report["completed_generations"], 0)
        self.assertEqual(report["scheduled_generations"], 450)

    def test_proxy_and_cache_security(self):
        self.assertEqual(self.request("/", headers={"Host": "unrecognized.example"})[0], 403)
        self.assertEqual(self.request("/health", headers={"Origin": "https://unrecognized.example"})[0], 403)
        self.assertEqual(self.request("/api/v1/cache", method="DELETE")[0], 403)


if __name__ == "__main__":
    unittest.main()
