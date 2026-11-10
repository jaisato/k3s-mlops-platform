# Reproducir el proyecto en el Docker de WSL2

Esto usa el motor Docker de Ubuntu dentro de WSL2 (`/var/lib/docker`). No hace falta Kubernetes ni Docker Desktop.

Desde `projects/k3s-mlops-platform`:

```bash
docker compose up -d --build
```

La primera vez construye dos imágenes. La de churn tarda varios minutos. Al terminar, el servicio `bootstrap` entrena 4000 filas sintéticas y solo entonces arranca la API de producción.

| Qué | URL |
| --- | --- |
| Panel | http://127.0.0.1:8092 |
| API de producción | http://127.0.0.1:8010/health |
| API de staging | http://127.0.0.1:8011/health |
| MLflow | http://127.0.0.1:5050 |
| GlitchTip | http://127.0.0.1:8002 |
| S3 de prueba | http://127.0.0.1:9090 |

El ensayo del drift, en la misma carpeta:

```bash
bash scripts/compose-demo.sh
```

Hace cuatro cosas: un lote igual a la referencia no pide reentreno; un lote desplazado (800 filas, el mínimo del trainer son 500) sí; el trainer corre en el volumen candidato; la puerta copia el modelo a staging y producción sigue en la versión anterior.

Para parar, sin borrar los volúmenes:

```bash
docker compose --profile tools down
```

Para borrarlo todo, modelos incluidos: añade `-v`.

Las contraseñas del `compose.yaml` son de esta demo. No las uses en Hetzner.
