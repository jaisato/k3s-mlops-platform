# MLflow se queda en SQLite

La imagen que ya publica el proyecto de churn no incluye el driver de Postgres. Apuntarla a `postgresql://` haría fallar el arranque. El tracking vive en el PVC `mlflow-data`. GlitchTip sí usa el Postgres compartido, que es el que tiene PITR.
