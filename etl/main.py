import pandas as pd
import hashlib
from sqlalchemy import create_engine, text, Table, MetaData
from sqlalchemy.dialects.postgresql import insert as pg_insert
import os
from datetime import datetime, timedelta
import time
import traceback
import json

# =====================================================
#   CONEXIONES
# =====================================================

MSSQL_HOST = os.getenv("SQL_HOST")
MSSQL_USER = os.getenv("SQL_USER")
MSSQL_PASS = os.getenv("SQL_PASSWORD")
MSSQL_DB   = os.getenv("SQL_DATABASE")

mssql_engine = create_engine(
    f"mssql+pyodbc://{MSSQL_USER}:{MSSQL_PASS}@{MSSQL_HOST}/{MSSQL_DB}?driver=ODBC+Driver+17+for+SQL+Server",
    fast_executemany=True
)

PG_HOST = os.getenv("POSTGRES_HOST")
PG_USER = os.getenv("POSTGRES_USER")
PG_PASS = os.getenv("POSTGRES_PASSWORD")
PG_DB   = os.getenv("POSTGRES_DB")
PG_PORT = os.getenv("POSTGRES_PORT", "5432")

pg_engine = create_engine(
    f"postgresql://{PG_USER}:{PG_PASS}@{PG_HOST}:{PG_PORT}/{PG_DB}"
)

TABLE = "dh_produccion_diaria"
ORIGEN = "dbo.DHGranosGE"

STATUS_FILE = "/app/etl_status.json"

CHUNK_MSSQL = 20000   # lectura desde SQL Server
CHUNK_PG    = 2000    # upsert a PostgreSQL


# =====================================================
#   UTILIDADES
# =====================================================

def save_status(status: dict):
    try:
        with open(STATUS_FILE, "w") as f:
            json.dump(status, f, indent=4)
    except:
        pass


def calcular_hash(row):
    cadena = "|".join([
        str(row["transaccion_id"] or ""),
        str(row["mes_fecha"] or ""),
        str(row["fecha"] or ""),
        str(row["transaccion_subtipo"] or ""),
        str(row["familia"] or ""),
        str(row["subfamilia"] or ""),
        str(row["producto"] or ""),
        str(row["cantidad_consumo"] or ""),
        str(row["cantidad_elab"] or ""),
        str(row["linea_produccion"] or "")
    ])
    return hashlib.sha256(cadena.encode("utf-8")).hexdigest()


def tabla_vacia():
    try:
        r = pd.read_sql(f"SELECT COUNT(*) AS n FROM {TABLE}", pg_engine)
        return r["n"].iloc[0] == 0
    except:
        return True


# =====================================================
#   UPSERT POR CHUNK
# =====================================================

def upsert_dataframe(df):
    metadata = MetaData()
    table = Table(TABLE, metadata, autoload_with=pg_engine)

    with pg_engine.begin() as conn:
        for i in range(0, len(df), CHUNK_PG):
            chunk = df.iloc[i:i+CHUNK_PG]
            registros = chunk.to_dict(orient="records")

            stmt = pg_insert(table).values(registros)

            update_cols = {
                c.name: stmt.excluded[c.name]
                for c in table.columns
                if c.name not in ["id_hash", "updated_at"]
            }

            upsert_stmt = stmt.on_conflict_do_update(
                index_elements=["id_hash"],
                set_=update_cols
            )

            conn.execute(upsert_stmt)


# =====================================================
#   PROCESAR CHUNK MSSQL
# =====================================================

def procesar_chunk(df_raw):

    df_raw.columns = [
        "transaccion_id",
        "mes_fecha",
        "fecha",
        "transaccion_subtipo",
        "familia",
        "subfamilia",
        "producto",
        "cantidad_consumo",
        "cantidad_elab",
        "linea_produccion"
    ]

    df_raw["fecha"] = pd.to_datetime(df_raw["fecha"], errors="coerce")
    df_raw["cantidad_consumo"] = df_raw["cantidad_consumo"].astype(float)
    df_raw["cantidad_elab"] = df_raw["cantidad_elab"].astype(float)

    df_raw["id_hash"] = df_raw.apply(calcular_hash, axis=1)

    return df_raw


