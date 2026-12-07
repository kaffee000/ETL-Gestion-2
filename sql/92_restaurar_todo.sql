-- =====================================================================================
-- Plan B: si la demo en vivo falla, deja todo exactamente como estaba antes del reset.
-- =====================================================================================
\set ON_ERROR_STOP on

SELECT format('TRUNCATE TABLE %I.%I CASCADE', split_part(table_name, '__', 1), split_part(table_name, '__', 2))
FROM information_schema.tables
WHERE table_schema = 'respaldo_e3'
  AND to_regclass(format('%I.%I', split_part(table_name, '__', 1), split_part(table_name, '__', 2))) IS NOT NULL
ORDER BY 1 \gexec

SELECT format('INSERT INTO %I.%I SELECT * FROM respaldo_e3.%I',
              split_part(table_name, '__', 1), split_part(table_name, '__', 2), table_name)
FROM information_schema.tables
WHERE table_schema = 'respaldo_e3'
  AND to_regclass(format('%I.%I', split_part(table_name, '__', 1), split_part(table_name, '__', 2))) IS NOT NULL
ORDER BY 1 \gexec

SELECT 'KPIs en mart.kpi_anual: ' || COUNT(*) AS resultado FROM mart.kpi_anual;
