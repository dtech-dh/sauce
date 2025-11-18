CREATE OR REPLACE VIEW vw_produccion_resumen_diario AS
SELECT
    fecha::date AS fecha,
    familia,
    subfamilia,
    producto,
    SUM(cantidad_consumo) AS total_consumo,
    SUM(cantidad_elab) AS total_elaborado,
    COUNT(*) AS cantidad_registros,
    MIN(linea_produccion) AS linea_produccion
FROM dh_produccion_diaria
GROUP BY
    fecha::date,
    familia,
    subfamilia,
    producto
ORDER BY fecha::date DESC;

CREATE OR REPLACE VIEW vw_produccion_trend_mensual AS
SELECT
    DATE_TRUNC('month', fecha) AS mes,
    familia,
    subfamilia,
    SUM(cantidad_elab) AS total_elaborado,
    SUM(cantidad_consumo) AS total_consumo,
    COUNT(*) AS registros
FROM dh_produccion_diaria
GROUP BY
    DATE_TRUNC('month', fecha),
    familia,
    subfamilia
ORDER BY mes DESC;

CREATE OR REPLACE VIEW vw_produccion_30dias AS
SELECT *
FROM dh_produccion_diaria
WHERE
    fecha >= NOW() - INTERVAL '30 days'
ORDER BY fecha DESC;