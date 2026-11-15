import json
from pathlib import Path

import pytest

from drift_watcher.decide import decide_promotion
from drift_watcher.layout import apply_gate, directory_fingerprint


@pytest.mark.parametrize("field", ["candidate_auc", "champion_auc", "min_auc", "margin"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_metrics_and_thresholds_never_promote(field: str, value: float) -> None:
    inputs = dict(candidate_auc=0.9, champion_auc=0.8, min_auc=0.75, margin=0.0)
    inputs[field] = value
    result = decide_promotion(**inputs, trainer_decision="promoted", frozen=False)
    assert result.promote_to_staging is False
    assert result.promote_to_production is False
    json.dumps(result.as_dict(), allow_nan=False)


@pytest.mark.parametrize("field", ["candidate_auc", "champion_auc", "min_auc"])
@pytest.mark.parametrize("value", [-0.1, 1.1])
def test_auc_values_outside_probability_range_are_rejected(field: str, value: float) -> None:
    inputs = dict(candidate_auc=0.9, champion_auc=0.8, min_auc=0.75, margin=0.0)
    inputs[field] = value
    result = decide_promotion(**inputs, trainer_decision="promoted", frozen=False)
    assert result.promote_to_staging is False


@pytest.mark.parametrize("auc", [0.0, 1.0])
def test_finite_boundary_metrics_remain_valid(auc: float) -> None:
    result = decide_promotion(
        candidate_auc=auc,
        champion_auc=None,
        min_auc=auc,
        trainer_decision="no_champion",
        frozen=False,
    )
    assert result.promote_to_staging is True
    assert result.promote_to_production is False


@pytest.mark.parametrize("field", ["candidate", "champion"])
def test_invalid_metadata_preserves_staging_and_records_a_json_rejection(
    tmp_path: Path, field: str
) -> None:
    candidate = tmp_path / "candidate"
    version = candidate / "versions" / "new"
    version.mkdir(parents=True)
    metadata = {
        "trained_at": "2026-11-15T12:00:00Z",
        "metrics": {"roc_auc": "NaN" if field == "candidate" else 0.9},
        "promotion": {
            "decision": "promoted",
            "champion_roc_auc": "NaN" if field == "champion" else 0.8,
        },
    }
    (version / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    (version / "model.joblib").write_bytes(b"candidate weights")
    (candidate / "current").write_text("new\n", encoding="utf-8")
    staging = tmp_path / "staging"
    previous = staging / "versions" / "previous"
    previous.mkdir(parents=True)
    (previous / "model.joblib").write_bytes(b"previous weights")
    (staging / "current").write_text("previous\n", encoding="utf-8")
    before = directory_fingerprint(staging)

    result = apply_gate(candidate, staging, tmp_path / "decisions", decision_id="invalid")

    assert result.promote_to_staging is False
    assert directory_fingerprint(staging) == before
    payload = json.loads((tmp_path / "decisions" / "invalid-promotion.json").read_text())
    assert payload["promote_to_staging"] is False
    assert payload["promote_to_production"] is False
    assert payload[field + "_auc"] is None
    json.dumps(payload, allow_nan=False)
