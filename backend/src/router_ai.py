import os
import time
import logging
import psycopg2
from fastapi import FastAPI, Body, Response  # type: ignore
from fastapi.responses import JSONResponse  # type: ignore
from analyzer_ai import analyze_query
from dotenv import load_dotenv
from prometheus_client import Counter, Histogram, generate_latest  # type: ignore
from memory_manager import MemoryManager  # 🧠 Memoria persistente en DB

from router_etl import router as etl_router

# =====================================================
# ⚙️ Configuración base
# =====================================================
load_dotenv()

POSTGRES_CONFIG = {
    "host": os.getenv("POSTGRES_HOST", "db"),
    "port": os.getenv("POSTGRES_PORT", "5432"),
    "database": os.getenv("POSTGRES_DB"),
    "user": os.getenv("POSTGRES_USER"),
    "password": os.getenv("POSTGRES_PASSWORD"),
}

app = FastAPI(title="Sauce Backend - MCP + IA")
app.include_router(etl_router, prefix="/etl")  # Incluir rutas ETL
memory = MemoryManager()

# Prometheus metrics
REQS = Counter("quebracho_requests_total", "Total de requests", ["route"])
LAT = Histogram("quebracho_latency_seconds", "Latencia por endpoint", ["route"])


@app.middleware("http")
async def metrics_middleware(request, call_next):
    route = request.url.path
    REQS.labels(route=route).inc()
    start = time.time()
    response = await call_next(request)
    LAT.labels(route=route).observe(time.time() - start)
    return response


