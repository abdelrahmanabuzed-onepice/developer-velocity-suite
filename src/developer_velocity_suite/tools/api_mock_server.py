"""Lightweight configurable HTTP JSON API mock server for testing and local integration."""

from __future__ import annotations

import argparse
import http.server
import json
import math
import os
import sys
import threading
import time
from typing import Any, Dict, List, Optional

from developer_velocity_suite.tools._privacy import (
    has_symlink_or_reparse_ancestor,
    is_symlink_or_reparse,
    read_safe_input_bytes,
    sanitize_url_and_ips,
)


class MockRequestHandler(http.server.BaseHTTPRequestHandler):
    """Dynamic mock HTTP request handler serving predefined JSON routes."""

    routes: Dict[str, Dict[str, Any]] = {}
    default_latency_ms: int = 0

    def _send_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")

    def do_GET(self):
        self._handle_request("GET")

    def do_POST(self):
        self._handle_request("POST")

    def do_PUT(self):
        self._handle_request("PUT")

    def do_DELETE(self):
        self._handle_request("DELETE")

    def _handle_request(self, method: str):
        path = self.path.split("?")[0]
        route_key = f"{method}:{path}"
        route = self.routes.get(route_key) or self.routes.get(path)

        if not route:
            # 404 Not Found
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(json.dumps({"error": "Route not configured", "path": path}, ensure_ascii=False).encode("utf-8"))
            return

        raw_latency = route.get("latency_ms", self.default_latency_ms)
        try:
            latency = 0.0 if isinstance(raw_latency, bool) else float(raw_latency)
        except (TypeError, ValueError):
            latency = 0.0
        if math.isfinite(latency) and 0 < latency <= 10000:
            time.sleep(latency / 1000.0)

        raw_status = route.get("status", 200)
        try:
            status_code = 500 if isinstance(raw_status, bool) else int(raw_status)
        except (TypeError, ValueError):
            status_code = 500
        if not (100 <= status_code <= 599):
            status_code = 500
        payload = route.get("response", {"status": "ok"})

        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self._send_security_headers()
        self.end_headers()
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def log_message(self, format, *args):
        # Silence default stderr logging during automated runs
        pass


def execute_api_mock_server(
    port: int = 8089,
    routes_json: Optional[str] = None,
    latency_ms: int = 0,
    run_daemon: bool = False,
    run_duration_sec: Optional[float] = None,
) -> Dict[str, Any]:
    """Configure and start local HTTP mock server bound safely to 127.0.0.1."""
    if isinstance(port, bool) or not isinstance(port, int) or not (0 <= port <= 65535):
        return {
            "status": "error",
            "host": "127.0.0.1",
            "port": port,
            "error": f"Invalid TCP port {port!r}; must be an integer 0..65535.",
            "running": False,
        }

    if isinstance(latency_ms, bool) or not isinstance(latency_ms, (int, float)) or not math.isfinite(latency_ms) or latency_ms < 0:
        return {
            "status": "error",
            "host": "127.0.0.1",
            "port": int(port),
            "error": "latency_ms must be a non-negative finite number.",
            "running": False,
        }
    if run_duration_sec is not None and (
        isinstance(run_duration_sec, bool)
        or not isinstance(run_duration_sec, (int, float))
        or not math.isfinite(run_duration_sec)
        or run_duration_sec < 0
    ):
        return {
            "status": "error",
            "host": "127.0.0.1",
            "port": int(port),
            "error": "run_duration_sec must be a non-negative finite number.",
            "running": False,
        }

    configured_routes: Dict[str, Any] = {
        "/health": {"status": 200, "response": {"status": "healthy", "service": "mock_api"}},
        "/api/v1/users": {"status": 200, "response": [{"id": 1, "username": "admin"}, {"id": 2, "username": "dev"}]},
    }

    if routes_json is not None:
        if not isinstance(routes_json, str):
            return {
                "status": "error",
                "host": "127.0.0.1",
                "port": int(port),
                "error": "routes_json must be a JSON string or file path.",
                "running": False,
            }
        try:
            stripped_routes = routes_json.strip()
            if not stripped_routes:
                loaded = {}
            elif stripped_routes.startswith("{"):
                loaded = json.loads(routes_json)
            elif os.path.lexists(routes_json) or has_symlink_or_reparse_ancestor(routes_json):
                raw_routes = read_safe_input_bytes(routes_json, field_name="routes_json").decode("utf-8-sig")
                loaded = json.loads(raw_routes)
            else:
                loaded = json.loads(routes_json)
        except (OSError, ValueError) as exc:
            return {
                "status": "error",
                "host": "127.0.0.1",
                "port": int(port),
                "error": sanitize_url_and_ips(f"Invalid routes JSON: {exc}"),
                "running": False,
            }
        if not isinstance(loaded, dict) or not all(isinstance(k, str) and isinstance(v, dict) for k, v in loaded.items()):
            return {
                "status": "error",
                "host": "127.0.0.1",
                "port": int(port),
                "error": "Routes configuration must be a JSON object mapping string paths to route-spec objects.",
                "running": False,
            }
        configured_routes.update(loaded)

    scoped_handler = type(
        "_ScopedMockRequestHandler",
        (MockRequestHandler,),
        {
            "routes": dict(configured_routes),
            "default_latency_ms": max(0, int(latency_ms)),
        },
    )

    server_address = ("127.0.0.1", int(port))
    try:
        httpd = http.server.HTTPServer(server_address, scoped_handler)
    except OSError as err:
        return {
            "status": "bind_error",
            "host": "127.0.0.1",
            "port": int(port),
            "error": sanitize_url_and_ips(f"Failed to bind port {port}: {err}"),
            "running": False,
        }

    bound_port = int(httpd.server_address[1])

    if run_daemon or run_duration_sec is not None:
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()

        if run_duration_sec is not None:
            if run_duration_sec > 0:
                time.sleep(run_duration_sec)
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=1.0)

        return {
            "status": "success",
            "host": "127.0.0.1",
            "port": bound_port,
            "daemon": True,
            "running": run_duration_sec is None,
            "routes_count": len(configured_routes),
            "routes": list(configured_routes.keys()),
        }
    else:
        # One-shot test verification
        httpd.server_close()
        return {
            "status": "success",
            "host": "127.0.0.1",
            "port": bound_port,
            "daemon": False,
            "running": False,
            "routes_count": len(configured_routes),
            "routes": list(configured_routes.keys()),
        }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Lightweight configurable HTTP JSON API mock server for testing."
    )
    parser.add_argument("--port", "-p", type=int, default=8089, help="TCP port to bind")
    parser.add_argument("--routes", "-r", help="Path to JSON routes file or JSON string")
    parser.add_argument("--latency", "-l", type=int, default=0, help="Simulated latency in milliseconds")
    parser.add_argument("--duration", "-d", type=float, help="Run for specified seconds then shut down")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_api_mock_server(
            port=args.port,
            routes_json=args.routes,
            latency_ms=args.latency,
            run_duration_sec=args.duration if args.duration is not None else 0.1,
        )
        if res.get("status") != "success":
            sys.stderr.write(f"Error: {sanitize_url_and_ips(str(res.get('error', 'Mock server failed')))}\n")
            return 1
        print(f"Mock server initialized on http://{res['host']}:{res['port']} with {res['routes_count']} routes")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
