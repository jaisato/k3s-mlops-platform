"""Falla si el coste estimado pasa de 15 EUR o si Terraform pide un balanceador."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    cost = json.loads((ROOT / "src" / "status_panel" / "cost.json").read_text(encoding="utf-8"))
    total = round(sum(float(line["eur"]) for line in cost["lines"]), 2)
    ceiling = float(cost["ceiling"])
    terraform_dir = ROOT / "infra" / "terraform"
    terraform = "\n".join(path.read_text(encoding="utf-8") for path in terraform_dir.glob("*.tf"))
    errors = []
    if total > ceiling:
        errors.append(f"coste {total} por encima de {ceiling}")
    if "hcloud_load_balancer" in terraform:
        errors.append("hay un balanceador de Hetzner de pago")
    if 'default     = "cax11"' not in terraform and 'default = "cax11"' not in terraform:
        errors.append("el tipo de servidor por defecto ya no es cax11")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"presupuesto {total} EUR, techo {ceiling}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
