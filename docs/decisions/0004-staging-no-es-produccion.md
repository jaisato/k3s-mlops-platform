# La vía automática no promociona a producción

El trainer de churn, si gana el retador, mueve el puntero `current` del volumen que tiene montado. Por eso el Job monta un volumen candidato, no el de producción, y el alias `CHURN_MLFLOW_CHAMPION_ALIAS` va vacío. La puerta de esta plataforma copia a `models-staging` solo si el AUC pasa el mínimo, no empeora al campeón y `promotion_frozen` no es true. El campo `promote_to_production` sale siempre a false. Cambiar producción es el Job manual `bootstrap-prod` o un reload con el token de administración.
