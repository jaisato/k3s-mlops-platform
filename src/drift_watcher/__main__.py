"""Punto de entrada: python -m drift_watcher."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from drift_watcher.scan import capture_drift_alert, scan_workspace
from drift_watcher.store import LocalWorkspace


class KubernetesSubmitter:
    def __init__(self, namespace: str) -> None:
        self.namespace = namespace
        self.host = os.environ.get("KUBERNETES_SERVICE_HOST", "")
        self.port = os.environ.get("KUBERNETES_SERVICE_PORT", "443")
        self.token_path = Path("/var/run/secrets/kubernetes.io/serviceaccount/token")
        self.ca_path = Path("/var/run/secrets/kubernetes.io/serviceaccount/ca.crt")

    def submit(self, manifest: dict) -> str:
        if not self.host or not self.token_path.is_file():
            raise RuntimeError("no hay cuenta de servicio para crear el Job")
        name = manifest["metadata"]["name"]
        url = (
            f"https://{self.host}:{self.port}/apis/batch/v1/namespaces/{self.namespace}/jobs"
        )
        request = urllib.request.Request(
            url,
            data=json.dumps(manifest).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.token_path.read_text(encoding='utf-8')}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        import ssl

        context = ssl.create_default_context(cafile=str(self.ca_path))
        with urllib.request.urlopen(request, context=context, timeout=20) as response:
            if response.status not in (200, 201, 202):
                raise RuntimeError(f"la API de Kubernetes respondio {response.status}")
        return name


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Escanea lotes y pide reentreno si hay drift")
    parser.add_argument("--root", type=Path, default=Path(os.environ.get("WATCH_ROOT", "/data")))
    parser.add_argument("--min-rows", type=int, default=int(os.environ.get("DRIFT_MIN_ROWS", "50")))
    parser.add_argument(
        "--psi-threshold", type=float, default=float(os.environ.get("DRIFT_PSI_THRESHOLD", "0.2"))
    )
    parser.add_argument("--namespace", default=os.environ.get("WATCH_NAMESPACE", "mlops"))
    parser.add_argument(
        "--submit",
        action="store_true",
        default=os.environ.get("KUBERNETES_SUBMIT", "") == "incluster",
    )
    args = parser.parse_args(argv)
    workspace = LocalWorkspace(args.root)
    from drift_watcher.s3sync import client_from_env, sync_landing

    s3_client = client_from_env(os.environ)
    if s3_client is not None:
        sync_landing(
            s3_client,
            bucket=os.environ["S3_BUCKET"],
            prefix=os.environ.get("S3_PREFIX", "landing/"),
            landing=workspace.root / "landing",
        )
    submitter = KubernetesSubmitter(args.namespace) if args.submit else None
    try:
        decisions = scan_workspace(
            workspace,
            submitter=submitter,
            psi_threshold=args.psi_threshold,
            min_rows=args.min_rows,
            namespace=args.namespace,
            churn_image=os.environ.get(
                "CHURN_IMAGE", "ghcr.io/jaisato/mlops-churn-platform:latest"
            ),
            watcher_image=os.environ.get(
                "WATCHER_IMAGE", "ghcr.io/jaisato/k3s-mlops-platform:latest"
            ),
            now=datetime.now(UTC),
        )
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    for decision in decisions:
        if decision.get("drift"):
            capture_drift_alert(decision)
        print(json.dumps({"id": decision.get("id"), "action": decision.get("action")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
