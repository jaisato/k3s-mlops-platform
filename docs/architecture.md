# Arquitectura

```
bucket landing/  --sync-->  /data/landing
                                |
                         CronJob drift-watcher
                           PSI / KS contra reference/champion.csv
                                |
                +---------------+----------------+
                | sin drift                      | con drift
                v                                v
         decisions/<id>.json              Job retrain
                                          1. seed: copia prod -> candidato (prod solo lectura)
                                          2. train: imagen de churn, alias champion vacio
                                          3. gate: copia a staging solo si pasa
                                                |
                                         churn-staging  (volumen models-staging)
                                         churn-prod     (no se toca)

status-panel   lee nodos, jobs y decisiones. No tiene credenciales de administrador.
glitchtip      errores, si el watcher tiene SENTRY_DSN
beszel         hub en el cluster. El agente se aplica aparte. Sin Ingress.
```

Los datos de ejemplo salen de `python -m drift_watcher.sample`. No hay datos de clientes reales.
