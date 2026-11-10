# Producción: k3s-mlops.jasato.com

Un solo nombre. Cada servicio vive en una ruta.

| Ruta | Servicio |
| --- | --- |
| https://k3s-mlops.jasato.com/ | Panel |
| https://k3s-mlops.jasato.com/prod/health | API de producción |
| https://k3s-mlops.jasato.com/staging/health | API de staging |
| https://k3s-mlops.jasato.com/mlflow | MLflow |
| https://k3s-mlops.jasato.com/glitchtip | GlitchTip |

El registro A de `k3s-mlops.jasato.com` tiene que apuntar a la IPv4 del servidor k3s antes de pedir el certificado. Let's Encrypt valida por HTTP en el puerto 80.

Beszel no se publica. Se abre con `kubectl port-forward`.

Las imágenes que el clúster descarga son `ghcr.io/jaisato/k3s-mlops-platform:0.1.0` y `ghcr.io/jaisato/mlops-churn-platform:0.1.0`, las dos para `linux/arm64` porque CAX11 es ARM.
