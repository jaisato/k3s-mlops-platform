"""Agrega decisiones locales y, si existe, la API de solo lectura de Kubernetes."""

from __future__ import annotations

import json
from pathlib import Path


def load_cost(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    total = round(sum(float(line["eur"]) for line in payload["lines"]), 2)
    payload["monthly_estimate"] = total
    payload["within_ceiling"] = total <= float(payload["ceiling"])
    return payload


def load_decisions(root: Path) -> list[dict]:
    directory = root / "decisions"
    if not directory.is_dir():
        return []
    found = []
    for path in sorted(directory.glob("*.json")):
        try:
            found.append(json.loads(path.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    return found


def current_version(model_dir: Path) -> str | None:
    pointer = model_dir / "current"
    if not pointer.is_file():
        return None
    text = pointer.read_text(encoding="utf-8").strip()
    return text or None


def parse_nodes(payload: dict) -> list[dict]:
    nodes = []
    for item in payload.get("items", []):
        conditions = item.get("status", {}).get("conditions", [])
        ready = any(
            condition.get("type") == "Ready" and condition.get("status") == "True"
            for condition in conditions
        )
        nodes.append({"name": item.get("metadata", {}).get("name", ""), "ready": ready})
    return nodes


def parse_jobs(payload: dict) -> list[dict]:
    jobs = []
    for item in payload.get("items", []):
        metadata = item.get("metadata", {})
        status = item.get("status", {})
        if status.get("succeeded"):
            state = "succeeded"
        elif status.get("failed"):
            state = "failed"
        else:
            state = "running"
        jobs.append(
            {
                "name": metadata.get("name", ""),
                "state": state,
                "created": metadata.get("creationTimestamp", ""),
            }
        )
    return jobs


def build_status(
    *,
    decisions: list[dict],
    nodes: list[dict] | None,
    jobs: list[dict] | None,
    prod_version: str | None,
    staging_version: str | None,
    cost: dict,
) -> dict:
    drift = [item for item in decisions if item.get("kind") == "drift"]
    promotions = [item for item in decisions if item.get("kind") == "promotion"]
    return {
        "nodes": nodes if nodes is not None else [],
        "nodes_source": "kubernetes" if nodes is not None else "unavailable",
        "jobs": (jobs or [])[-10:],
        "latest_drift": drift[-1] if drift else None,
        "latest_promotion": promotions[-1] if promotions else None,
        "decisions": decisions[-20:],
        "prod_version": prod_version,
        "staging_version": staging_version,
        "cost": cost,
    }
