# Postgres con una réplica y PITR

Dos CAX11 más un balanceador gestionado de Hetzner pasan de 15 € al mes. CloudNativePG queda en `instances: 1` y archiva el WAL en Object Storage. Restaurar es `barman-cloud-restore` sobre ese bucket, no un segundo primario caliente. Subir réplicas es cambiar un campo, no rehacer el módulo.
