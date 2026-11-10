"""Manifiesto del Job de reentreno.

El volumen de producción se monta solo en el init de semilla y solo como
lectura. El contenedor que publica no lo monta. El alias champion de MLflow
va vacío: quien asigna staging es la puerta de esta plataforma, no el trainer.
"""

from __future__ import annotations

import re

_VERSION_NAME = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
PROD_VOLUME = "models-prod"


def assert_version_name(version: str) -> str:
    if not _VERSION_NAME.fullmatch(version):
        raise ValueError(f"nombre de version no permitido: {version!r}")
    return version


def job_name(decision_id: str) -> str:
    cleaned = re.sub(r"[^a-z0-9-]", "-", decision_id.lower())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-")
    name = f"retrain-{cleaned}" if cleaned else "retrain"
    return name[:63].strip("-")


def retrain_job(
    *,
    decision_id: str,
    batch_file: str,
    churn_image: str,
    watcher_image: str,
    namespace: str = "mlops",
    min_auc: float = 0.75,
    margin: float = 0.0,
) -> dict:
    if "/" in batch_file or batch_file.startswith("."):
        raise ValueError(f"nombre de lote no permitido: {batch_file!r}")
    name = job_name(decision_id)
    train_env = [
        {"name": "CHURN_MLFLOW_TRACKING_URI", "value": "http://mlflow.mlops.svc:5000"},
        {"name": "CHURN_MLFLOW_CHAMPION_ALIAS", "value": ""},
        {"name": "CHURN_MIN_ROC_AUC", "value": str(min_auc)},
        {"name": "CHURN_PROMOTION_MARGIN", "value": str(margin)},
        {"name": "CHURN_MODEL_DIR", "value": "/candidate"},
    ]
    return {
        "apiVersion": "batch/v1",
        "kind": "Job",
        "metadata": {
            "name": name,
            "namespace": namespace,
            "labels": {
                "app.kubernetes.io/name": "retrain",
                "app.kubernetes.io/part-of": "k3s-mlops-platform",
                "mlops.platform/decision-id": decision_id[:63],
                "mlops.platform/promotes": "staging-only",
            },
        },
        "spec": {
            "backoffLimit": 1,
            "ttlSecondsAfterFinished": 86400,
            "template": {
                "metadata": {"labels": {"app.kubernetes.io/name": "retrain"}},
                "spec": {
                    "restartPolicy": "Never",
                    "initContainers": [
                        {
                            "name": "seed",
                            "image": watcher_image,
                            "command": [
                                "python",
                                "-m",
                                "drift_watcher.seed",
                                "--prod",
                                "/prod",
                                "--candidate",
                                "/candidate",
                            ],
                            "volumeMounts": [
                                {"name": PROD_VOLUME, "mountPath": "/prod", "readOnly": True},
                                {"name": "models-candidate", "mountPath": "/candidate"},
                            ],
                        },
                        {
                            "name": "train",
                            "image": churn_image,
                            "command": [
                                "python",
                                "-m",
                                "churn.training.train",
                                "--data",
                                f"/batch/{batch_file}",
                                "--model-dir",
                                "/candidate",
                            ],
                            "env": train_env,
                            "volumeMounts": [
                                {
                                    "name": "platform-data",
                                    "mountPath": "/batch",
                                    "subPath": "batches",
                                    "readOnly": True,
                                },
                                {"name": "models-candidate", "mountPath": "/candidate"},
                            ],
                        },
                    ],
                    "containers": [
                        {
                            "name": "gate",
                            "image": watcher_image,
                            "env": [
                                {
                                    "name": "STAGING_RELOAD_URL",
                                    "value": "http://churn-staging.mlops.svc:8000/model/reload",
                                },
                                {
                                    "name": "STAGING_ADMIN_TOKEN",
                                    "valueFrom": {
                                        "secretKeyRef": {"name": "churn-admin", "key": "token"}
                                    },
                                },
                            ],
                            "command": [
                                "python",
                                "-m",
                                "drift_watcher.gate",
                                "--candidate",
                                "/candidate",
                                "--staging",
                                "/staging",
                                "--decisions",
                                "/decisions",
                                "--frozen-file",
                                "/config/promotion_frozen",
                                "--decision-id",
                                decision_id,
                            ],
                            "volumeMounts": [
                                {
                                    "name": "models-candidate",
                                    "mountPath": "/candidate",
                                    "readOnly": True,
                                },
                                {"name": "models-staging", "mountPath": "/staging"},
                                {
                                    "name": "platform-data",
                                    "mountPath": "/decisions",
                                    "subPath": "decisions",
                                },
                                {"name": "gate-config", "mountPath": "/config", "readOnly": True},
                            ],
                        }
                    ],
                    "volumes": [
                        {"name": PROD_VOLUME, "persistentVolumeClaim": {"claimName": PROD_VOLUME}},
                        {
                            "name": "models-candidate",
                            "persistentVolumeClaim": {"claimName": "models-candidate"},
                        },
                        {
                            "name": "models-staging",
                            "persistentVolumeClaim": {"claimName": "models-staging"},
                        },
                        {
                            "name": "platform-data",
                            "persistentVolumeClaim": {"claimName": "platform-data"},
                        },
                        {"name": "gate-config", "configMap": {"name": "promotion-gate"}},
                    ],
                },
            },
        },
    }


def prod_mounts(manifest: dict) -> list[dict]:
    pod = manifest["spec"]["template"]["spec"]
    containers = list(pod.get("initContainers", [])) + list(pod.get("containers", []))
    found = []
    for container in containers:
        for mount in container.get("volumeMounts", []):
            if mount.get("name") == PROD_VOLUME:
                found.append({"container": container["name"], **mount})
    return found
