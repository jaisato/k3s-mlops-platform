"""Copia el modelo de producción al volumen de trabajo, sin escribir en producción."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from drift_watcher.layout import seed_candidate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Siembra el volumen candidato desde produccion")
    parser.add_argument("--prod", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    args = parser.parse_args(argv)
    version = seed_candidate(args.prod, args.candidate)
    if version is None:
        print("sin modelo de produccion; el trainer arranca sin campeon", file=sys.stderr)
        return 0
    print(version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
