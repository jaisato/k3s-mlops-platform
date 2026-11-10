"""Lectura de lotes y de la referencia. Los tests usan el directorio local."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from drift_watcher.metrics import CATEGORICAL_FEATURES, NUMERIC_FEATURES


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def read_table(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    if path.suffix.lower() == ".csv":
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise ValueError(f"{path} no tiene cabecera")
            return list(reader.fieldnames), list(reader)
    if path.suffix.lower() == ".parquet":
        try:
            import pyarrow.parquet as pq
        except ImportError as exc:
            raise RuntimeError("leer parquet requiere pyarrow") from exc
        table = pq.read_table(path)
        rows = []
        for row in table.to_pylist():
            rows.append({key: "" if value is None else str(value) for key, value in row.items()})
        return list(table.column_names), rows
    raise ValueError(f"formato no soportado: {path.name}")


def column_values(rows: list[dict[str, str]], column: str, *, numeric: bool) -> list:
    values: list = []
    for row in rows:
        raw = row.get(column, "")
        if raw is None or raw == "":
            continue
        values.append(float(raw) if numeric else str(raw))
    return values


def feature_columns(headers: list[str]) -> tuple[list[str], list[str]]:
    numeric = [name for name in NUMERIC_FEATURES if name in headers]
    categorical = [name for name in CATEGORICAL_FEATURES if name in headers]
    return numeric, categorical


class LocalWorkspace:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        for name in ("landing", "reference", "decisions", "batches"):
            (self.root / name).mkdir(parents=True, exist_ok=True)

    @property
    def reference_path(self) -> Path:
        return self.root / "reference" / "champion.csv"

    @property
    def ledger_path(self) -> Path:
        return self.root / "decisions" / "ledger.txt"

    def seen(self) -> set[str]:
        if not self.ledger_path.is_file():
            return set()
        return {
            line.strip()
            for line in self.ledger_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }

    def mark_seen(self, digest: str) -> None:
        with self.ledger_path.open("a", encoding="utf-8") as handle:
            handle.write(digest + "\n")

    def new_batches(self) -> list[Path]:
        seen = self.seen()
        found = []
        for path in sorted(self.root.joinpath("landing").iterdir()):
            if not path.is_file() or path.suffix.lower() not in {".csv", ".parquet"}:
                continue
            digest = sha256_bytes(path.read_bytes())
            if digest not in seen:
                found.append(path)
        return found

    def write_decision(self, decision_id: str, payload: dict) -> Path:
        target = self.root / "decisions" / f"{decision_id}.json"
        temporary = target.with_suffix(".json.tmp")
        temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(target)
        return target

    def materialize_batch(self, decision_id: str, source: Path) -> Path:
        target = self.root / "batches" / f"{decision_id}{source.suffix.lower()}"
        target.write_bytes(source.read_bytes())
        return target
