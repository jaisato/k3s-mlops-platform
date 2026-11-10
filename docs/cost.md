# Coste

Cifras de trabajo para no pasar de 15 € al mes. No son una factura de Hetzner. El PDF del que sale este proyecto cita CAX11 desde unos 4 €.

| Partida | EUR / mes |
| --- | --- |
| Servidor k3s CAX11 | 4,5 |
| Agent k3s CAX11 | 4,5 |
| Object Storage y tráfico | 1,5 |
| Snapshots | 1,0 |
| **Total** | **11,5** |

No entra un balanceador gestionado. No entran tres réplicas de Postgres. Antes de `terraform apply`, el precio vigente se confirma con `hcloud server-type describe cax11`.
