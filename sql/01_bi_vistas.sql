-- =====================================================================================
-- E3 · Capa semántica para BI (esquema bi)
-- Vistas de solo lectura sobre dw y mart de la E2. No copian datos: Metabase las consulta
-- en vivo, así que cuando el ETL (Airflow) recarga dw/mart los tableros se actualizan solos.
-- Se puede ejecutar varias veces (CREATE OR REPLACE).
-- =====================================================================================
\set ON_ERROR_STOP on
SET client_min_messages = warning;

CREATE SCHEMA IF NOT EXISTS bi;

-- Algunas vistas cambian de columnas entre versiones: se recrean desde cero.
DROP VIEW IF EXISTS bi.v_kpi_estado, bi.v_kpi_serie, bi.v_kpi_banco_anual, bi.v_finanzas_banco,
    bi.v_ernc_anual, bi.v_capacidad_tecnologia, bi.v_comercio_anual, bi.v_comercio_mensual,
    bi.v_precio_resumen, bi.v_precio_estacion, bi.v_participacion_distribuidor,
    bi.v_auditoria_etl, bi.v_ultima_carga, bi.v_kpi_ficha CASCADE;

-- -------------------------------------------------------------------------------------
-- 1. Ficha de cada KPI: une la definición de mart con usuario responsable y decisión
-- -------------------------------------------------------------------------------------
CREATE VIEW bi.v_kpi_ficha AS
SELECT x.orden,
       d.indicador,
       x.kpi,
       d.objetivo,
       d.formula,
       d.fuente,
       x.tabla_origen,
       d.periodicidad,
       d.unidad,
       CASE WHEN d.mayor_es_mejor THEN 'Mayor es mejor' ELSE 'Menor es mejor' END AS sentido,
       d.umbral_verde AS meta,
       d.umbral_rojo,
       CASE WHEN d.mayor_es_mejor
            THEN 'Verde ≥ ' || d.umbral_verde || ' · Amarillo entre ' || d.umbral_rojo || ' y ' || d.umbral_verde || ' · Rojo < ' || d.umbral_rojo
            ELSE 'Verde ≤ ' || d.umbral_verde || ' · Amarillo entre ' || d.umbral_verde || ' y ' || d.umbral_rojo || ' · Rojo > ' || d.umbral_rojo
       END AS regla_semaforo,
       d.mayor_es_mejor,
       x.usuario_responsable,
       x.decision
FROM mart.kpi_definicion d
JOIN (VALUES
  (1, 'ROA', 'Rentabilidad sobre activos (ROA)', 'dw.fact_finanzas_banco → mart.kpi_anual',
      'Analista de Finanzas / Tesorería (Power User)',
      'Elegir en qué bancos mantener depósitos e inversiones de caja; bajar la exposición a bancos bajo el umbral rojo.'),
  (2, 'ROE', 'Rentabilidad sobre patrimonio (ROE)', 'dw.fact_finanzas_banco → mart.kpi_anual',
      'Analista de Finanzas / Tesorería (Power User)',
      'Confirmar la solidez de los bancos contraparte; una caída fuerte de ROE gatilla revisión del banco.'),
  (3, 'APALANCAMIENTO', 'Apalancamiento (Pasivos / Patrimonio)', 'dw.fact_finanzas_banco → mart.kpi_anual',
      'Analista de Finanzas / Tesorería (Power User)',
      'Poner en vigilancia a bancos con apalancamiento sobre el umbral rojo y limitar los montos depositados.'),
  (4, 'PCT_ERNC_CAPACIDAD', '% ERNC en la capacidad instalada', 'dw.fact_capacidad → mart.v_serie_cne_anual → mart.kpi_anual',
      'Gerente General (Ejecutivo)',
      'Definir el plan de contratos de energía (PPA renovable) y de electromovilidad de la flota.'),
  (5, 'COBERTURA_EXPORTADORA', 'Cobertura exportadora de combustibles', 'dw.fact_comercio_exterior → mart.v_serie_cne_anual → mart.kpi_anual',
      'Gerente General (Ejecutivo)',
      'Medir la dependencia del país de combustibles importados y decidir coberturas de precio o stock de seguridad.'),
  (6, 'CV_PRECIO_COMBUSTIBLE', 'Dispersión del precio del combustible (CV)', 'dw.fact_precio_combustible → mart.kpi_precio_combustible',
      'Jefe de Flota / Compras (Usuario operativo)',
      'Decidir dónde y con qué distribuidor cargar; si la dispersión es alta, conviene dirigir la carga a las estaciones más baratas.')
) AS x (orden, indicador, kpi, tabla_origen, usuario_responsable, decision) USING (indicador);

