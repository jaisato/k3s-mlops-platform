"""Lotes sintéticos de churn. No hay datos personales."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np

from drift_watcher.metrics import CATEGORICAL_FEATURES, NUMERIC_FEATURES

CONTRACTS = ("mensual", "anual", "bianual")
PAYMENTS = ("domiciliacion", "tarjeta", "transferencia")
HEADER = (*NUMERIC_FEATURES, *CATEGORICAL_FEATURES, "churn")


def build_rows(rows: int, *, seed: int, shift: float) -> list[dict[str, str]]:
    rng = np.random.default_rng(seed)
    tenure = rng.integers(1, 48, size=rows)
    monthly = rng.normal(55, 12, size=rows) + shift * 35
    tickets = np.clip(rng.poisson(1.2, size=rows) + int(round(shift * 4)), 0, None)
    products = rng.integers(1, 4, size=rows)
    fiber = rng.integers(0, 2, size=rows)
    total = np.maximum(monthly, 1) * tenure
    if shift >= 1:
        contracts = rng.choice(["mensual", "mensual", "anual"], size=rows)
    else:
        contracts = rng.choice(list(CONTRACTS), size=rows, p=[0.45, 0.40, 0.15])
    payments = rng.choice(list(PAYMENTS), size=rows)
    churn = (monthly + tickets * 8 > 90).astype(int)
    built = []
    for index in range(rows):
        built.append(
            {
                "tenure_months": str(int(tenure[index])),
                "monthly_charges": f"{float(monthly[index]):.2f}",
                "total_charges": f"{float(total[index]):.2f}",
                "num_products": str(int(products[index])),
                "support_tickets_90d": str(int(tickets[index])),
                "is_fiber": str(int(fiber[index])),
                "contract_type": str(contracts[index]),
                "payment_method": str(payments[index]),
                "churn": str(int(churn[index])),
            }
        )
    return built


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(HEADER))
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Escribe un lote sintetico de churn")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rows", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--shift", type=float, default=0.0)
    args = parser.parse_args(argv)
    write_csv(args.out, build_rows(args.rows, seed=args.seed, shift=args.shift))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
