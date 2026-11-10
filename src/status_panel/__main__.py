"""Sirve el panel. python -m status_panel"""

from __future__ import annotations

import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from status_panel.kube import live_cluster
from status_panel.page import dumps, render
from status_panel.status import (
    build_status,
    current_version,
    load_cost,
    load_decisions,
    parse_jobs,
    parse_nodes,
)

PACKAGE_COST = Path(__file__).with_name("cost.json")


def read_cluster_snapshot(root: Path) -> tuple[list[dict] | None, list[dict] | None]:
    """Lee un volcado opcional. No llama a la API si el fichero no está."""

    path = root / "cluster.json"
    if not path.is_file():
        return None, None
    payload = json.loads(path.read_text(encoding="utf-8"))
    nodes = parse_nodes(payload.get("nodes", {})) if "nodes" in payload else None
    jobs = parse_jobs(payload.get("jobs", {})) if "jobs" in payload else None
    return nodes, jobs


def make_status(root: Path, cost_path: Path) -> dict:
    nodes, jobs = live_cluster()
    if nodes is None and jobs is None:
        nodes, jobs = read_cluster_snapshot(root)
    return build_status(
        decisions=load_decisions(root),
        nodes=nodes,
        jobs=jobs,
        prod_version=current_version(root / "models-prod"),
        staging_version=current_version(root / "models-staging"),
        cost=load_cost(cost_path),
    )


def make_handler(root: Path, cost_path: Path):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            status = make_status(root, cost_path)
            if self.path.startswith("/health"):
                body = b"ok\n"
                content_type = "text/plain; charset=utf-8"
            elif self.path.startswith("/api/status"):
                body = (dumps(status) + "\n").encode("utf-8")
                content_type = "application/json; charset=utf-8"
            elif self.path in ("/", "/index.html"):
                body = render(status).encode("utf-8")
                content_type = "text/html; charset=utf-8"
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt: str, *args) -> None:
            return

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Panel de estado de la plataforma")
    parser.add_argument("--root", type=Path, default=Path(os.environ.get("PANEL_ROOT", "/data")))
    cost_default = Path(os.environ.get("COST_FILE", PACKAGE_COST))
    parser.add_argument("--cost", type=Path, default=cost_default)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PANEL_PORT", "8080")))
    args = parser.parse_args(argv)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(args.root, args.cost))
    print(f"panel en http://{args.host}:{args.port}")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
