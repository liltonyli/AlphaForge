"""Loopback HTTP integration tests only; no external network or Broker ports."""

import http.client
import json
import socket
import time
from threading import Event, Thread

import pytest

from dashboard.backend import server as server_module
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
    report = json.loads(request(service, path="/api/v1/research/runs")[2])
    assert report["availability"] == "UNAVAILABLE" and report["runs"] == []
    assert json.loads(request(service, path="/api/v1/health")[2])["research"] == "UNAVAILABLE"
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
        "/api/v1/research",
        "/api/v1/research/runs/COMPLETE.json",
        "/api/v1/research/runs?run=selected",
        "/research.json",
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


@pytest.mark.parametrize("prefix", [b"G", b"GET /api/v1/health HTTP/1.1\r\nX-Slow: "])
def test_overall_deadline_releases_slow_client(service, monkeypatch, prefix):
    # Shorten the deadline for the test. The peer keeps sending within the
    # inactivity timeout; only the absolute watchdog can interrupt that progress.
    monkeypatch.setattr(server_module, "REQUEST_SECONDS", 0.3)
    accepted = Event()
    stopped = Event()
    setup = server_module.Handler.setup

    def observed(handler):
        setup(handler)
        accepted.set()

    monkeypatch.setattr(server_module.Handler, "setup", observed)
    peer = socket.create_connection(("127.0.0.1", service.server_port), timeout=2)
    peer.sendall(prefix)
    assert accepted.wait(2)

    def trickle():
        while not stopped.wait(0.04):
            try:
                peer.sendall(b"x")
            except OSError:
                break

    writer = Thread(target=trickle)
    writer.start()
    start = time.monotonic()
    try:
        assert request(service, path="/api/v1/health")[0] == 200
        assert time.monotonic() - start < 1.5
        # The old connection has been shut down, not merely ignored.
        peer.settimeout(1)
        try:
            while peer.recv(4096):
                pass
        except ConnectionResetError:
            pass  # TCP may report shutdown with unread request bytes as RST.
    finally:
        stopped.set()
        writer.join(timeout=2)
        peer.close()
    assert not writer.is_alive()


def test_deadline_is_cancelled_and_joined(service, monkeypatch):
    timers = []
    timer = server_module.Timer

    def tracked(*args, **kwargs):
        item = timer(*args, **kwargs)
        timers.append(item)
        return item

    monkeypatch.setattr(server_module, "Timer", tracked)
    for _ in range(10):
        assert request(service, path="/api/v1/health")[0] == 200
    # A final request starts only after the preceding handler has joined its timer.
    assert len(timers) == 10 and all(not t.is_alive() for t in timers[:-1])


def test_excessive_request_line_does_not_stop_service(service):
    with socket.create_connection(("127.0.0.1", service.server_port), timeout=2) as peer:
        peer.sendall(b"GET /" + b"x" * 9000 + b" HTTP/1.1\r\n\r\n")
        try:
            assert peer.recv(4096) == b""
        except ConnectionResetError:
            pass
    assert request(service, path="/api/v1/health")[0] == 200