# =====================================================
#   ETL PRINCIPAL
# =====================================================

def run_etl():

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print("=== Ejecutando ETL ===", flush=True)

    status = {
        "last_run": now,
        "mode": None,
        "new_rows": 0,
        "status": "success",
        "error": None
    }

    primera_vez = tabla_vacia()

    # --------------------------
    # FULL LOAD
    # --------------------------
    if primera_vez:
        status["mode"] = "full"
        print("Tabla vacía → CARGA COMPLETA (con paginación TOP)", flush=True)

        query_base = f"""
        SELECT
            Transaccionid,
            Mesfecha,
            Fecha,
            Transaccionsubtiponombre,
            Familia,
            Subfamilia,
            Producto,
            Cantidadconsumo,
            Cantidadelab,
            lineaproduccion
        FROM {ORIGEN}
        WHERE 1 = 1
        """

    # --------------------------
    # INCREMENTAL
    # --------------------------
    else:
        status["mode"] = "incremental"
        fecha_limite = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")

        print(f"Carga incremental → desde {fecha_limite}", flush=True)

        query_base = f"""
        SELECT
            Transaccionid,
            Mesfecha,
            Fecha,
            Transaccionsubtiponombre,
            Familia,
            Subfamilia,
            Producto,
            Cantidadconsumo,
            Cantidadelab,
            lineaproduccion
        FROM {ORIGEN}
        WHERE Fecha >= '{fecha_limite}'
        """

    # --------------------------
    # HASHES EXISTENTES
    # --------------------------
    try:
        existing = pd.read_sql(f"SELECT id_hash FROM {TABLE}", pg_engine)
        existing_set = set(existing["id_hash"].tolist())
    except:
        existing_set = set()

    nuevos_total = 0

    # =====================================================
    #     KEYSET PAGINATION 100% COMPATIBLE
    # =====================================================

    ultimo_id = 0
    batch = 0

    while True:

        # Construimos la query sin OFFSET ni FETCH
        query = f"""
        {query_base}
        AND Transaccionid > {ultimo_id}
        ORDER BY Transaccionid
        """

        # Inyectamos el TOP dinámicamente
        query = query.replace(
            "SELECT\n            Transaccionid,",
            f"SELECT TOP {CHUNK_MSSQL}\n            Transaccionid,"
        )

        df_raw = pd.read_sql(query, mssql_engine)

        if df_raw.empty:
            print("No hay más datos para procesar.")
            break

        batch += 1
        print(f"Procesando batch #{batch} (Transaccionid > {ultimo_id})", flush=True)

        df_proc = procesar_chunk(df_raw)

        ultimo_id = df_proc["transaccion_id"].max()

        df_nuevos = df_proc[~df_proc["id_hash"].isin(existing_set)]

        if not df_nuevos.empty:
            upsert_dataframe(df_nuevos)
            nuevos_total += len(df_nuevos)
            existing_set.update(df_nuevos["id_hash"].tolist())

    status["new_rows"] = nuevos_total

    print(f"ETL finalizado. Nuevos registros insertados/actualizados: {nuevos_total}", flush=True)
    save_status(status)

    # Guardar histórico en la base
    try:
        with pg_engine.begin() as conn:
            conn.execute(
                text("""
                INSERT INTO etl_history (run_at, mode, new_rows, status, error)
                VALUES (NOW(), :mode, :new_rows, :status, :error)
                """),
                status
            )
    except Exception as e:
        print("No se guardó etl_history:", e, flush=True)


# =====================================================
#   LOOP RESIDENTE
# =====================================================

INTERVALO_SEGUNDOS = 4 * 60 * 60

if __name__ == "__main__":

    print("Iniciando servicio ETL residente...", flush=True)

    while True:
        try:
            run_etl()

        except Exception as e:
            print("ERROR EN ETL:", e, flush=True)
            print(traceback.format_exception(type(e), e, e.__traceback__), flush=True)

        print(f"Durmiendo {INTERVALO_SEGUNDOS/3600} horas...", flush=True)
        time.sleep(INTERVALO_SEGUNDOS)
