CREATE TABLE dh_produccion_diaria (
    id_hash TEXT PRIMARY KEY,
    transaccion_id BIGINT,
    mes_fecha TEXT,
    fecha TIMESTAMP,
    transaccion_subtipo TEXT,
    familia TEXT,
    subfamilia TEXT,
    producto TEXT,
    cantidad_consumo NUMERIC,
    cantidad_elab NUMERIC,
    linea_produccion TEXT,
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS etl_history (
    id SERIAL PRIMARY KEY,
    run_at TIMESTAMP NOT NULL,
    mode VARCHAR(20),
    new_rows INT,
    status VARCHAR(20),
    error TEXT
);