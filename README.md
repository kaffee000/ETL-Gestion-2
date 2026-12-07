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

## Demostración en vivo (exigida por la pauta)

1. **Vaciar** (deja todas las vistas vacías, con respaldo previo):
   `.\scripts\demo_1_vaciar.ps1` → refrescar Metabase y mostrar los tableros vacíos.
2. **Ejecutar el ETL**: `.\scripts\demo_2_ejecutar_etl.ps1` (o en la UI de Airflow:
   `etl_cmf_indicadores`, luego `etl_cne`; `indicadores_gestion` se dispara solo). Toma ~4 minutos.
3. **Refrescar** Metabase (F5): aparecen los KPIs y la hora de "Última actualización".
4. Después de presentar: `.\scripts\demo_3_restaurar.ps1` devuelve el historial de precios.
   Si algo falla durante la demo: `.\scripts\demo_3_restaurar.ps1 -Modo todo`.

> La API de la CNE entrega solo el precio vigente, por eso después del reset el KPI de dispersión
> muestra una sola fecha hasta restaurar el historial. Las fichas de los KPIs (definiciones) no se borran.

## Consultas y transformaciones adicionales a la E2

Todas están en `sql/01_bi_vistas.sql` (vistas) y en el SQL de cada pregunta (`setup_metabase.py`):

| Vista | Transformación |
|---|---|
| `bi.v_kpi_ficha` | Une `mart.kpi_definicion` con usuario responsable, decisión y regla del semáforo |
| `bi.v_kpi_serie` | KPI del **sistema** bancario ponderado (Σutilidad/Σactivos, etc.), ERNC y cobertura nacional, CV del Diésel |
| `bi.v_kpi_estado` | Último periodo de cada KPI, valor anterior, variación y semáforo con emoji |
| `bi.v_kpi_banco_anual`, `bi.v_finanzas_banco` | KPIs y cuentas por banco con nombre |
| `bi.v_ernc_anual`, `bi.v_capacidad_tecnologia`, `bi.v_comercio_*` | Energía: capacidad y comercio exterior |
| `bi.v_precio_resumen`, `bi.v_precio_estacion`, `bi.v_participacion_distribuidor` | Precios por región/estación y diferencia vs promedio regional |
| `bi.v_auditoria_etl`, `bi.v_ultima_carga` | Trazabilidad del ETL (hora de Chile) |

## Por qué Metabase

Open source y gratuito, corre en Docker junto a Airflow, se conecta directo a PostgreSQL, permite
preguntas SQL con filtros, tableros con pestañas, clic de navegación entre tableros, semáforos con
formato condicional y descarga de resultados. Al configurarse por API, la solución completa se
reconstruye con un comando. Power BI está excluido por la pauta.