-- -------------------------------------------------------------------------------------
-- 2. Serie de cada KPI a nivel "sistema" (lo que ve el ejecutivo)
--    ROA, ROE y apalancamiento del sistema se calculan ponderados: Σutilidad / Σactivos, etc.
--    CV del precio: Diésel (DI), nacional, que es el combustible de la flota.
-- -------------------------------------------------------------------------------------
CREATE VIEW bi.v_kpi_serie AS
WITH banca AS (
    SELECT t.anio,
           SUM(f.utilidad) AS utilidad, SUM(f.activos) AS activos,
           SUM(f.pasivos) AS pasivos, SUM(f.patrimonio) AS patrimonio, COUNT(*) AS bancos
    FROM dw.fact_finanzas_banco f
    JOIN dw.dim_tiempo t USING (id_tiempo)
    WHERE f.utilidad IS NOT NULL AND f.activos IS NOT NULL AND f.pasivos IS NOT NULL AND f.patrimonio IS NOT NULL
    GROUP BY t.anio
), serie AS (
    SELECT 'ROA' AS indicador, make_date(anio, 12, 31) AS fecha, anio::TEXT AS periodo,
           utilidad / NULLIF(activos, 0) * 100 AS valor FROM banca
    UNION ALL
    SELECT 'ROE', make_date(anio, 12, 31), anio::TEXT, utilidad / NULLIF(patrimonio, 0) * 100 FROM banca
    UNION ALL
    SELECT 'APALANCAMIENTO', make_date(anio, 12, 31), anio::TEXT, pasivos / NULLIF(patrimonio, 0) FROM banca
    UNION ALL
    SELECT indicador, make_date(anio, 12, 31), anio::TEXT, valor
    FROM mart.kpi_anual
    WHERE indicador IN ('PCT_ERNC_CAPACIDAD', 'COBERTURA_EXPORTADORA') AND institucion = 'NACIONAL'
    UNION ALL
    SELECT 'CV_PRECIO_COMBUSTIBLE', fecha, to_char(fecha, 'YYYY-MM-DD'), cv_pct
    FROM mart.kpi_precio_combustible
    WHERE region = 'NACIONAL' AND codigo = 'DI'
)
SELECT f.orden, s.indicador, f.kpi, s.fecha, s.periodo, EXTRACT(YEAR FROM s.fecha)::INT AS anio,
       ROUND(s.valor::NUMERIC, 2) AS valor, f.meta, f.umbral_rojo, f.unidad,
       CASE
           WHEN s.valor IS NULL THEN 'sin dato'
           WHEN f.mayor_es_mejor AND s.valor >= f.meta THEN 'verde'
           WHEN f.mayor_es_mejor AND s.valor < f.umbral_rojo THEN 'rojo'
           WHEN NOT f.mayor_es_mejor AND s.valor <= f.meta THEN 'verde'
           WHEN NOT f.mayor_es_mejor AND s.valor > f.umbral_rojo THEN 'rojo'
           ELSE 'amarillo'
       END AS semaforo
FROM serie s
JOIN bi.v_kpi_ficha f USING (indicador);

