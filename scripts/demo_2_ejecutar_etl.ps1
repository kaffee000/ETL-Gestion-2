# DEMO paso 2: ejecuta el ETL de la E2 en Airflow y espera a que termine.
#   etl_cmf_indicadores (CMF, ~3 min) -> etl_cne (CNE, ~30 s) -> indicadores_gestion (se dispara solo)
# Al terminar, refresque Metabase: los KPIs aparecen con la hora de la última actualización.
param([string]$Airflow = 'C:\airflow-docker')
$ErrorActionPreference = 'Stop'

function Invoke-Airflow { docker compose --project-directory $Airflow exec -T airflow-scheduler airflow @args }

function Wait-Dag([string]$dag, [string]$runId) {
    Write-Host "  esperando $dag ($runId)..."
    while ($true) {
        Start-Sleep -Seconds 10
        $estado = (Invoke-Airflow dags list-runs $dag -o json | ConvertFrom-Json |
                   Where-Object { $_.run_id -eq $runId }).state
        if ($estado -in 'success', 'failed') { Write-Host "  $dag terminó: $estado"; return $estado }
    }
}

function Start-Dag([string]$dag) {
    Invoke-Airflow dags unpause $dag | Out-Null
    $runId = "demo__$(Get-Date -Format yyyyMMddTHHmmss)"
    Invoke-Airflow dags trigger $dag --run-id $runId | Out-Null
    return $runId
}

Write-Host '1/3 etl_cmf_indicadores (bancos, CMF)'
Wait-Dag 'etl_cmf_indicadores' (Start-Dag 'etl_cmf_indicadores') | Out-Null

Write-Host '2/3 etl_cne (energía y combustibles, CNE)'
Wait-Dag 'etl_cne' (Start-Dag 'etl_cne') | Out-Null

Write-Host '3/3 indicadores_gestion (KPIs en mart, se dispara al terminar etl_cne)'
Invoke-Airflow dags unpause indicadores_gestion | Out-Null
Start-Sleep -Seconds 15
$ultimo = Invoke-Airflow dags list-runs indicadores_gestion -o json | ConvertFrom-Json |
          Sort-Object { [datetime]$_.start_date } -Descending | Select-Object -First 1
Wait-Dag 'indicadores_gestion' $ultimo.run_id | Out-Null

Write-Host 'Listo: refresque los tableros de Metabase (F5).'
