"""Página estática del panel. No recibe credenciales ni datos personales."""

from __future__ import annotations

import html
import json


def _cell(value: object) -> str:
    if value is None:
        return "—"
    return html.escape(str(value))


def render(status: dict) -> str:
    cost = status["cost"]
    nodes = status["nodes"]
    ready = sum(1 for node in nodes if node.get("ready"))
    drift = status.get("latest_drift") or {}
    promotion = status.get("latest_promotion") or {}
    job_rows = "".join(
        "<tr><td>{name}</td><td>{state}</td><td>{created}</td></tr>".format(
            name=_cell(job.get("name")),
            state=_cell(job.get("state")),
            created=_cell(job.get("created")),
        )
        for job in status.get("jobs", [])
    ) or "<tr><td colspan='3'>Sin jobs todavía.</td></tr>"
    node_rows = "".join(
        "<tr><td>{name}</td><td>{ready}</td></tr>".format(
            name=_cell(node.get("name")),
            ready="listo" if node.get("ready") else "no listo",
        )
        for node in nodes
    ) or "<tr><td colspan='2'>Sin datos de nodos. El panel sigue mostrando las decisiones locales.</td></tr>"
    ceiling = "dentro del techo" if cost.get("within_ceiling") else "por encima del techo"
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MLOps · estado</title>
<style>
  :root {{
    color-scheme: dark;
    --bg: #14160f;
    --ink: #efe7d2;
    --muted: #b4aa92;
    --line: #3a4030;
    --ok: #c6d37a;
    --warn: #e2b15a;
    --bad: #e07a55;
  }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font: 16px/1.45 "IBM Plex Sans", "Segoe UI", sans-serif;
  }}
  main {{ max-width: 920px; margin: 0 auto; padding: 32px 20px 64px; }}
  h1 {{ font-weight: 560; letter-spacing: -0.03em; margin: 0 0 8px; }}
  p {{ color: var(--muted); }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; }}
  .card {{ border: 1px solid var(--line); padding: 14px 16px; }}
  .card b {{ display: block; font-size: 1.35rem; font-variant-numeric: tabular-nums; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
  th, td {{ text-align: left; padding: 8px 6px; border-bottom: 1px solid var(--line); vertical-align: top; }}
  th {{ color: var(--muted); font-weight: 560; }}
  h2 {{ margin: 28px 0 8px; font-size: 1.05rem; }}
  code {{ font-family: "IBM Plex Mono", ui-monospace, monospace; }}
</style>
</head>
<body>
<main>
  <h1>Plataforma de reentreno</h1>
  <p>Solo lectura. Producción no se mueve desde este panel. Los lotes son sintéticos.</p>
  <section class="grid">
    <article class="card"><span>Nodos listos</span><b>{ready}/{len(nodes)}</b></article>
    <article class="card"><span>Producción</span><b>{_cell(status.get("prod_version"))}</b></article>
    <article class="card"><span>Staging</span><b>{_cell(status.get("staging_version"))}</b></article>
    <article class="card"><span>Coste estimado</span><b>{cost["monthly_estimate"]} { _cell(cost["currency"]) }</b><span>{ceiling} de {cost["ceiling"]}</span></article>
  </section>
  <h2>Último lote</h2>
  <p>{_cell(drift.get("action"))} · {_cell(drift.get("reason"))}</p>
  <h2>Última promoción</h2>
  <p>{_cell(promotion.get("reason"))} · a producción: {_cell(promotion.get("promote_to_production"))}</p>
  <h2>Nodos</h2>
  <table><thead><tr><th>Nombre</th><th>Estado</th></tr></thead><tbody>{node_rows}</tbody></table>
  <h2>Jobs</h2>
  <table><thead><tr><th>Nombre</th><th>Estado</th><th>Creado</th></tr></thead><tbody>{job_rows}</tbody></table>
  <h2>Partidas</h2>
  <ul>
    {"".join(f"<li>{_cell(line['item'])}: {_cell(line['eur'])} EUR</li>" for line in cost["lines"])}
  </ul>
  <p>{_cell(cost.get("note"))}</p>
</main>
</body>
</html>
"""


def dumps(status: dict) -> str:
    return json.dumps(status, indent=2, sort_keys=True)
