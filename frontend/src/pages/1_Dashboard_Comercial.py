import streamlit as st
import pandas as pd
import requests
import os
import plotly.express as px

API_URL = os.getenv("API_URL", "http://api:8000")

st.set_page_config(page_title="Dashboard Comercial", page_icon="📊", layout="wide")
st.title("📊 Dashboard Comercial – MCP Data")

# =============================
# Funciones auxiliares
# =============================
@st.cache_data(ttl=900)
def obtener_datos(sql: str):
    """Ejecuta una consulta simple al backend MCP."""
    try:
        resp = requests.post(f"{API_URL}/chat", json={"prompt": sql, "user_id": "dashboard"})
        if resp.status_code == 200:
            data = resp.json()
            return pd.DataFrame(data.get("plan", {}).get("data_preview", []))
    except Exception as e:
        st.warning(f"No se pudo obtener datos: {e}")
    return pd.DataFrame()

# =============================
# Layout de columnas
# =============================
col1, col2 = st.columns(2)

with col1:
    st.subheader("🏆 Top 10 clientes por monto")
    df_clientes = obtener_datos(
        "SELECT cliente, SUM(monto) AS total FROM ventas GROUP BY cliente ORDER BY total DESC LIMIT 10"
    )
    if not df_clientes.empty:
        fig1 = px.bar(df_clientes, x="cliente", y="total", text_auto=".2s")
        st.plotly_chart(fig1, use_container_width=True)
    else:
        st.info("Sin datos disponibles.")

with col2:
    st.subheader("💼 Top 10 vendedores por cantidad de ventas")
    df_vendedores = obtener_datos(
        "SELECT vendedor, COUNT(*) AS cantidad FROM ventas GROUP BY vendedor ORDER BY cantidad DESC LIMIT 10"
    )
    if not df_vendedores.empty:
        fig2 = px.bar(df_vendedores, x="vendedor", y="cantidad", text_auto=".2s", color="vendedor")
        st.plotly_chart(fig2, use_container_width=True)
    else:
        st.info("Sin datos disponibles.")

# =============================
# Evolución temporal
# =============================
st.subheader("📈 Evolución mensual de ventas")
df_evolucion = obtener_datos(
    "SELECT TO_CHAR(fecha, 'YYYY-MM') AS mes, SUM(monto) AS total FROM ventas GROUP BY mes ORDER BY mes ASC"
)
if not df_evolucion.empty:
    fig3 = px.line(df_evolucion, x="mes", y="total", markers=True)
    st.plotly_chart(fig3, use_container_width=True)
else:
    st.info("Sin datos históricos disponibles.")
