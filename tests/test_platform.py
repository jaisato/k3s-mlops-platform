import json
from datetime import UTC, datetime
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

import numpy as np
import yaml

from drift_watcher.decide import decide_promotion
from drift_watcher.jobs import prod_mounts, retrain_job
from drift_watcher.layout import apply_gate, directory_fingerprint, seed_candidate
from drift_watcher.metrics import psi_numeric
from drift_watcher.sample import build_rows, write_csv
from drift_watcher.scan import capture_drift_alert, scan_workspace
from drift_watcher.store import LocalWorkspace
from status_panel.__main__ import make_handler
from status_panel.status import build_status, load_cost, parse_jobs, parse_nodes

ROOT = Path(__file__).resolve().parents[1]
WHEN = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)


class Recording:
    def __init__(self) -> None:
        self.jobs: list[dict] = []
        self.alerts: list[dict] = []

    def submit(self, manifest: dict) -> str:
        self.jobs.append(manifest)
        return manifest["metadata"]["name"]

    def emit(self, payload: dict) -> None:
        self.alerts.append(payload)


def workspace_with_reference(tmp_path: Path, rows: list[dict[str, str]]) -> LocalWorkspace:
    workspace = LocalWorkspace(tmp_path)
    write_csv(workspace.reference_path, rows)
    return workspace


def test_identical_batch_does_not_request_retrain(tmp_path: Path) -> None:
    rows = build_rows(80, seed=7, shift=0)
    workspace = workspace_with_reference(tmp_path, rows)
    write_csv(tmp_path / "landing" / "stable.csv", rows)
    recorder = Recording()
    decisions = scan_workspace(
        workspace, submitter=recorder, alerts=recorder, min_rows=50, now=WHEN
    )
    assert decisions[0]["action"] == "none"
    assert decisions[0]["drift"] is False
    assert decisions[0]["promote_to_production"] is False
    assert recorder.jobs == []
    again = scan_workspace(workspace, submitter=recorder, alerts=recorder, min_rows=50, now=WHEN)
    assert again == []


def test_shifted_batch_requests_a_staging_only_job(tmp_path: Path) -> None:
    reference = build_rows(120, seed=3, shift=0)
    shifted = build_rows(120, seed=3, shift=1.5)
    workspace = workspace_with_reference(tmp_path, reference)
    write_csv(tmp_path / "landing" / "shifted.csv", shifted)
    recorder = Recording()
    decisions = scan_workspace(
        workspace, submitter=recorder, alerts=recorder, min_rows=50, now=WHEN
    )
    assert decisions[0]["action"] == "retrain_requested"
    assert decisions[0]["promote_to_production"] is False
    assert len(recorder.jobs) == 1
    assert len(recorder.alerts) == 1
    manifest = recorder.jobs[0]
    mounts = prod_mounts(manifest)
    assert mounts == [
        {
            "container": "seed",
            "name": "models-prod",
            "mountPath": "/prod",
            "readOnly": True,
        }
    ]
    gate = manifest["spec"]["template"]["spec"]["containers"][0]
    assert all(mount["name"] != "models-prod" for mount in gate["volumeMounts"])
    train = manifest["spec"]["template"]["spec"]["initContainers"][1]
    alias = next(item for item in train["env"] if item["name"] == "CHURN_MLFLOW_CHAMPION_ALIAS")
    assert alias["value"] == ""
    assert manifest["metadata"]["labels"]["mlops.platform/promotes"] == "staging-only"


def test_short_batch_is_recorded_and_not_retrained(tmp_path: Path) -> None:
    rows = build_rows(80, seed=1, shift=0)
    workspace = workspace_with_reference(tmp_path, rows)
    write_csv(tmp_path / "landing" / "short.csv", rows[:10])
    recorder = Recording()
    decisions = scan_workspace(
        workspace, submitter=recorder, alerts=recorder, min_rows=50, now=WHEN
    )
    assert decisions[0]["action"] == "insufficient_rows"
    assert recorder.jobs == []


def test_missing_reference_blocks_without_a_job(tmp_path: Path) -> None:
    workspace = LocalWorkspace(tmp_path)
    recorder = Recording()
    decisions = scan_workspace(workspace, submitter=recorder, now=WHEN)
    assert decisions[0]["action"] == "blocked"
    assert recorder.jobs == []


def test_psi_is_low_for_the_same_sample_and_high_after_a_shift() -> None:
    rng = np.random.default_rng(4)
    reference = rng.normal(50, 8, size=400)
    same = reference.copy()
    shifted = reference + 30
    assert psi_numeric(reference, same) < 0.05
    assert psi_numeric(reference, shifted) > 0.2


def test_promotion_never_targets_production() -> None:
    cases = [
        dict(candidate_auc=0.91, champion_auc=0.84, trainer_decision="promoted", frozen=False),
        dict(candidate_auc=0.70, champion_auc=0.84, trainer_decision="promoted", frozen=False),
        dict(candidate_auc=0.91, champion_auc=0.84, trainer_decision="rejected", frozen=False),
        dict(candidate_auc=0.91, champion_auc=0.84, trainer_decision="promoted", frozen=True),
        dict(candidate_auc=0.91, champion_auc=None, trainer_decision="no_champion", frozen=False),
        dict(
            candidate_auc=0.84,
            champion_auc=0.85,
            trainer_decision="promoted",
            frozen=False,
            margin=0.02,
        ),
    ]
    for case in cases:
        decision = decide_promotion(**case)
        assert decision.promote_to_production is False


