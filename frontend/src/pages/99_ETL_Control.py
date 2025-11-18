import streamlit as st
import requests
import os

API_URL = os.getenv("API_URL", "http://api:8000")

st.set_page_config(page_title="Control ETL", page_icon="⚙️", layout="wide")
st.title("⚙️ Control y Monitoreo del ETL – SQL Server → PostgreSQL")


# =========================================================
# Función: obtener estado del ETL
# =========================================================
def obtener_estado_etl():
    try:
        resp = requests.get(f"{API_URL}/api/etl/status", timeout=20)
        if resp.status_code == 200:
            return resp.json()
    except Exception as e:
        st.error(f"Error obteniendo estado del ETL: {e}")
    return None


# =========================================================
# Función: ejecutar ETL con streaming (SSE)
# =========================================================
def ejecutar_etl_con_stream():
    st.session_state["etl_logs"] = ""

    try:
        with requests.get(f"{API_URL}/api/etl/run/stream", stream=True) as resp:
            if resp.status_code != 200:
                st.error(f"Error llamando al ETL: {resp.text}")
                return

            log_box = st.empty()

            for line in resp.iter_lines():
                if line:
                    texto = line.decode("utf-8")

                    if texto.startswith("data: "):
                        texto = texto.replace("data: ", "")

                    st.session_state["etl_logs"] += texto + "\n"
                    log_box.code(st.session_state["etl_logs"], language="bash")

    except Exception as e:
        st.error(f"Error durante ejecución del ETL: {e}")


# =========================================================
# Layout del Panel
# =========================================================
col1, col2 = st.columns([1, 2])


# ---------------- EMPANELADO DE ESTADO -------------------
with col1:
    st.subheader("📊 Estado Actual del ETL")

    estado = obtener_estado_etl()

    if estado:
        st.metric("Última ejecución", estado.get("last_run", "N/D"))
        st.metric("Modo", estado.get("mode", "N/D"))
        st.metric("Nuevos registros", estado.get("new_rows", 0))
        st.metric("Estado", estado.get("status", "unknown"))

        if estado.get("error"):
            st.error(f"⚠️ Error previo: {estado['error']}")
    else:
        st.warning("No se pudo obtener el estado del ETL.")


# ---------------- CONTROL DE EJECUCIÓN -------------------
with col2:
    st.subheader("🚀 Ejecutar ETL Manual (Con Streaming en vivo)")

    if st.button("▶ Ejecutar ETL ahora"):
        st.info("Ejecutando ETL… (esto puede tardar varios minutos)")
        ejecutar_etl_con_stream()

    if "etl_logs" in st.session_state:
        st.subheader("📜 Logs en vivo")
        st.code(st.session_state["etl_logs"], language="bash")
    else:
        st.info("Los logs aparecerán aquí cuando ejecutes el ETL.")