-- -------------------------------------------------------------------------------------
-- 3. Estado actual: último periodo de cada KPI, con el anterior y la variación
-- -------------------------------------------------------------------------------------
CREATE VIEW bi.v_kpi_estado AS
WITH s AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY indicador ORDER BY fecha DESC) AS rn,
           LEAD(valor) OVER (PARTITION BY indicador ORDER BY fecha DESC) AS valor_anterior,
           LEAD(periodo) OVER (PARTITION BY indicador ORDER BY fecha DESC) AS periodo_anterior
    FROM bi.v_kpi_serie
    WHERE valor IS NOT NULL
)
SELECT s.orden, s.indicador, s.kpi, s.periodo, s.valor, s.unidad, s.meta, s.umbral_rojo,
       s.periodo_anterior, s.valor_anterior, s.valor - s.valor_anterior AS variacion,
       CASE s.semaforo WHEN 'verde' THEN '🟢 En meta' WHEN 'amarillo' THEN '🟡 Alerta'
                       WHEN 'rojo' THEN '🔴 Fuera de umbral' ELSE '⚪ Sin dato' END AS estado,
       s.semaforo,
       f.usuario_responsable
FROM s
JOIN bi.v_kpi_ficha f USING (indicador)
WHERE s.rn = 1;

-- -------------------------------------------------------------------------------------
-- 4. KPIs CMF por banco y año (Analysis) y cuentas que los respaldan (Reporting)
-- -------------------------------------------------------------------------------------
CREATE VIEW bi.v_kpi_banco_anual AS
SELECT k.indicador, f.kpi, k.institucion AS codigo_banco, b.nombre AS banco, k.anio,
       make_date(k.anio, 12, 31) AS fecha,
       ROUND(k.valor, 2) AS valor, ROUND(k.variacion_anual, 2) AS variacion_anual, k.semaforo,
       f.meta, f.umbral_rojo, f.unidad, k.fecha_calculo
FROM mart.kpi_anual k
JOIN bi.v_kpi_ficha f USING (indicador)
JOIN dw.dim_banco b ON b.id_banco = k.institucion
WHERE k.indicador IN ('ROA', 'ROE', 'APALANCAMIENTO');

CREATE VIEW bi.v_finanzas_banco AS
SELECT t.anio, f.id_banco AS codigo_banco, b.nombre AS banco,
       f.activos, f.pasivos, f.patrimonio, f.utilidad,
       ROUND(f.utilidad / NULLIF(f.activos, 0) * 100, 2) AS roa_pct,
       ROUND(f.utilidad / NULLIF(f.patrimonio, 0) * 100, 2) AS roe_pct,
       ROUND(f.pasivos / NULLIF(f.patrimonio, 0), 2) AS apalancamiento_veces
FROM dw.fact_finanzas_banco f
JOIN dw.dim_tiempo t USING (id_tiempo)
JOIN dw.dim_banco b USING (id_banco);

-- -------------------------------------------------------------------------------------
-- 5. Energía: capacidad instalada y comercio exterior
-- -------------------------------------------------------------------------------------
CREATE VIEW bi.v_ernc_anual AS
SELECT anio,
       ROUND(MAX(valor) FILTER (WHERE indicador = 'CAPACIDAD_ACUMULADA'), 1) AS mw_total_acumulado,
       ROUND(MAX(valor) FILTER (WHERE indicador = 'PCT_ERNC_CAPACIDAD'), 2) AS pct_ernc
FROM mart.v_serie_cne_anual
WHERE indicador IN ('CAPACIDAD_ACUMULADA', 'PCT_ERNC_CAPACIDAD')
GROUP BY anio;

CREATE VIEW bi.v_capacidad_tecnologia AS
SELECT t.anio AS anio_servicio, d.tecnologia, d.clasificacion,
       CASE WHEN d.es_renovable THEN 'Renovable' ELSE 'No renovable' END AS renovable,
       r.nombre AS region, f.potencia_neta_mw, f.unidades
FROM dw.fact_capacidad f
JOIN dw.dim_tiempo t USING (id_tiempo)
JOIN dw.dim_tecnologia d USING (id_tecnologia)
JOIN dw.dim_region r USING (id_region);

CREATE VIEW bi.v_comercio_anual AS
SELECT anio,
       ROUND(MAX(valor) FILTER (WHERE indicador = 'IMPORTACIONES'), 0) AS importaciones_kn,
       ROUND(MAX(valor) FILTER (WHERE indicador = 'EXPORTACIONES'), 0) AS exportaciones_kn,
       ROUND(MAX(valor) FILTER (WHERE indicador = 'COBERTURA_EXPORTADORA'), 2) AS cobertura_pct
