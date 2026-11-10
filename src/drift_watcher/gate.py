"""Publica en staging solo si la puerta y el kill switch lo permiten."""

from __future__ import annotations

import argparse
import os
import sys
import urllib.request
from pathlib import Path

from drift_watcher.layout import apply_gate


def reload_staging(url: str, token: str, opener=urllib.request.urlopen) -> None:
    request = urllib.request.Request(
        url,
        data=b"{}",
        method="POST",
        headers={"X-Admin-Token": token, "Content-Type": "application/json"},
    )
    with opener(request, timeout=15) as response:
        if getattr(response, "status", 200) >= 300:
            raise RuntimeError(f"reload de staging respondio {response.status}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Puerta de promocion a staging")
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--decisions", type=Path, required=True)
    parser.add_argument("--frozen-file", type=Path, default=None)
    parser.add_argument("--decision-id", required=True)
    parser.add_argument("--min-auc", type=float, default=0.75)
    parser.add_argument("--margin", type=float, default=0.0)
    args = parser.parse_args(argv)
    decision = apply_gate(
        args.candidate,
        args.staging,
        args.decisions,
        decision_id=args.decision_id,
        frozen_file=args.frozen_file,
        min_auc=args.min_auc,
        margin=args.margin,
    )
    print(decision.reason)
    if decision.promote_to_production:
        print("la via automatica no puede promover a produccion", file=sys.stderr)
        return 2
    reload_url = os.environ.get("STAGING_RELOAD_URL", "").strip()
    reload_token = os.environ.get("STAGING_ADMIN_TOKEN", "").strip()
    if decision.promote_to_staging and reload_url and reload_token:
        reload_staging(reload_url, reload_token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
