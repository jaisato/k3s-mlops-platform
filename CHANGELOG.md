# Changelog

Todos los cambios relevantes de este proyecto se documentan en este archivo siguiendo [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y [Semantic Versioning](https://semver.org/lang/es/).

## [0.1.1] - 2026-11-11

### Added
- **Dominio unificado en producción (`k3s-mlops.jasato.com`):**
  - Enrutamiento Ingress por rutas bajo un único dominio público (`/`, `/mlflow`, `/glitchtip`, `/prod` y `/staging`) en `platform/overlays/hetzner/ingress-paths.yaml`, `mlflow-prefix.yaml` y `glitchtip-domain.yaml`.
  - Emisión automática de certificados TLS mediante `cert-manager` y Let's Encrypt (`letsencrypt-issuer.yaml`, `certificate.yaml`) y guía operativa actualizada en `docs/production.md`.
- Gobernanza de repositorio (`CHANGELOG.md` y `SECURITY.md`).

## [0.1.0] - 2026-11-10

### Added
- **Vigilancia continua de Data Drift y Promoción Segura (`src/drift_watcher/`, EU AI Act Art. 9):**
  - Detección estadística de deriva por lote (PSI y Kolmogorov-Smirnov, umbral `0.2`), disparo de Job de reentrenamiento en Kubernetes y compuerta `decide_promotion` con `kill switch` (`promotion_frozen`), exigencia de mejora frente al campeón (`AUC >= 0.75`) y bloqueo estricto de autopromoción directa a producción (`promote_to_production = False`).
- **Infraestructura K3s de bajo coste (< 15 EUR/mes) y Observabilidad (`infra/terraform/`, `platform/`):**
  - Clúster K3s de dos nodos ARM64 (`CAX11`) en Hetzner Cloud validado con `scripts/check_budget.py` (`11.5 EUR <= 15.0 EUR`), sin balanceador de pago.
  - PostgreSQL gestionado con CloudNativePG y archivado continuo WAL a S3 (PITR), panel de estado de solo lectura (`src/status_panel/`), GlitchTip y monitorización de nodos con Beszel (sin exposición pública de administración).
  - Reproducción local completa en Docker Compose (`compose.yaml`, `scripts/compose-demo.sh`) y en clúster `k3d`.
