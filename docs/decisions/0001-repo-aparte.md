# El modelo y la plataforma van en repos distintos

`mlops-churn-platform` ya despliega el producto en un VPS con Docker Compose. Meter aquí Terraform y K3s mezclaría dos historias de portfolio. La plataforma consume la imagen `ghcr.io/jaisato/mlops-churn-platform` y no reimplementa el trainer.
