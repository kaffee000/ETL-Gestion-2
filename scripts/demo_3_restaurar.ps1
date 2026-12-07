# DEMO paso 3 (después de presentar):
#   historial  -> devuelve a dw las fotos diarias de precios anteriores y recalcula mart (por defecto)
#   todo       -> plan B: deja la base exactamente como estaba antes del paso 1
param([ValidateSet('historial', 'todo')][string]$Modo = 'historial', [string]$Airflow = 'C:\airflow-docker')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)

if ($Modo -eq 'todo') {
    docker compose run --rm bi-sql -f /sql/92_restaurar_todo.sql
} else {
    docker compose run --rm bi-sql -f /sql/91_restaurar_historial_precios.sql
    Write-Host 'Recalculando KPIs con todo el historial (indicadores_gestion)...'
    docker compose --project-directory $Airflow exec -T airflow-scheduler airflow dags trigger indicadores_gestion | Out-Null
}
Write-Host 'Listo.'
