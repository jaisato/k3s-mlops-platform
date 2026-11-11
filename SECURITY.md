# Política de Seguridad

## Versiones soportadas

| Versión | Soporte de seguridad |
| --- | --- |
| `0.1.x` | Sí |

## Controles de seguridad de la plataforma

- **Separación de promoción (EU AI Act Art. 9):** El flujo automático de reentrenamiento ante *data drift* solo puede publicar candidatos en `staging` si superan el umbral mínimo, no degradan al modelo campeón y el *kill switch* (`promotion_frozen`) permanece abierto. El paso a `prod` requiere intervención explícita.
- **Superficie expuesta mínima:** El hub de administración de Beszel carece de Ingress público y solo es accesible mediante `kubectl port-forward`. El panel público de estado opera exclusivamente en lectura.
- **Gestión de secretos:** Ningún secreto de producción se almacena en el repositorio; los manifiestos de producción leen credenciales inyectadas fuera de banda y `compose.yaml` interpola variables de entorno locales.

## Notificación de vulnerabilidades

No abras issues públicos para fallos de seguridad. Utiliza el canal de avisos privados de seguridad del repositorio en GitHub (*Report a vulnerability* en la pestaña *Security*).
