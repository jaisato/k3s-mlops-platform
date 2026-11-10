"""Lectura de nodos y jobs con la cuenta de servicio. Si no hay cuenta, no falla."""

from __future__ import annotations

import json
import os
import ssl
import urllib.request
from pathlib import Path

from status_panel.status import parse_jobs, parse_nodes

_TOKEN = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
_CA = Path("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt")
_NAMESPACE = Path("/var/run/secrets/kubernetes.io/serviceaccount/namespace")


def _get(path: str) -> dict | None:
    host = os.environ.get("KUBERNETES_SERVICE_HOST", "")
    port = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
    if not host or not _TOKEN.is_file() or not _CA.is_file():
        return None
    request = urllib.request.Request(
        f"https://{host}:{port}{path}",
        headers={"Authorization": f"Bearer {_TOKEN.read_text(encoding='utf-8')}"},
    )
    context = ssl.create_default_context(cafile=str(_CA))
    with urllib.request.urlopen(request, context=context, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def live_cluster() -> tuple[list[dict] | None, list[dict] | None]:
    try:
        nodes_payload = _get("/api/v1/nodes")
        namespace = "mlops"
        if _NAMESPACE.is_file():
            namespace = _NAMESPACE.read_text(encoding="utf-8").strip() or namespace
        jobs_payload = _get(f"/apis/batch/v1/namespaces/{namespace}/jobs")
    except Exception:
        return None, None
    if nodes_payload is None and jobs_payload is None:
        return None, None
    nodes = parse_nodes(nodes_payload) if nodes_payload else None
    jobs = parse_jobs(jobs_payload) if jobs_payload else None
    return nodes, jobs
