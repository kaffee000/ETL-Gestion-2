# Levanta Metabase, crea/actualiza las vistas bi y configura los tableros.
# Uso (desde PowerShell):  C:\evaluacion_3\scripts\iniciar.ps1
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path .env)) { throw 'Falta el archivo .env: copie .env.example como .env y complételo.' }

Write-Host '1/3 Levantando Metabase (la primera vez tarda 1-2 minutos)...'
docker compose up -d metabase

Write-Host '2/3 Creando las vistas del esquema bi en PostgreSQL...'
docker compose run --rm bi-sql

Write-Host '3/3 Configurando Metabase (conexión, preguntas y tableros DAR)...'
docker compose run --rm bi-setup

Write-Host 'Listo: abra http://localhost:3000 (usuario y clave de MB_ADMIN_* en .env).'
