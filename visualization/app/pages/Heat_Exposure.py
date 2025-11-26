import streamlit as st
import pandas as pd
import pydeck as pdk
from h3 import h3
from google.cloud import bigquery
from bq import run_query, load_sql


# ------------------------------------------------------------
# LOAD CITIES
# ------------------------------------------------------------
@st.cache_data
def load_cities():
    sql = """
        SELECT DISTINCT city
        FROM `liveable-neighbourhoods.dbt_dev_liveable_neighbourhoods.int_weather`
        ORDER BY city
    """
    return run_query(sql)["city"].tolist()

cities = ["Berlin"]
city = st.sidebar.selectbox("Select city", cities)


# ------------------------------------------------------------
# PAGE CONFIG
# ------------------------------------------------------------
st.set_page_config(
    page_title="🏡Liveable Neighbourhoods",
    page_icon="",   # ← your emoji here
    layout="wide"
)
st.title(f"🔥 Heat Exposure in {city}")
st.subheader(f"Summer 2025")

# ------------------------------------------------------------
# SIDEBAR — TEMPERATURE LEGEND
# ------------------------------------------------------------

st.sidebar.markdown("### 🌡️ Temperature Scale (°C)")

legend_css = """
<style>
.sidebar-legend {
    width: 100%;
    height: 20px;
    border-radius: 4px;
    margin-bottom: 8px;
    background: linear-gradient(to right,
        rgb(255,255,204) 0%,
        rgb(255,237,160) 20%,
        rgb(254,217,118) 35%,
        rgb(254,178,76) 55%,
        rgb(253,141,60) 75%,
        rgb(128,0,38) 100%
    );
    border: 1px solid #444;
}
.legend-row {
    font-size: 12px;
    margin-top: -4px;
}
</style>
"""

st.sidebar.markdown(legend_css, unsafe_allow_html=True)

# Gradient bar
st.sidebar.markdown("<div class='sidebar-legend'></div>", unsafe_allow_html=True)

# Labels
st.sidebar.markdown("""
<div class='legend-row'>
< 22°C &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; 22–28°C &nbsp;&nbsp;&nbsp; 28-32°C &nbsp;&nbsp;&nbsp; > 32°C
</div>
""", unsafe_allow_html=True)

st.sidebar.markdown(
    """
    <div style='text-align:center; font-size:12px; margin-top:40px; opacity:0.7;'>
        Weather data provided by
        <a href='https://open-meteo.com/' target='_blank' style='color:#aaa;'>
        Open-Meteo.com
        </a>
    </div>
    """,
    unsafe_allow_html=True
)

# ------------------------------------------------------------
# LOAD WEATHER
# ------------------------------------------------------------
@st.cache_data
def load_weather(city):
    sql = load_sql("app/sql/weather.sql")
    params = [bigquery.ScalarQueryParameter("city", "STRING", city)]
    df = run_query(sql, params=params)
    df["local_datetime"] = pd.to_datetime(df["local_datetime"])
    df["date"] = df["local_datetime"].dt.date
    return df

df = load_weather(city)
if df.empty:
    st.warning("No weather data found.")
    st.stop()


# ------------------------------------------------------------
# DAY SLIDER
# ------------------------------------------------------------
days = sorted(df["date"].unique())

selected_day = st.slider(
    "Select day",
    min_value=days[0],
    max_value=days[-1],
    value=days[0],
)

df_day = df[df["date"] == selected_day].copy()
if df_day.empty:
    st.warning("No weather data for this day.")
    st.stop()


# ------------------------------------------------------------
# METRIC
# ------------------------------------------------------------
metric = "max_app_temp"
df_day[metric] = df_day[metric].round(2)


# ------------------------------------------------------------
# H3 INDEX
# ------------------------------------------------------------
df_day["h3_cell"] = df_day.apply(
    lambda r: h3.geo_to_h3(r["lat"], r["lon"], 7),
    axis=1
)

# ------------------------------------------------------------
# MANUAL TEMPERATURE CLASSES
# ------------------------------------------------------------
COLOR_CLASSES = [
    (0, 20,  (255, 255, 204)),   # pale yellow
    (20, 22, (255, 237, 160)),
    (22, 25, (254, 217, 118)),
    (25, 28, (254, 178, 76)),
    (28, 32, (253, 141, 60)),
    (32, 40, (128,0,38)),     # deep heat red
]


def classify_temp(v: float):
    """Assign an RGB color tuple based on temperature classes."""
    for low, high, rgb in COLOR_CLASSES:
        if low <= v < high:
            return list(rgb)
    return list(COLOR_CLASSES[-1][2])


df_day["color"] = df_day[metric].apply(classify_temp)

# =====================================================================================
# HOTTEST DAY
# =====================================================================================

max_row = df.loc[df["max_app_temp"].idxmax()]
max_app_temp = max_row["max_app_temp"]
max_date = max_row["local_datetime"].date()

st.metric(
    "🥵 Hottest Day",
    f"{int(max_app_temp)} °C",
    f"Occurred on {max_date}"
)

# ------------------------------------------------------------
# MAP DATA
# ------------------------------------------------------------
df_map = df_day[["h3_cell", "lat", "lon", metric, "color"]]


# ------------------------------------------------------------
# PYDECK H3 LAYER
# ------------------------------------------------------------
layer = pdk.Layer(
    "H3HexagonLayer",
    data=df_map,
    get_hexagon="h3_cell",
    get_fill_color="color",
    get_elevation=metric,
    elevation_scale=30,         # visible but not too high
    extruded=True,
    pickable=True,
    opacity=0.70,
)

view_state = pdk.ViewState(
    latitude=df_map["lat"].mean(),
    longitude=df_map["lon"].mean(),
    zoom=9,
    pitch=45,
    bearing=20
)

deck = pdk.Deck(
    layers=[layer],
    initial_view_state=view_state,
    tooltip={"text": f"Temperature: {{{metric}}} °C"},
    map_style="https://basemaps.cartocdn.com/gl/voyager-gl-style/style.json",
)

st.pydeck_chart(deck)


# ------------------------------------------------------------
# TIME SERIES CHART
# ------------------------------------------------------------
st.subheader(f"📈 Temperature Evolution in {city}")

df_timeseries = df.groupby("date")[metric].mean().reset_index()
df_timeseries["date"] = pd.to_datetime(df_timeseries["date"])

st.line_chart(
    df_timeseries,
    x="date",
    y=metric,
    color=["#e31a1c"],  # deep red
    width="stretch"
)
