
# E3 · INF-522 · Solución BI con estructura DAR (Metabase + PostgreSQL)

Continuación de la E2 (`C:\airflow-docker`): los datos que el ETL en Airflow carga a PostgreSQL
(capas `raw → staging → dw → mart`) se consumen en vivo desde **Metabase** con tres tableros:

| Nivel DAR | Tablero | Para quién | Qué muestra |
|---|---|---|---|
| **Dashboard** | `1 · Dashboard ejecutivo` | Gerente General | 6 KPIs con valor actual, variación, meta, semáforo y tendencia |
| **Analysis** | `2 · Analysis` (pestañas Banca / Energía / Combustibles) | Analista de Finanzas (Power User) | Filtros por indicador, banco, año, región y combustible; comparaciones y series |
| **Reporting** | `3 · Reporting` (pestañas KPIs / Banca / Energía / Combustibles / Auditoría) | Jefe de Flota (operativo) | Tablas de detalle que respaldan cada KPI, descargables en CSV/XLSX/JSON |

Navegación: barra de enlaces en cada tablero, clic en un KPI del semáforo → su pestaña de Analysis,
clic en un banco o región en Analysis → su detalle en Reporting.

## Arquitectura

```
APIs CMF y CNE ──► Airflow (E2) ──► PostgreSQL 18 (host)
                                     raw → staging → dw (estrella) → mart (KPIs)
                                                                      │
                                     esquema bi (vistas, sql/01_bi_vistas.sql)
                                                                      │  usuario bi_lector (solo SELECT en bi)
                                                     Metabase v0.65.8 (Docker, :3000)
```

* **Sin copias manuales:** Metabase consulta las vistas `bi.*` en cada carga; cuando el ETL
  recalcula `mart`, el tablero cambia al refrescar.
* **Sin secretos en el código:** todas las credenciales están en `.env` (no se entrega, ver `.env.example`).
  Metabase usa el rol `bi_lector`, que solo puede leer el esquema `bi`.
* **Reproducible:** `metabase/setup_metabase.py` crea por API la conexión, las 38 preguntas SQL y los 3 tableros.

## Estructura

```
docker-compose.yml          Metabase + herramientas (psql y configurador)
.env.example                variables necesarias (copiar a .env)
sql/01_bi_vistas.sql        capa semántica bi + rol de solo lectura
sql/90_reset_demo.sql       respalda y vacía las tablas para la demo
sql/91_restaurar_historial_precios.sql   devuelve el historial de precios tras la demo
sql/92_restaurar_todo.sql   plan B: vuelve al estado previo a la demo
metabase/setup_metabase.py  configura Metabase por API (solo librería estándar)
scripts/*.ps1               atajos para instalar y para la demo
docs/informe_E3.md          borrador del informe (usuarios, fichas, DAR, hallazgos)
docs/guion_presentacion.md  guion de 10 láminas y preguntas probables
```

## Instalación (una vez)

Requisitos: Docker Desktop, el PostgreSQL de la E2 encendido y Airflow de `C:\airflow-docker` levantado.

```powershell
cd C:\evaluacion_3
copy .env.example .env      # y completar (el .env local ya viene completo)
.\scripts\iniciar.ps1
```

Abrir http://localhost:3000 e ingresar con `MB_ADMIN_EMAIL` / `MB_ADMIN_PASSWORD` del `.env`.
El script se puede repetir: manda la colección anterior a la papelera y la vuelve a crear.

## Obtener Usuario y Contraseña
En powersheel como administrador
```
Select-String -Path C:\evaluacion_3.env -Pattern '^MB_ADMIN'
```
