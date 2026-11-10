# Guion de tres minutos

1. Abre el README en la tabla de decisiones. Di que el modelo ya existía y que esto es la plataforma.
2. Enseña un lote estable: `python -m drift_watcher.sample --out /tmp/champion.csv --shift 0` y el mismo contenido como lote. No sale Job.
3. Genera el lote desplazado con `--shift 1.5`. Enseña la decisión: `action=retrain_requested` y `promote_to_production=false`.
4. Abre el manifiesto del Job y señala el mount de `models-prod`: solo el init `seed`, y `readOnly: true`. El contenedor `gate` no lo monta.
5. Congela `promotion_frozen=true`. Hay reentreno, staging no cambia, producción sigue en la versión de antes.
6. Abre el panel. Nodos, última decisión, coste 11,5 €. Beszel no está en el Ingress.
