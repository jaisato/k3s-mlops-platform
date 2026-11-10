"""Recorre los lotes nuevos, mide el drift y pide un Job si hace falta."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import numpy as np

from drift_watcher.decide import DriftDecision, FeatureDrift, decide_drift
from drift_watcher.jobs import retrain_job
from drift_watcher.metrics import ks_statistic, psi_categorical, psi_numeric
from drift_watcher.store import (
    LocalWorkspace,
    column_values,
    feature_columns,
    read_table,
    sha256_bytes,
)


class JobSubmitter(Protocol):
    def submit(self, manifest: dict) -> str: ...


class AlertSink(Protocol):
    def emit(self, payload: dict) -> None: ...


class NullSubmitter:
    def submit(self, manifest: dict) -> str:
        return str(manifest["metadata"]["name"])


class NullAlert:
    def emit(self, payload: dict) -> None:
        return None


def _decision_id(digest: str, now: datetime) -> str:
    stamp = now.astimezone(UTC).strftime("%Y%m%dt%H%M%Sz")
    return f"{stamp}-{digest[:12]}"


def compare_batch(
    reference_path: Path,
    batch_path: Path,
    *,
    psi_threshold: float,
    min_rows: int,
) -> DriftDecision:
    ref_headers, reference_rows = read_table(reference_path)
    batch_headers, batch_rows = read_table(batch_path)
    shared = sorted(set(ref_headers) & set(batch_headers))
    numeric, categorical = feature_columns(shared)
    features: list[FeatureDrift] = []
    for name in numeric:
        reference = np.asarray(column_values(reference_rows, name, numeric=True), dtype=float)
        current = np.asarray(column_values(batch_rows, name, numeric=True), dtype=float)
        psi = psi_numeric(reference, current)
        features.append(
            FeatureDrift(
                name=name,
                kind="numeric",
                psi=psi,
                ks=ks_statistic(reference, current),
                drift=psi > psi_threshold,
            )
        )
    for name in categorical:
        reference = column_values(reference_rows, name, numeric=False)
        current = column_values(batch_rows, name, numeric=False)
        psi = psi_categorical([str(item) for item in reference], [str(item) for item in current])
        features.append(
            FeatureDrift(name=name, kind="categorical", psi=psi, ks=None, drift=psi > psi_threshold)
        )
    return decide_drift(
        features, rows=len(batch_rows), min_rows=min_rows, psi_threshold=psi_threshold
    )


def scan_workspace(
    workspace: LocalWorkspace,
    *,
    submitter: JobSubmitter | None = None,
    alerts: AlertSink | None = None,
    psi_threshold: float = 0.2,
    min_rows: int = 50,
    churn_image: str = "ghcr.io/jaisato/mlops-churn-platform:latest",
    watcher_image: str = "ghcr.io/jaisato/k3s-mlops-platform:latest",
    namespace: str = "mlops",
    now: datetime | None = None,
) -> list[dict]:
    submitter = submitter or NullSubmitter()
    alerts = alerts or NullAlert()
    moment = now or datetime.now(UTC)
    if not workspace.reference_path.is_file():
        payload = {
            "kind": "drift",
            "actor": "drift-watcher",
            "created_at": moment.isoformat(),
            "drift": False,
            "action": "blocked",
            "reason": "falta reference/champion.csv",
            "promote_to_production": False,
        }
        workspace.write_decision("missing-reference", payload)
        return [payload]

    written: list[dict] = []
    for batch in workspace.new_batches():
        raw = batch.read_bytes()
        digest = sha256_bytes(raw)
        decision_id = _decision_id(digest, moment)
        comparison = compare_batch(
            workspace.reference_path,
            batch,
            psi_threshold=psi_threshold,
            min_rows=min_rows,
        )
        action = "none"
        job_name = None
        if comparison.drift:
            materialized = workspace.materialize_batch(decision_id, batch)
            manifest = retrain_job(
                decision_id=decision_id,
                batch_file=materialized.name,
                churn_image=churn_image,
                watcher_image=watcher_image,
                namespace=namespace,
            )
            job_name = submitter.submit(manifest)
            action = "retrain_requested"
            alerts.emit(
                {
                    "decision_id": decision_id,
                    "batch": batch.name,
                    "reason": comparison.reason,
                    "job": job_name,
                }
            )
        elif comparison.rows < min_rows:
            action = "insufficient_rows"
        payload = {
            "kind": "drift",
            "id": decision_id,
            "actor": "drift-watcher",
            "created_at": moment.isoformat(),
            "batch_key": batch.name,
            "batch_sha256": digest,
            "psi_threshold": psi_threshold,
            "action": action,
            "job": job_name,
            "promote_to_production": False,
            **comparison.as_dict(),
        }
        workspace.write_decision(decision_id, payload)
        workspace.mark_seen(digest)
        written.append(payload)
    return written


def capture_drift_alert(payload: dict) -> bool:
    """Avisa a GlitchTip si hay DSN. Sin DSN o sin sentry-sdk no hace nada."""

    dsn = os.environ.get("SENTRY_DSN", "").strip()
    if not dsn:
        return False
    try:
        import sentry_sdk
    except ImportError:
        return False
    sentry_sdk.init(dsn=dsn, traces_sample_rate=0.0, send_default_pii=False)
    sentry_sdk.capture_message(
        f"drift {payload.get('decision_id')} {payload.get('reason')}",
        level="warning",
    )
    return True
