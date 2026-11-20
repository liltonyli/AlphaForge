"""Loopback HTTP integration tests only; no external network or Broker ports."""

import http.client
import json
from threading import Thread

import pytest

from dashboard.backend.server import Config, LocalServer


@pytest.fixture
def service(tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html><title>Synthetic frontend</title>")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/test-123.js").write_text("/* synthetic */")
    (tmp_path / "assets/secret.js").symlink_to("/synthetic/private")
    server = LocalServer(0, Config(frontend=tmp_path))
    thread = Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
    thread.start()
    yield server
    server.shutdown()
    thread.join(timeout=3)
    server.server_close()
    assert not thread.is_alive()


def request(service, method="GET", path="/api/v1/dashboard", headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", service.server_port, timeout=3)
    connection.request(method, path, headers=headers or {})
    response = connection.getresponse()
    result = response.status, dict(response.getheaders()), response.read()
    connection.close()
    return result


def test_service_routes_and_headers(service):
    for path in ("/api/v1/dashboard", "/api/v1/research/runs", "/api/v1/health"):
        code, headers, body = request(service, path=path)
        assert code == 200
        assert json.loads(body)["schema_version"] == 1
        assert headers["Cache-Control"] == "no-store"
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
        assert "unsafe-inline" not in headers["Content-Security-Policy"]
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert "Access-Control-Allow-Origin" not in headers
        assert b"/Users/" not in body and b"Traceback" not in body
    assert service.server_address[0] == "127.0.0.1"
    assert request(service, path="/")[0] == 200
    assert request(service, path="/assets/test-123.js")[0] == 200
    assert request(service, path="/assets/secret.js")[0] == 503


@pytest.mark.parametrize(
    "method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS", "CONNECT", "TRACE", "HEAD"]
)
def test_methods_rejected(service, method):
    assert request(service, method=method)[0] == 405


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/dashboard?x=1",
        "/api/v1/order",
        "/../.env",
        "/assets/%2e%2e/secret",
        "//evil.test",
        "/api/v1/health/",
    ],
)
def test_unknown_paths(service, path):
    assert request(service, path=path)[0] == 404


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "evil.test"},
        {"Host": "localhost:8765"},
        {"Origin": "https://evil.test"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Content-Length": "1"},
        {"Transfer-Encoding": "chunked"},
    ],
)
def test_origin_and_host_rejected(service, headers):
    assert request(service, headers=headers)[0] == 403


def test_valid_same_origin(service):
    assert request(service, headers={"Origin": f"http://127.0.0.1:{service.server_port}"})[0] == 200


def test_header_budget(service):
    assert request(service, headers={"X-Large": "x" * 9000})[0] == 431


def test_duplicate_host(service):
    conn = http.client.HTTPConnection("127.0.0.1", service.server_port, timeout=3)
    conn.putrequest("GET", "/api/v1/dashboard")
    conn.putheader("Host", "evil.test")
    conn.endheaders()
    response = conn.getresponse()
    assert response.status == 403
    response.read()
    conn.close()
