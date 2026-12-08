import os
import hvac
import httpx
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine

# Page configuration
st.set_page_config(page_title="Weather Analytics Dashboard", layout="wide")

# 1. Fetch secrets from HashiCorp Vault (cached across reruns)
@st.cache_resource
def get_vault_secrets():
    vault_addr = os.getenv("VAULT_ADDR", "http://127.0.0.1:8200")
    vault_token = os.getenv("VAULT_TOKEN", "root")
    client = hvac.Client(url=vault_addr, token=vault_token)
    response = client.secrets.kv.v2.read_secret_version(
        path="weather-app", mount_point="secret"
    )
    return response["data"]["data"]

# 2. Initialize SQLAlchemy Engine
@st.cache_resource
def get_db_engine(secrets):
    db_url = (
        f"postgresql+psycopg2://{secrets['db_user']}:{secrets['db_password']}"
        f"@{secrets['db_host']}:{secrets['db_port']}/{secrets['db_name']}"
    )
    return create_engine(db_url)

secrets = get_vault_secrets()
engine = get_db_engine(secrets)

st.title("Weather Telemetry & Live Forecast Dashboard")

tab_history, tab_live = st.tabs(["Historical Trends (PostgreSQL)", "Live On-Demand Weather (API)"])

# ==========================================
# TAB 1: HISTORICAL DATA (DATABASE-DRIVEN)
# ==========================================
with tab_history:
    st.subheader("Stored Weather Observations")

    if st.button("Refresh Database Records"):
        st.cache_data.clear()

    @st.cache_data(ttl=60)
    def load_historical_data():
        query = """
            SELECT id, city, latitude, longitude, temp_c, humidity, wind_kph, condition, recorded_at
            FROM weather_history
            ORDER BY recorded_at ASC
        """
        return pd.read_sql(query, engine)

    try:
        df = load_historical_data()
    except Exception as e:
        st.error(f"Could not read from PostgreSQL. Have you run ingest.py yet? Details: {e}")
        df = pd.DataFrame()

    if df.empty:
        st.info("No historical records found in PostgreSQL. Run `python ingest.py` to populate data.")
    else:
        df["recorded_at"] = pd.to_datetime(df["recorded_at"])

        # Interactive Filters
        col_filter1, col_filter2, col_filter3 = st.columns(3)
        with col_filter1:
            cities = sorted(df["city"].unique().tolist())
            selected_city = st.selectbox("Select City", cities)
        with col_filter2:
            chart_type = st.selectbox("Chart Visualization", ["Line Chart", "Bar Chart"])
        with col_filter3:
            metric = st.selectbox(
                "Select Metric",
                ["temp_c", "humidity", "wind_kph"],
                format_func=lambda x: {
                    "temp_c": "Temperature (°C)",
                    "humidity": "Humidity (%)",
                    "wind_kph": "Wind Speed (km/h)",
                }[x],
            )

        filtered_df = df[df["city"] == selected_city].copy()

        # Summary KPI Metrics
        latest = filtered_df.iloc[-1]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Latest Temp", f"{latest['temp_c']} °C")
        m2.metric("Humidity", f"{latest['humidity']}%")
        m3.metric("Wind Speed", f"{latest['wind_kph']} km/h")
        m4.metric("Condition", latest["condition"])

        # Customizable Visualization
        chart_data = filtered_df.set_index("recorded_at")[[metric]]
        if chart_type == "Line Chart":
            st.line_chart(chart_data)
        else:
            st.bar_chart(chart_data)

        with st.expander("View Raw Database Records"):
            st.dataframe(filtered_df.sort_values("recorded_at", ascending=False), use_container_width=True)

# ==========================================
# TAB 2: LIVE DATA (DIRECT API FETCH)
# ==========================================
with tab_live:
    st.subheader("Real-Time On-Demand Lookup (No Database Storage)")

    col_input, col_btn = st.columns([3, 1])
    with col_input:
        location_query = st.text_input(
            "Enter City Name or Coordinates (lat,lon)",
            value="Hyderabad",
            placeholder="e.g., Bengaluru or 12.9716,77.5946",
        )
    with col_btn:
        st.write("")
        st.write("")
        fetch_clicked = st.button("Fetch Live Weather", type="primary")

    if fetch_clicked and location_query.strip():
        url = f"{secrets['weather_base_url']}/current.json"
        params = {
            "key": secrets["weather_api_key"],
            "q": location_query.strip(),
            "aqi": "no",
        }
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(url, params=params)
                resp.raise_for_status()
                live_data = resp.json()

            loc = live_data["location"]
            curr = live_data["current"]

            st.success(f"Live Conditions for **{loc['name']}, {loc['region']} ({loc['country']})** — Local Time: {loc['localtime']}")

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Temperature", f"{curr['temp_c']} °C", f"Feels like {curr['feelslike_c']} °C")
            k2.metric("Humidity", f"{curr['humidity']}%")
            k3.metric("Wind", f"{curr['wind_kph']} km/h", curr["wind_dir"])
            k4.metric("Condition", curr["condition"]["text"])

            with st.expander("Inspect Raw JSON Response"):
                st.json(live_data)

        except httpx.HTTPStatusError as e:
            st.error(f"API returned error {e.response.status_code}: {e.response.text}")
        except Exception as e:
            st.error(f"Failed to fetch live weather: {e}")