# =====================================================
# 💬 CHAT ENDPOINT
# =====================================================
@app.post("/chat")
async def chat(req: dict = Body(...)):
    """Chat principal con IA + Postgres + memoria persistente."""
    prompt = req.get("prompt", "").strip()
    user_id = req.get("user_id", "anon")

    if not prompt:
        return JSONResponse(status_code=400, content={"error": "Prompt vacío"})

    logging.info(f"💬 ({user_id}) Pregunta: {prompt}")

    try:
        # Recuperar contexto previo
        context = memory.get_recent_context(user_id)

        # Analizar con IA y ejecutar consulta
        result = await analyze_query(prompt, context=context)

        # Guardar interacción
        memory.save_interaction(
            user_id=user_id,
            prompt=prompt,
            response=result.get("response", ""),
            sql=result.get("sql", ""),
            resumen=result.get("plan", ""),
        )

        logging.info(f"✅ ({user_id}) SQL ejecutada: {result.get('sql')}")
        return {
            "user_id": user_id,
            "sql": result.get("sql"),
            "response": result.get("response"),
            "plan": result.get("plan"),
            "context_len": len(context) + 1,
        }

    except Exception as e:
        logging.error(f"❌ Error en /chat ({user_id}): {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


# =====================================================
# 🧠 CONTEXTO ACTUAL (últimas interacciones)
# =====================================================
@app.get("/context/{user_id}")
def get_context(user_id: str):
    """Devuelve las últimas interacciones recientes de un usuario."""
    try:
        data = memory.get_recent_context(user_id, limit=10)
        return {"user_id": user_id, "context": data}
    except Exception as e:
        logging.error(f"❌ Error al obtener contexto ({user_id}): {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.delete("/context/{user_id}")
def clear_context(user_id: str):
    """Limpia el historial conversacional de un usuario."""
    try:
        memory.clear_context(user_id)
        logging.info(f"🧹 Contexto de {user_id} eliminado correctamente.")
        return {"status": "ok", "msg": f"Contexto de {user_id} eliminado"}
    except Exception as e:
        logging.error(f"❌ Error al limpiar contexto ({user_id}): {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


# =====================================================
# 🕓 HISTORIAL COMPLETO
# =====================================================
@app.get("/history/{user_id}")
def get_history(user_id: str, limit: int = 25):
    """
    Devuelve el historial completo de conversación del usuario.
    Incluye prompt, respuesta, SQL y timestamp.
    """
    try:
        history = memory.get_recent_context(user_id=user_id, limit=limit)
        if not history:
            return {"user_id": user_id, "history": []}
        return {"user_id": user_id, "history": history}
    except Exception as e:
        logging.error(f"❌ Error en /history/{user_id}: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


# =====================================================
# 🧭 HEALTHCHECK
# =====================================================
@app.get("/ping")
def ping():
    return {"status": "ok", "msg": "Backend MCP + IA activo"}


# =====================================================
# 📅 FECHA DE ÚLTIMA ACTUALIZACIÓN
# =====================================================
@app.get("/last")
def ultima_actualizacion():
    """Devuelve la fecha máxima registrada en la tabla 'ventas'."""
    try:
        conn = psycopg2.connect(**POSTGRES_CONFIG)
        cur = conn.cursor()
        cur.execute('SELECT MAX(fecha) FROM ventas;')
        result = cur.fetchone()
        conn.close()

        ultima_fecha = result[0].strftime("%Y-%m-%d") if result and result[0] else None
        logging.info(f"📅 Última fecha de datos: {ultima_fecha}")

        return {
            "status": "ok",
            "ultima_actualizacion": ultima_fecha,
            "descripcion": "Fecha más reciente encontrada en la tabla de ventas",
        }
    except Exception as e:
        logging.error(f"❌ Error al obtener última actualización: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


# =====================================================
# 📊 MÉTRICAS (Prometheus)
# =====================================================
@app.get("/metrics")
def metrics():
    """Endpoint compatible con Prometheus."""
    return Response(generate_latest(), media_type="text/plain")

@app.get("/metrics/usage")
def metrics_usage():
    """Estadísticas de uso del chat por usuario y día."""
    try:
        conn = psycopg2.connect(**POSTGRES_CONFIG)
        cur = conn.cursor()

        # Total de interacciones por usuario
        cur.execute("""
            SELECT user_id, COUNT(*) AS total
            FROM chat_memory
            GROUP BY user_id
            ORDER BY total DESC;
        """)
        usuarios = cur.fetchall()

        # Consultas por día
        cur.execute("""
            SELECT DATE(timestamp) AS fecha, COUNT(*) AS total
            FROM chat_memory
            GROUP BY fecha
            ORDER BY fecha DESC
            LIMIT 30;
        """)
        por_dia = cur.fetchall()

        # Top 5 preguntas más comunes
        cur.execute("""
            SELECT LOWER(TRIM(prompt)) AS pregunta, COUNT(*) AS repeticiones
            FROM chat_memory
            GROUP BY pregunta
            ORDER BY repeticiones DESC
            LIMIT 5;
        """)
        top5 = cur.fetchall()

        conn.close()

        return {
            "status": "ok",
            "usuarios": [{"user": u, "total": t} for u, t in usuarios],
            "por_dia": [{"fecha": str(f), "total": t} for f, t in por_dia],
            "top5": [{"prompt": p, "repeticiones": r} for p, r in top5],
        }

    except Exception as e:
        logging.error(f"❌ Error en /metrics/usage: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})

# 💬 CHAT ENDPOINT (con memoria extendida)
@app.post("/chat")
async def chat(req: dict = Body(...)):
    """
    Chat principal con IA + Postgres + memoria extendida persistente.
    Recupera las últimas interacciones del usuario y las reintegra en la conversación.
    """
    prompt = req.get("prompt", "").strip()
    user_id = req.get("user_id", "anon")

    if not prompt:
        return JSONResponse(status_code=400, content={"error": "Prompt vacío"})

    logging.info(f"💬 ({user_id}) Pregunta: {prompt}")

    try:
        # 🧠 Recuperar contexto previo desde DB (últimas 10 interacciones)
        context = memory.get_recent_context(user_id)

        # 🔍 Analizar y ejecutar con IA
        result = await analyze_query(prompt, context=context)

        # 💾 Guardar nueva interacción en la memoria persistente
        memory.save_interaction(
            user_id=user_id,
            prompt=prompt,
            response=result.get("response", ""),
            sql=result.get("sql", ""),
            resumen=result.get("plan", ""),
        )

        logging.info(f"✅ ({user_id}) SQL ejecutada: {result.get('sql')}")
        return {
            "user_id": user_id,
            "sql": result.get("sql"),
            "response": result.get("response"),
            "plan": result.get("plan"),
            "context_len": len(context) + 1,
        }

    except Exception as e:
        logging.error(f"❌ Error en /chat ({user_id}): {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})
