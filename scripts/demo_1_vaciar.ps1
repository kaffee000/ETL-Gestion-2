# DEMO paso 1: deja todas las vistas del BI vacías (exigido por la pauta).
# Antes respalda todo en el esquema respaldo_e3 y en respaldo\antes_demo.dump.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)

$ok = Read-Host 'Esto VACÍA raw, staging, hechos de dw, mart y auditoría (queda respaldo). Escriba SI para continuar'
if ($ok -ne 'SI') { Write-Host 'Cancelado.'; exit 1 }

New-Item -ItemType Directory -Force respaldo | Out-Null
$archivo = "respaldo/antes_demo_$(Get-Date -Format yyyyMMdd_HHmmss).dump"
Write-Host "Respaldo completo en $archivo ..."
docker compose run --rm -v "$((Get-Location).Path)/respaldo:/respaldo" --entrypoint pg_dump bi-sql `
    -Fc -n raw -n staging -n dw -n mart -n audit -t 'public.cmf_ind_*' -t public.cmf_indicadores_gestion `
    -f "/$archivo"

Write-Host 'Vaciando tablas...'
docker compose run --rm bi-sql -f /sql/90_reset_demo.sql
Write-Host 'Listo. Refresque Metabase: los tableros deben verse vacíos.'
