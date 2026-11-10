# Artículo 9: gestión de riesgos que el sistema ejecuta

Esto no es un análisis jurídico. Es el mapa entre el riesgo de un modelo de churn en producción y el control que corre en el clúster.

| Riesgo | Control | Prueba |
| --- | --- | --- |
| El lote nuevo no se parece a los datos de entrenamiento y nadie lo ve | PSI > 0.2 y KS por feature. Decisión JSON con hash del lote | `test_shifted_batch_requests_a_staging_only_job` |
| Se promociona un modelo peor | AUC mínimo 0.75 y comparación con el campeón. El trainer también puede rechazar | `test_promotion_accepts_a_better_model_and_rejects_the_rest` |
| La promoción automática llega a producción | El Job no monta `models-prod` en escritura. `promote_to_production` es false | `test_seed_does_not_touch_production_and_gate_respects_the_freeze` |
| Hay que parar la promoción sin apagar el reentreno | ConfigMap `promotion-gate` / `promotion_frozen=true` | el mismo test, rama congelada |
| Un secreto acaba en el panel o en el log de decisiones | El panel lee nodos, jobs, versiones y decisiones. No lee Secret | `test_panel_reads_decisions_and_hides_nothing_sensitive` |
| El coste se dispara | Tipo `cax11`, un agent, sin balanceador. `make budget` | `scripts/check_budget.py` |
| El lote trae un path que sale del directorio | El nombre del objeto tiene que ser un fichero `.csv` o `.parquet` | `test_sync_downloads_only_safe_batch_names` |

Cada decisión de drift y cada decisión de promoción se escribe en el volumen `platform-data`, bajo `decisions/`. Eso es el registro. No se borra en el código de la puerta.
