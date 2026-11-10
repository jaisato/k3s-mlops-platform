# Un namespace, dos despliegues

Un PVC no se monta desde otro namespace. El Job tiene que leer el modelo de producción y escribir el de staging, así que los tres volúmenes (`models-prod`, `models-candidate`, `models-staging`) están en `mlops`. La frontera es el Deployment y el volumen, no el namespace. Producción solo se monta en escritura en la API que lo sirve y en el Job manual de semilla. El watcher no lo monta. La semilla lo monta en solo lectura.
