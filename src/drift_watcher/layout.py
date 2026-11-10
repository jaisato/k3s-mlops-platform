"""Copia de artefactos entre volúmenes. Producción solo se lee."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from drift_watcher.decide import PromotionDecision, decide_promotion
from drift_watcher.jobs import assert_version_name


def _read_current(model_dir: Path) -> str | None:
    pointer = model_dir / "current"
    if not pointer.is_file():
        return None
    text = pointer.read_text(encoding="utf-8").strip()
    return text or None


def list_versions(model_dir: Path) -> list[tuple[str, dict]]:
    root = model_dir / "versions"
    if not root.is_dir():
        return []
    found = []
    for path in sorted(root.iterdir()):
        metadata_path = path / "metadata.json"
        if path.is_dir() and metadata_path.is_file():
            found.append((path.name, json.loads(metadata_path.read_text(encoding="utf-8"))))
    return found


def newest_version(model_dir: Path) -> tuple[str, dict] | None:
    versions = list_versions(model_dir)
    if not versions:
        return None
    current = _read_current(model_dir)

    def sort_key(item: tuple[str, dict]) -> tuple[str, int, str]:
        version, metadata = item
        trained = str(metadata.get("trained_at") or "")
        # A igual fecha gana el puntero current: es la version que el trainer publico.
        preferred = 1 if version == current else 0
        return (trained, preferred, version)

    return max(versions, key=sort_key)


def directory_fingerprint(root: Path) -> str:
    if not root.exists():
        return ""
    parts = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        parts.append(f"{relative}:{path.read_bytes().hex()}")
    return "|".join(parts)


def publish_version(source_root: Path, dest_root: Path, version: str) -> None:
    version = assert_version_name(version)
    source = source_root / "versions" / version
    if not source.is_dir():
        raise FileNotFoundError(source)
    destination = dest_root / "versions" / version
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination)
    temporary = dest_root / "current.tmp"
    temporary.write_text(version + "\n", encoding="utf-8")
    os.replace(temporary, dest_root / "current")


def seed_candidate(prod: Path, candidate: Path) -> str | None:
    """Copia el puntero de producción al volumen de trabajo. No escribe en prod."""

    before = directory_fingerprint(prod)
    version = _read_current(prod)
    if version is None:
        return None
    publish_version(prod, candidate, version)
    if directory_fingerprint(prod) != before:
        raise RuntimeError("la semilla ha modificado el volumen de produccion")
    return version


def frozen_from_file(path: Path | None) -> bool:
    if path is None or not path.is_file():
        return False
    return path.read_text(encoding="utf-8").strip().lower() in {"1", "true", "yes", "frozen"}


def _auc(metadata: dict, *keys: str) -> float | None:
    cursor = metadata
    for key in keys:
        if not isinstance(cursor, dict) or key not in cursor:
            return None
        cursor = cursor[key]
    if cursor is None:
        return None
    return float(cursor)


def apply_gate(
    candidate: Path,
    staging: Path,
    decisions: Path,
    *,
    decision_id: str,
    frozen_file: Path | None = None,
    min_auc: float = 0.75,
    margin: float = 0.0,
) -> PromotionDecision:
    decisions.mkdir(parents=True, exist_ok=True)
    selected = newest_version(candidate)
    if selected is None:
        decision = decide_promotion(
            candidate_auc=None,
            champion_auc=None,
            trainer_decision=None,
            frozen=frozen_from_file(frozen_file),
            min_auc=min_auc,
            margin=margin,
        )
    else:
        version, metadata = selected
        promotion = metadata.get("promotion") or {}
        decision = decide_promotion(
            candidate_auc=_auc(metadata, "metrics", "roc_auc"),
            champion_auc=_auc(metadata, "promotion", "champion_roc_auc"),
            trainer_decision=promotion.get("decision"),
            frozen=frozen_from_file(frozen_file),
            min_auc=min_auc,
            margin=margin,
        )
        if decision.promote_to_staging:
            publish_version(candidate, staging, version)
    payload = {
        "kind": "promotion",
        "id": decision_id,
        "actor": "promotion-gate",
        **decision.as_dict(),
    }
    target = decisions / f"{decision_id}-promotion.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(target)
    return decision
