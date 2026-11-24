"""Fixed-route, same-origin, loopback-only display HTTP server. No acquisition capability."""

import argparse
import http.client
import os
import re
import socket
import sys
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Timer

from .research import read_run
from .safeio import Rejected, decode, directory, encode, entries, read_file, require, stamp
from .schema import utc_now, validate_snapshot, view

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)
API_PATHS = {"/api/v1/dashboard", "/api/v1/research/runs", "/api/v1/health"}
REQUEST_SECONDS = 2.0


@dataclass(frozen=True)
class Config:
    display_dir: Path | None = None
    research_runs: tuple[Path, ...] = ()
    frontend: Path | None = None

    def __post_init__(self) -> None:
        require(len(self.research_runs) <= 8)
        if self.display_dir is not None:
            require(self.display_dir.name == "dashboard-display-v1")
        for path in (self.display_dir, self.frontend, *self.research_runs):
            require(path is None or (path.is_absolute() and ".." not in path.parts))


def dashboard(config: Config) -> dict:
    now = utc_now()
    source, reason = None, "NO_SOURCE_CONFIGURED"
    if config.display_dir is not None:
        try:
            with directory(config.display_dir, private=True) as fd:
                before = stamp(os.fstat(fd))
                require(set(entries(fd)) <= {"snapshot.json"})
                data = read_file(fd, "snapshot.json", private=True)
                source = validate_snapshot(decode(data), now)
                require(read_file(fd, "snapshot.json", private=True) == data)
                require(stamp(os.fstat(fd)) == before)
                with directory(config.display_dir, private=True) as current:
                    require(stamp(os.fstat(current)) == before)
            reason = "NO_DATA"
        except FileNotFoundError:
            source = None
            reason = "NO_DATA"
        except (Rejected, OSError, ValueError, TypeError, KeyError, OverflowError):
            source = None
            reason = "INVALID_SNAPSHOT"
    result = {
        "schema_version": 1,
        "read_at": now.isoformat(),
        "execution_available": False,
        "broker_connection": "UNKNOWN",
    }
    for kind in ("account", "quote"):
        result[kind] = view(
            source[kind] if source else None, source["exported_at"] if source else None, now, reason
        )
        if reason == "INVALID_SNAPSHOT":
            result[kind]["availability"] = "ERROR"
    return result


def research(config: Config) -> dict:
    now = utc_now()
    result = {
        "schema_version": 1,
        "read_at": now.isoformat(),
        "runs": [],
        "availability": "UNAVAILABLE",
        "reason_codes": ["NO_SOURCE_CONFIGURED"],
    }
    if config.research_runs:
        try:
            result["runs"] = [read_run(path, now) for path in config.research_runs]
            require(len({run["run_id"] for run in result["runs"]}) == len(result["runs"]))
            result.update(availability="AVAILABLE", reason_codes=["HISTORICAL_RESEARCH"])
        except (Rejected, OSError, ValueError, TypeError, KeyError, OverflowError):
            result.update(runs=[], availability="ERROR", reason_codes=["INVALID_PUBLICATION"])
    return result


def health(config: Config) -> dict:
    display, reports = dashboard(config), research(config)
    return {
        "schema_version": 1,
        "read_at": display["read_at"],
        "service": "READ_ONLY",
        "broker_connection": "UNKNOWN",
        "execution_available": False,
        "account": {k: display["account"][k] for k in ("availability", "freshness")},
        "quote": {k: display["quote"][k] for k in ("availability", "freshness")},
        "research": reports["availability"],
    }


class HeaderBudget:
    """Limit total request-line/header bytes, independent of individual header lengths."""

    def __init__(self, stream: object) -> None:
        self.stream = stream
        self.remaining = 8192

    def readline(self, limit: int = -1) -> bytes:
        data = self.stream.readline(min(limit if limit >= 0 else 8193, self.remaining + 1))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise http.client.LineTooLong("headers")
        return data

    def close(self) -> None:
        self.stream.close()


class LocalServer(HTTPServer):
    def __init__(self, port: int, config: Config) -> None:
        self.config = config
        super().__init__(("127.0.0.1", port), Handler)

    def handle_error(self, request: object, client_address: object) -> None:
        # Never log request text, exceptions, account values or local paths.
        pass


class Handler(BaseHTTPRequestHandler):
    server: LocalServer
    server_version = "AlphaForgeDisplay/1"
    sys_version = ""

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(REQUEST_SECONDS)
        self.rfile = HeaderBudget(self.rfile)
        # One active handler and one joined watchdog: no worker pool or task queue.
        # A socket inactivity timeout alone can be prolonged by trickled bytes.
        self.deadline = Timer(REQUEST_SECONDS, self.expire_connection)
        self.deadline.daemon = True
        self.deadline.start()

    def expire_connection(self) -> None:
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def finish(self) -> None:
        try:
            super().finish()
        finally:
            self.deadline.cancel()
            self.deadline.join()

    def log_message(self, format: str, *args: object) -> None:
        pass

    def respond(self, code: int, data: bytes, content_type: str = "application/json") -> None:
        self.close_connection = True
        self.send_response(code)
        for name, value in {
            "Content-Type": content_type,
            "Content-Length": str(len(data)),
            "Cache-Control": "no-store",
            "Content-Security-Policy": CSP,
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Connection": "close",
        }.items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        self.respond(code, b'{"error":"REQUEST_REJECTED"}\n')

    def parse_request(self) -> bool:
        if not super().parse_request():
            return False
        expected = f"127.0.0.1:{self.server.server_port}"
        if (
            self.headers.get_all("Host") != [expected]
            or (self.headers.get_all("Origin") not in (None, [f"http://{expected}"]))
            or self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none")
            or self.headers.get_all("Transfer-Encoding") is not None
            or self.headers.get_all("Content-Length") not in (None, ["0"])
        ):
            self.send_error(403)
            return False
        if self.command != "GET":
            self.send_error(405)
            return False
        return True

    def do_GET(self) -> None:
        try:
            routes = {
                "/api/v1/dashboard": dashboard,
                "/api/v1/research/runs": research,
                "/api/v1/health": health,
            }
            if self.path in API_PATHS:
                self.respond(200, encode(routes[self.path](self.server.config)))
                return
            root = self.server.config.frontend
            if root is not None and self.path in {"/", "/index.html"}:
                with directory(root) as fd:
                    self.respond(200, read_file(fd, "index.html"), "text/html; charset=utf-8")
                return
            if root is not None and re.fullmatch(r"/assets/[A-Za-z0-9_-]+\.(?:js|css)", self.path):
                name = self.path.rsplit("/", 1)[1]
                with directory(root / "assets") as fd:
                    self.respond(
                        200,
                        read_file(fd, name),
                        "text/javascript" if name.endswith(".js") else "text/css",
                    )
                return
            self.send_error(404)
        except Exception:
            self.respond(503, b'{"error":"READ_UNAVAILABLE"}\n')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--display-dir", type=Path)
    parser.add_argument("--research-run", action="append", type=Path, default=[])
    parser.add_argument("--frontend", type=Path)
    args = parser.parse_args()
    try:
        require(1024 <= args.port <= 65535)
        config = Config(args.display_dir, tuple(args.research_run), args.frontend)
        with LocalServer(args.port, config) as server:
            print(f"Read-only Dashboard: http://127.0.0.1:{server.server_port}", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (Rejected, OSError):
        print("STARTUP_REJECTED", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
