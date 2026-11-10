# Sin balanceador de Hetzner

El Ingress escucha en el puerto 80/443 del nodo servidor (`hostNetwork`). En k3d el balanceador lo pone k3d y no se paga. `scripts/check_budget.py` falla si aparece `hcloud_load_balancer`.
