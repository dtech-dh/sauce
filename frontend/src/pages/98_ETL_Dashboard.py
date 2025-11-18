import streamlit as st
import pandas as pd
import requests
import os
import plotly.express as px
import plotly.graph_objects as go

API_URL = os.getenv("API_URL", "http://api:8000")

st.set_page_config(page_title="ETL Dashboard", page_icon="📈", layout="wide")
st.title("📈 Panel de Control – ETL SQL Server → PostgreSQL")


# =========================================================
# Funciones auxiliares
# =========================================================
def obtener_estado():
    try:
        r = requests.get(f"{API_URL}/api/etl/status", timeout=15)
        return r.json()
    except:
        return None


def obtener_historial():
    try:
        r = requests.get(f"{API_URL}/api/etl/history", timeout=20)
        return pd.DataFrame(r.json())
    except:
        return pd.DataFrame()


# =========================================================
# Lectura de datos
# =========================================================
estado = obtener_estado()
hist = obtener_historial()


# =========================================================
# KPIs principales
# =========================================================
st.subheader("📊 Estado Actual del ETL")

col1, col2, col3, col4 = st.columns(4)

def color_estado(status):
    if status == "success":
        return "🟩 OK"
    if status == "error":
        return "🟥 Error"
    return "🟨 Unknown"

if estado:

    col1.metric("Última ejecución", estado.get("last_run", "N/D"))
    col2.metric("Modo", estado.get("mode", "N/D"))
    col3.metric("Nuevos registros", estado.get("new_rows", 0))
    col4.metric("Estado", color_estado(estado.get("status", "unknown")))

    if estado.get("error"):
        st.error(f"⚠️ Error previo: {estado['error']}")
else:
    st.warning("No se pudo obtener estado del ETL.")


st.markdown("---")

# =========================================================
# Gráfico: Registros nuevos a lo largo del tiempo
# =========================================================
st.subheader("📈 Evolución de registros procesados")

if not hist.empty:
    hist["run_at"] = pd.to_datetime(hist["run_at"])
    hist = hist.sort_values("run_at")

    fig = px.line(
        hist,
        x="run_at",
        y="new_rows",
        markers=True,
        title="Registros nuevos por ejecución",
    )
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("No hay datos en el histórico del ETL.")

st.markdown("---")

# =========================================================
# Gráfico: tipos de ejecución (full vs incremental)
# =========================================================
st.subheader("📊 Frecuencia por modo de ejecución")

if not hist.empty:
    fig2 = px.histogram(
        hist,
        x="mode",
        color="mode",
        title="Distribución de ejecuciones: FULL vs INCREMENTAL",
    )
    st.plotly_chart(fig2, use_container_width=True)
else:
    st.info("No hay datos disponibles.")

st.markdown("---")

# =========================================================
# Tabla detallada
# =========================================================
st.subheader("📋 Registro detallado del histórico")

if not hist.empty:
    st.dataframe(hist, use_container_width=True)
else:
    st.info("No hay registros históricos disponibles.")