def test_promotion_accepts_a_better_model_and_rejects_the_rest() -> None:
    accepted = decide_promotion(
        candidate_auc=0.91, champion_auc=0.84, trainer_decision="promoted", frozen=False
    )
    assert accepted.promote_to_staging is True
    worse = decide_promotion(
        candidate_auc=0.80, champion_auc=0.84, trainer_decision="promoted", frozen=False
    )
    assert worse.promote_to_staging is False
    frozen = decide_promotion(
        candidate_auc=0.91, champion_auc=0.84, trainer_decision="promoted", frozen=True
    )
    assert frozen.promote_to_staging is False
    margin = decide_promotion(
        candidate_auc=0.84,
        champion_auc=0.85,
        trainer_decision="promoted",
        frozen=False,
        margin=0.02,
    )
    assert margin.promote_to_staging is True


def _metadata(version: str, auc: float, trainer: str, champion: float | None) -> dict:
    return {
        "model_version": version,
        "trained_at": "2026-11-07T12:00:00+00:00",
        "metrics": {"roc_auc": auc},
        "promotion": {"decision": trainer, "champion_roc_auc": champion},
    }


def _write_model(root: Path, version: str, metadata: dict, body: bytes) -> None:
    directory = root / "versions" / version
    directory.mkdir(parents=True)
    (directory / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    (directory / "model.joblib").write_bytes(body)
    (root / "current").write_text(version + "\n", encoding="utf-8")


def test_seed_does_not_touch_production_and_gate_respects_the_freeze(tmp_path: Path) -> None:
    prod = tmp_path / "prod"
    candidate = tmp_path / "candidate"
    staging = tmp_path / "staging"
    _write_model(prod, "prod-1", _metadata("prod-1", 0.86, "promoted", None), b"prod-weights")
    before = directory_fingerprint(prod)
    assert seed_candidate(prod, candidate) == "prod-1"
    assert directory_fingerprint(prod) == before
    assert (candidate / "current").read_text(encoding="utf-8").strip() == "prod-1"

    challenger = _metadata("cand-2", 0.93, "promoted", 0.86)
    challenger["trained_at"] = "2026-11-07T13:00:00+00:00"
    directory = candidate / "versions" / "cand-2"
    directory.mkdir()
    (directory / "metadata.json").write_text(json.dumps(challenger), encoding="utf-8")
    (directory / "model.joblib").write_bytes(b"new-weights")
    (candidate / "current").write_text("cand-2\n", encoding="utf-8")

    frozen = tmp_path / "promotion_frozen"
    frozen.write_text("true\n", encoding="utf-8")
    held = apply_gate(
        candidate, staging, tmp_path / "decisions", decision_id="freeze-1", frozen_file=frozen
    )
    assert held.promote_to_staging is False
    assert held.promote_to_production is False
    assert not (staging / "current").exists()
    assert directory_fingerprint(prod) == before

    frozen.write_text("false\n", encoding="utf-8")
    published = apply_gate(
        candidate, staging, tmp_path / "decisions", decision_id="open-1", frozen_file=frozen
    )
    assert published.promote_to_staging is True
    assert published.promote_to_production is False
    assert (staging / "current").read_text(encoding="utf-8").strip() == "cand-2"
    assert (staging / "versions" / "cand-2" / "model.joblib").read_bytes() == b"new-weights"
    assert directory_fingerprint(prod) == before
    assert (prod / "current").read_text(encoding="utf-8").strip() == "prod-1"


def test_rejected_trainer_does_not_publish_even_with_a_high_auc(tmp_path: Path) -> None:
    candidate = tmp_path / "candidate"
    _write_model(
        candidate, "old", _metadata("old", 0.9, "promoted", None), b"old"
    )
    directory = candidate / "versions" / "new"
    directory.mkdir()
    metadata = _metadata("new", 0.95, "rejected", 0.9)
    metadata["trained_at"] = "2026-11-07T13:00:00+00:00"
    (directory / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    (directory / "model.joblib").write_bytes(b"new")
    staging = tmp_path / "staging"
    decision = apply_gate(candidate, staging, tmp_path / "decisions", decision_id="rej-1")
    assert decision.promote_to_staging is False
    assert not (staging / "current").exists()


def test_capture_without_dsn_is_a_noop(monkeypatch) -> None:
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert capture_drift_alert({"decision_id": "x", "reason": "y"}) is False


def test_panel_reads_decisions_and_hides_nothing_sensitive(tmp_path: Path) -> None:
    root = tmp_path / "data"
    decisions = root / "decisions"
    decisions.mkdir(parents=True)
    (decisions / "a.json").write_text(
        json.dumps(
            {"kind": "drift", "action": "retrain_requested", "reason": "PSI monthly_charges"}
        ),
        encoding="utf-8",
    )
    (root / "models-prod").mkdir()
    (root / "models-prod" / "current").write_text("prod-1\n", encoding="utf-8")
    (root / "models-staging").mkdir()
    (root / "cluster.json").write_text(
        json.dumps(
            {
                "nodes": {
                    "items": [
                        {
                            "metadata": {"name": "server"},
                            "status": {"conditions": [{"type": "Ready", "status": "True"}]},
                        },
                        {
                            "metadata": {"name": "agent"},
                            "status": {"conditions": [{"type": "Ready", "status": "False"}]},
                        },
                    ]
                },
                "jobs": {
                    "items": [
                        {
                            "metadata": {
                                "name": "retrain-1",
                                "creationTimestamp": "2026-11-07T12:00:00Z",
                            },
                            "status": {"succeeded": 1},
                        }
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    from status_panel.__main__ import make_status

    status = make_status(root, ROOT / "src" / "status_panel" / "cost.json")
    assert status["prod_version"] == "prod-1"
    assert status["staging_version"] is None
    assert status["nodes"][0]["ready"] is True
    assert status["nodes"][1]["ready"] is False
    assert status["jobs"][0]["state"] == "succeeded"
    assert status["cost"]["within_ceiling"] is True
    assert status["cost"]["monthly_estimate"] <= 15
    blob = json.dumps(status)
    assert "BEGIN PRIVATE" not in blob
    assert "token" not in blob.lower()

    server = __import__("http.server", fromlist=["ThreadingHTTPServer"]).ThreadingHTTPServer(
        ("127.0.0.1", 0), make_handler(root, ROOT / "src" / "status_panel" / "cost.json")
    )
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        connection = HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        connection.request("GET", "/")
        response = connection.getresponse()
        page = response.read().decode("utf-8")
        assert response.status == 200
        assert "prod-1" in page
        assert "11.5" in page
        connection.request("GET", "/api/status")
        body = json.loads(connection.getresponse().read().decode("utf-8"))
        assert body["latest_drift"]["action"] == "retrain_requested"
        connection.request("GET", "/health")
        assert connection.getresponse().read() == b"ok\n"
    finally:
        server.shutdown()


def test_node_and_job_parsers_and_status_without_cluster() -> None:
    nodes = parse_nodes(
        {
            "items": [
                {
                    "metadata": {"name": "a"},
                    "status": {"conditions": [{"type": "Ready", "status": "True"}]},
                }
            ]
        }
    )
    jobs = parse_jobs(
        {"items": [{"metadata": {"name": "job"}, "status": {"failed": 1}}]}
    )
    cost = load_cost(ROOT / "src" / "status_panel" / "cost.json")
    status = build_status(
        decisions=[],
        nodes=None,
        jobs=jobs,
        prod_version=None,
        staging_version=None,
        cost=cost,
    )
    assert nodes[0]["ready"] is True
    assert jobs[0]["state"] == "failed"
    assert status["nodes_source"] == "unavailable"


def test_checked_in_manifests_only_let_the_prod_api_and_bootstrap_write_prod() -> None:
    allowed = {
        ROOT / "platform" / "jobs" / "bootstrap-prod.yaml",
        ROOT / "platform" / "base" / "churn-prod.yaml",
    }
    seen_prod_api = False
    for path in (ROOT / "platform").rglob("*.yaml"):
        for document in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            if not isinstance(document, dict):
                continue
            pod = document.get("spec", {})
            template = pod.get("template") if isinstance(pod, dict) else None
            if isinstance(template, dict):
                pod = template.get("spec", {})
            elif document.get("kind") != "Pod":
                continue
            containers = list(pod.get("containers") or []) + list(pod.get("initContainers") or [])
            for container in containers:
                for mount in container.get("volumeMounts") or []:
                    if mount.get("name") != "models-prod":
                        continue
                    if path == ROOT / "platform" / "base" / "churn-prod.yaml":
                        seen_prod_api = True
                    if path in allowed:
                        continue
                    assert mount.get("readOnly") is True, path
    assert seen_prod_api, "la API de produccion tiene que montar su volumen"


def test_terraform_stays_inside_the_cost_envelope() -> None:
    terraform = "\n".join(
        path.read_text(encoding="utf-8") for path in (ROOT / "infra" / "terraform").glob("*.tf")
    )
    assert "hcloud_load_balancer" not in terraform
    assert 'default     = "cax11"' in terraform
    variables = (ROOT / "infra" / "terraform" / "variables.tf").read_text(encoding="utf-8")
    assert "agent_count" in variables
    assert "0.0.0.0/0" not in variables.split("admin_cidrs", 1)[-1][:500] or "rechaz" in variables
    cost = load_cost(ROOT / "src" / "status_panel" / "cost.json")
    assert cost["monthly_estimate"] <= cost["ceiling"]


def test_retrain_job_rejects_path_traversal() -> None:
    try:
        retrain_job(
            decision_id="abc",
            batch_file="../secret.csv",
            churn_image="churn",
            watcher_image="watcher",
        )
    except ValueError:
        return
    raise AssertionError("el nombre del lote tendria que rechazarse")
