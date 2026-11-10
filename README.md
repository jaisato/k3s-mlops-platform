# Plataforma K3s para MLOps continuo

Los modelos de churn se quedan viejos cuando cambia la distribución de los clientes. Esta plataforma detecta ese drift en un lote que acaba de llegar, reentrena y publica el candidato **solo en staging**. Producción no se mueve sola.

El modelo no vive aquí. El entrenamiento, el gate de AUC y el registro en MLflow son [`mlops-churn-platform`](../mlops-churn-platform). Este repositorio es la plataforma: clúster, puerta de promoción, observabilidad y coste.

## Qué demuestra

| Pieza | Dónde |
| --- | --- |
| PSI y KS sobre un lote, umbral 0.2 | `drift_watcher` |
| Job que reentrena con la imagen de churn | manifiesto generado en `jobs.py` |
| Producción montada solo en lectura, y solo para copiar el campeón | init `seed` |
| Staging solo si AUC ≥ 0.75, no pierde contra el campeón y el kill switch está abierto | `decide_promotion` |
| `promote_to_production` siempre es false en la vía automática | tests |
| Panel público de solo lectura | `status_panel` |
| GlitchTip y hub de Beszel | `platform/base` |
| K3s en Hetzner, dos CAX11, sin balanceador de pago | `infra/terraform` |
| PITR con CloudNativePG y WAL a S3 | `platform/overlays/hetzner/cnpg.yaml` |

## Decisiones que un entrevistador va a preguntar

- **Un solo namespace `mlops`.** Un volumen no se puede montar desde otro namespace. La separación es de despliegue y de volumen (`churn-prod` / `churn-staging`), no de namespace. Ver `docs/decisions/0006-un-solo-namespace.md`.
- **Postgres de una réplica.** Dos CAX11 y un balanceador de Hetzner no caben en 15 €. El PITR está en el WAL archivado. La segunda réplica es `spec.instances`.
- **MLflow sigue en SQLite.** La imagen `ghcr.io/mlflow/mlflow:v2.22.0` que ya usa el proyecto de churn no trae driver de Postgres. Cambiarla sería otro producto.
- **Los pods con disco van al nodo servidor.** `local-path` es ReadWriteOnce. El agent existe para que el clúster sea de dos nodos y para el agente de Beszel.
- **Terraform propio.** kube-hetzner y Edka aprovisionan más rápido y tapan justo el trabajo que este repo tiene que enseñar.
- **Beszel no tiene Ingress.** El login de administración no es público. Se abre con `kubectl port-forward`. El agente es un DaemonSet que se aplica cuando el hub ya ha dado un token.
- **Un solo dominio público.** Producción es `https://k3s-mlops.jasato.com`: el panel en `/`, MLflow en `/mlflow`, GlitchTip en `/glitchtip`, y las APIs en `/prod` y `/staging`. El certificado lo pide cert-manager cuando el DNS apunte al servidor.

## Coste

Estimación de catálogo, no la factura: 4,5 + 4,5 + 1,5 + 1,0 = **11,5 €**, techo 15 €. `make budget` falla si alguien añade un `hcloud_load_balancer` o se pasa del techo. El precio real se mira en la API de Hetzner antes de un `terraform apply`. Este repo no ejecuta ese apply.

## Docker en WSL2

`docker compose up -d --build` levanta panel, las dos APIs, MLflow, GlitchTip y el S3 de prueba. Los pasos y las URLs están en `docs/local-docker.md`. El ensayo de drift es `bash scripts/compose-demo.sh`.

## Probarlo sin clúster

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
make test
```

Eso recorre el lote estable (no hay Job), el lote desplazado (hay Job y producción sigue igual), el kill switch y el panel.

## Probarlo en k3d

Hace falta Docker, `k3d`, `kubectl` y `kustomize`.

```bash
make cluster
make secrets
make local-up
```

`localtest.me` resuelve a 127.0.0.1. Con el puerto 8080 del balanceador de k3d:

- http://status.localtest.me:8080
- http://mlflow.localtest.me:8080
- http://api.localtest.me:8080
- http://glitchtip.localtest.me:8080

Si el 8080 está ocupado: `make cluster K3D_HTTP_PORT=18080 K3D_HTTPS_PORT=18443` y usa ese puerto en las URLs.

La imagen de churn no es pública: GHCR responde 403 a un pull anónimo. Constrúyela en `mlops-churn-platform` e impórtala con `k3d image import ghcr.io/jaisato/mlops-churn-platform:latest -c mlops`. Hasta entonces esos pods se quedan en `ImagePullBackOff`. El landing S3 local es Adobe S3Mock (`s3mock:9090`): MinIO ya no se puede bajar sin cuenta.

La API de producción no pasa a Ready hasta el job manual de semilla:

```bash
kubectl apply -f platform/jobs/bootstrap-prod.yaml
kubectl -n mlops wait --for=condition=complete job/bootstrap-prod --timeout=600s
```

Para congelar la promoción:

```bash
kubectl -n mlops patch configmap promotion-gate --type merge -p '{"data":{"promotion_frozen":"true"}}'
```

El reentreno sigue. Staging no cambia.

## Hetzner, cuando toque

1. Copia `infra/terraform/terraform.tfvars.example` a `terraform.tfvars` (está en `.gitignore`).
2. Pon tu CIDR y tu clave pública ed25519.
3. `terraform init && terraform plan`. Revisa que no aparece un balanceador.
4. `terraform apply` solo cuando aceptes el gasto.
5. Crea el bucket en Object Storage y rellena el secreto `platform-secrets`.
6. Instala ingress-nginx baremetal, aplica `platform/addons/ingress-nginx-hostport.yaml` y `kubectl apply -k platform/overlays/hetzner`.

El firewall deja SSH y 6443 solo en `admin_cidrs`. 80 y 443 son públicos porque el panel y las APIs de demo lo son. El estado de Terraform contiene el token de k3s: no lo subas.

## Artículo 9

El registro de riesgos y el control que cubre cada uno están en `docs/eu-ai-act-article-9.md`. No es un dictamen legal. Es la gestión post-mercado que el sistema ejecuta: medir, decidir, dejar constancia y poder parar la promoción.

## Guion de la demo

`docs/demo-script.md`.
