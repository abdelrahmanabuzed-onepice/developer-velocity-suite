"""Lightweight configurable HTTP JSON API mock server for testing and local integration."""

import argparse
import http.server
import json
import os
import sys
import threading
import time
from typing import Any, Dict, List, Optional


class MockRequestHandler(http.server.BaseHTTPRequestHandler):
    """Dynamic mock HTTP request handler serving predefined JSON routes."""

    routes: Dict[str, Dict[str, Any]] = {}
    default_latency_ms: int = 0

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
            self.end_headers()
            self.wfile.write(json.dumps({"error": "Route not configured", "path": path}).encode("utf-8"))
            return

        latency = route.get("latency_ms", self.default_latency_ms)
        if latency > 0:
            time.sleep(latency / 1000.0)

        status_code = route.get("status", 200)
        payload = route.get("response", {"status": "ok"})

        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode("utf-8"))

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
    """Configure and start local HTTP mock server.

    Args:
        port: TCP port to bind server on.
        routes_json: Path to JSON routes config or raw JSON string.
        latency_ms: Global simulated response latency in milliseconds.
        run_daemon: Run server non-blocking in background daemon thread.
        run_duration_sec: If specified, run for N seconds then shut down cleanly.

    Returns:
        Structured dictionary reporting server state and routes.
    """
    configured_routes: Dict[str, Any] = {
        "/health": {"status": 200, "response": {"status": "healthy", "service": "mock_api"}},
        "/api/v1/users": {"status": 200, "response": [{"id": 1, "username": "admin"}, {"id": 2, "username": "dev"}]},
    }

    if routes_json:
        if os.path.isfile(routes_json):
            with open(routes_json, "r", encoding="utf-8") as f:
                loaded = json.load(f)
        else:
            loaded = json.loads(routes_json)
        configured_routes.update(loaded)

    MockRequestHandler.routes = configured_routes
    MockRequestHandler.default_latency_ms = latency_ms

    server_address = ("127.0.0.1", port)
    try:
        httpd = http.server.HTTPServer(server_address, MockRequestHandler)
    except OSError as err:
        return {
            "status": "bind_error",
            "host": "127.0.0.1",
            "port": port,
            "error": f"Failed to bind port {port}: {err}",
            "running": False,
        }

    if run_daemon or run_duration_sec:
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()

        if run_duration_sec:
            time.sleep(run_duration_sec)
            httpd.shutdown()
            httpd.server_close()

        return {
            "status": "success",
            "host": "127.0.0.1",
            "port": port,
            "daemon": True,
            "running": True if not run_duration_sec else False,
            "routes_count": len(configured_routes),
            "routes": list(configured_routes.keys()),
        }
    else:
        # One-shot test verification
        httpd.server_close()
        return {
            "status": "success",
            "host": "127.0.0.1",
            "port": port,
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
            run_duration_sec=args.duration or 0.1,
        )
        print(f"Mock server initialized on http://{res['host']}:{res['port']} with {res['routes_count']} routes")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
