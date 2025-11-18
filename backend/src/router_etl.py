# router_etl.py

import json
import os
import subprocess
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
import subprocess
import time

router = APIRouter()

STATUS_FILE = "/app/etl_status.json"
ETL_SCRIPT = "/etl/main.py"   # ruta desde el contenedor backend hacia el contenedor ETL


# =========================================================
# 📊 ESTADO DEL ETL
# =========================================================
@router.get("/etl/status")
async def etl_status():
    if not os.path.exists(STATUS_FILE):
        return {
            "last_run": None,
            "mode": None,
            "new_rows": 0,
            "status": "unknown",
            "error": "Status file not found"
        }

    try:
        with open(STATUS_FILE, "r") as f:
            return json.load(f)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error leyendo status: {e}")


# =========================================================
# 🚀 EJECUCIÓN MANUAL DEL ETL
# =========================================================
@router.post("/etl/run")
async def etl_run():
    """
    Dispara el ETL manualmente desde el backend.
    Ejecuta el proceso en segundo plano sin bloquear el backend.
    """

    if not os.path.exists(ETL_SCRIPT):
        raise HTTPException(
            status_code=500,
            detail=f"No se encontró el script ETL en {ETL_SCRIPT}"
        )

    try:
        # Ejecutar el ETL como proceso externo
        subprocess.Popen(
            ["python3", ETL_SCRIPT],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )

        return {
            "status": "ok",
            "msg": "ETL ejecutándose en segundo plano",
            "script": ETL_SCRIPT
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# =========================================================
# 🚀 STREAMING DEL ETL EN VIVO (SSE)
# =========================================================


@router.get("/etl/run/stream")
async def etl_run_stream():
    """
    Ejecuta el ETL y transmite en vivo los logs línea por línea.
    Ideal para frontends, dashboards o monitoreo en tiempo real.
    """

    if not os.path.exists(ETL_SCRIPT):
        raise HTTPException(
            status_code=500,
            detail=f"No se encontró el script ETL en {ETL_SCRIPT}"
        )

    def stream_etl():
        # Ejecutamos el proceso con salida en vivo
        process = subprocess.Popen(
            ["python3", ETL_SCRIPT],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )

        # Enviar línea por línea
        for line in process.stdout:
            yield f"data: {line.rstrip()}\n\n"
            time.sleep(0.05)

        # Esperar a que termine
        process.wait()

        yield "data: --- ETL finalizado ---\n\n"

    return StreamingResponse(stream_etl(), media_type="text/event-stream")

@router.get("/etl/history")
async def etl_history():
    """Devuelve el histórico de ejecuciones del ETL."""
    try:
        import psycopg2
        conn = psycopg2.connect(
            host=os.getenv("POSTGRES_HOST"),
            port=os.getenv("POSTGRES_PORT"),
            database=os.getenv("POSTGRES_DB"),
            user=os.getenv("POSTGRES_USER"),
            password=os.getenv("POSTGRES_PASSWORD")
        )
        cur = conn.cursor()
        cur.execute("""
            SELECT run_at, mode, new_rows, status, error
            FROM etl_history
            ORDER BY run_at DESC
            LIMIT 200;
        """)
        rows = cur.fetchall()
        conn.close()

        return [{
            "run_at": str(r[0]),
            "mode": r[1],
            "new_rows": r[2],
            "status": r[3],
            "error": r[4]
        } for r in rows]

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
