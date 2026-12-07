-- =====================================================================================
-- Deja el BI VACÍO para la demostración en vivo (la pauta exige partir sin datos).
--
-- 1) Respalda todas las tablas con datos en el esquema respaldo_e3 (por si la demo falla).
-- 2) Vacía raw, staging, hechos de dw, mart, auditoría y las tablas CMF de public.
--    Las dimensiones (región, combustible, banco, etc.) y dim_tiempo se conservan para que
--    los ID no cambien y el historial de precios se pueda restaurar.
--
-- Después: correr etl_cmf_indicadores y luego etl_cne en Airflow (indicadores_gestion se
-- dispara solo) y refrescar Metabase.
-- =====================================================================================
\set ON_ERROR_STOP on

DROP SCHEMA IF EXISTS respaldo_e3 CASCADE;
CREATE SCHEMA respaldo_e3;

-- Respaldo: una copia por tabla, con nombre esquema__tabla
SELECT format('CREATE TABLE respaldo_e3.%I AS TABLE %I.%I', table_schema || '__' || table_name, table_schema, table_name)
FROM information_schema.tables
WHERE table_type = 'BASE TABLE'
  AND (table_schema IN ('raw', 'staging', 'audit')
       OR (table_schema = 'mart' AND table_name <> 'kpi_definicion')
       OR (table_schema = 'dw' AND table_name LIKE 'fact\_%')
       OR (table_schema = 'public' AND (table_name LIKE 'cmf\_ind\_%' OR table_name = 'cmf_indicadores_gestion')))
ORDER BY 1 \gexec

-- Vaciado
SELECT format('TRUNCATE TABLE %I.%I CASCADE', table_schema, table_name)
FROM information_schema.tables
WHERE table_type = 'BASE TABLE'
  AND (table_schema IN ('raw', 'staging', 'audit')
       OR (table_schema = 'mart' AND table_name <> 'kpi_definicion')
       OR (table_schema = 'dw' AND table_name LIKE 'fact\_%')
       OR (table_schema = 'public' AND (table_name LIKE 'cmf\_ind\_%' OR table_name = 'cmf_indicadores_gestion')))
ORDER BY 1 \gexec

SELECT 'KPIs en mart.kpi_anual: ' || (SELECT COUNT(*) FROM mart.kpi_anual)
    || ' · precios en dw: ' || (SELECT COUNT(*) FROM dw.fact_precio_combustible)
    || ' · tablas respaldadas: ' || (SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'respaldo_e3')
    AS resultado;
