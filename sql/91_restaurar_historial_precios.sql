-- =====================================================================================
-- Opcional, DESPUÉS de la demo: devuelve a dw las fotos diarias de precios anteriores al reset.
-- La API de la CNE solo entrega el precio vigente, así que el historial existe únicamente en
-- lo que se acumuló día a día. Luego hay que volver a correr indicadores_gestion para que
-- mart recalcule la dispersión de todas las fechas.
-- =====================================================================================
\set ON_ERROR_STOP on

INSERT INTO dw.fact_precio_combustible
SELECT * FROM respaldo_e3.dw__fact_precio_combustible
ON CONFLICT (id_tiempo, codigo_estacion, id_combustible) DO NOTHING;

INSERT INTO audit.etl_audit
SELECT * FROM respaldo_e3.audit__etl_audit
ON CONFLICT (id_audit) DO NOTHING;

SELECT 'Fechas con precios en dw: ' || COUNT(DISTINCT id_tiempo) AS resultado
FROM dw.fact_precio_combustible;