FROM mart.v_serie_cne_anual
WHERE indicador IN ('IMPORTACIONES', 'EXPORTACIONES', 'COBERTURA_EXPORTADORA')
GROUP BY anio;

CREATE VIEW bi.v_comercio_mensual AS
SELECT t.fecha AS cierre_mes, t.anio, t.mes,
       CASE f.flujo WHEN 'I' THEN 'Importación' ELSE 'Exportación' END AS flujo,
       p.producto, f.cantidad_kn, f.cif
FROM dw.fact_comercio_exterior f
JOIN dw.dim_tiempo t USING (id_tiempo)
JOIN dw.dim_producto p USING (id_producto);

-- -------------------------------------------------------------------------------------
-- 6. Precios de combustibles
-- -------------------------------------------------------------------------------------
CREATE VIEW bi.v_precio_resumen AS
SELECT fecha, codigo AS combustible, unidad, region, n_estaciones,
       precio_promedio, precio_mediana, precio_min, precio_max, cv_pct, brecha_pct, semaforo
FROM mart.kpi_precio_combustible;

CREATE VIEW bi.v_precio_estacion AS
SELECT t.fecha, f.codigo_estacion, d.marca AS distribuidor, r.nombre AS region,
       c.codigo AS combustible, c.unidad, f.precio, f.fecha_actualizacion,
       ROUND((f.precio / AVG(f.precio) OVER (PARTITION BY t.fecha, c.codigo, r.id_region) - 1) * 100, 2)
           AS dif_vs_promedio_region_pct
FROM dw.fact_precio_combustible f
JOIN dw.dim_tiempo t USING (id_tiempo)
JOIN dw.dim_combustible c USING (id_combustible)
JOIN dw.dim_region r USING (id_region)
JOIN dw.dim_distribuidor d USING (id_distribuidor);

CREATE VIEW bi.v_participacion_distribuidor AS
SELECT fecha, marca AS distribuidor, n_estaciones, participacion_pct, hhi_mercado
FROM mart.participacion_distribuidor;

-- -------------------------------------------------------------------------------------
-- 7. Trazabilidad: auditoría del ETL y última carga
-- -------------------------------------------------------------------------------------
CREATE VIEW bi.v_auditoria_etl AS
SELECT dag_id, run_id, task_id, intento, fuente, capa, estado,
       filas_leidas, filas_cargadas, filas_rechazadas, pct_nulos,
       inicio AT TIME ZONE 'America/Santiago' AS inicio_chile,
       fin AT TIME ZONE 'America/Santiago' AS fin_chile,
       duracion_s, mensaje
FROM audit.etl_audit;

CREATE VIEW bi.v_ultima_carga AS
SELECT MAX(fecha_calculo) AT TIME ZONE 'America/Santiago' AS ultima_actualizacion_kpis,
       COUNT(*) AS filas_kpi_anual
FROM mart.kpi_anual;

-- -------------------------------------------------------------------------------------
-- 8. Usuario de solo lectura para Metabase: solo ve el esquema bi
-- -------------------------------------------------------------------------------------
-- Usuario y clave se leen del entorno (.env): no quedan escritos aquí.
\getenv bi_user BI_DB_USER
\getenv bi_password BI_DB_PASSWORD
SELECT format('CREATE ROLE %I LOGIN', :'bi_user')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'bi_user') \gexec
SELECT format('ALTER ROLE %I LOGIN PASSWORD %L', :'bi_user', :'bi_password') \gexec

GRANT USAGE ON SCHEMA bi TO :"bi_user";
GRANT SELECT ON ALL TABLES IN SCHEMA bi TO :"bi_user";
ALTER DEFAULT PRIVILEGES IN SCHEMA bi GRANT SELECT ON TABLES TO :"bi_user";

SELECT 'Vistas bi creadas: ' || COUNT(*) AS resultado
FROM information_schema.views WHERE table_schema = 'bi';
