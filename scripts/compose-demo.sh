#!/usr/bin/env bash
# Lote estable, lote con drift y promocion a staging. El stack tiene que estar arriba.
set -euo pipefail
cd "$(dirname "$0")/.."

tool() {
  docker compose --profile tools run --rm --no-deps tools "$@"
}

echo "== referencia y lote estable =="
tool -m drift_watcher.sample --out /data/reference/champion.csv --rows 200 --seed 7 --shift 0
tool -m drift_watcher.sample --out /data/landing/stable.csv --rows 200 --seed 7 --shift 0
echo "== escaneo del lote estable (no debe reentrenar) =="
tool -m drift_watcher --root /data --min-rows 50

echo "== lote desplazado =="
tool -m drift_watcher.sample --out /data/landing/shifted.csv --rows 800 --seed 7 --shift 0.5
echo "== escaneo del lote desplazado =="
tool -m drift_watcher --root /data --min-rows 50

batch="$(tool -c 'import pathlib; files=sorted(pathlib.Path("/data/batches").glob("*.csv")); print(files[-1].name if files else "")' | tr -d '\r' | tail -n 1)"
if [[ -z "$batch" ]]; then
  echo "el lote desplazado no pidio reentreno" >&2
  exit 1
fi

echo "== semilla desde produccion y reentreno de $batch =="
tool -m drift_watcher.seed --prod /prod --candidate /candidate
docker compose --profile tools run --rm trainer --data "/data/batches/$batch" --model-dir /candidate

decision="${batch%.csv}"
tool -m drift_watcher.gate \
  --candidate /candidate \
  --staging /staging \
  --decisions /data/decisions \
  --decision-id "$decision"

echo "== produccion =="
curl -fsS http://127.0.0.1:8010/health
echo
echo "== staging =="
curl -fsS http://127.0.0.1:8011/health
echo
echo "== panel =="
curl -fsS http://127.0.0.1:8092/api/status | python3 -c 'import json,sys; d=json.load(sys.stdin); print("drift:", (d.get("latest_drift") or {}).get("action")); print("prod:", d.get("prod_version")); print("staging:", d.get("staging_version"))'
