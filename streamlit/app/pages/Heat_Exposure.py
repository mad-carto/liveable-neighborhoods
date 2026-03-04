import numpy as np
import streamlit as st
import pandas as pd
import pydeck as pdk
from motherduck import run_query, load_sql


# ------------------------------------------------------------
# PAGE CONFIG
# ------------------------------------------------------------
st.set_page_config(
    page_title="Heat Exposure — Liveable Neighborhoods",
    page_icon="🔥",
    layout="wide"
)

# ------------------------------------------------------------
# PYDECK HELPER
# ------------------------------------------------------------
def sanitize_for_pydeck(df: pd.DataFrame) -> list:
    """Convert DataFrame to plain Python dicts safe for pydeck JSON serialization."""
    df = df.copy()
    for col in df.columns:
        if df[col].dtype == object:
            continue
        df[col] = df[col].astype(object).where(df[col].notna(), other=None)
    return df.to_dict("records")


# ------------------------------------------------------------
# SIDEBAR
# ------------------------------------------------------------
st.sidebar.title("🏡 Liveable Neighborhoods")

@st.cache_data(ttl=3600)
def load_cities():
    sql = "SELECT DISTINCT city FROM liveable.marts.mart_h3_hourly ORDER BY city"
    return run_query(sql)["city"].tolist()

cities = load_cities()
default_index = cities.index("Berlin") if "Berlin" in cities else 0
city = st.sidebar.selectbox("🌍 Select city", cities, index=default_index)

st.sidebar.markdown("---")
st.sidebar.markdown("### 🌡️ Temperature Scale (°C)")
st.sidebar.markdown("""
<style>
.temp-legend {
    width: 100%;
    height: 16px;
    border-radius: 4px;
    margin-bottom: 6px;
    background: linear-gradient(to right,
        rgb(255,255,204) 0%,
        rgb(255,237,160) 20%,
        rgb(254,217,118) 35%,
        rgb(254,178,76)  55%,
        rgb(253,141,60)  75%,
        rgb(128,0,38)   100%
    );
    border: 1px solid #333;
}
</style>
<div class='temp-legend'></div>
<div style='font-size:11px; display:flex; justify-content:space-between;'>
    <span>&lt;22°C</span>
    <span>25°C</span>
    <span>28°C</span>
    <span>32°C</span>
    <span>&gt;32°C</span>
</div>
""", unsafe_allow_html=True)

st.sidebar.markdown("---")
st.sidebar.markdown(
    """
    <div style='font-size:11px; opacity:0.6;'>
        Data: <a href='https://open-meteo.com/' target='_blank' style='color:#aaa;'>Open-Meteo</a><br><br>
        © Madalina Gugulica
    </div>
    """,
    unsafe_allow_html=True
)

# ------------------------------------------------------------
# PAGE HEADER
# ------------------------------------------------------------
st.title(f"🔥 Heat Exposure in {city}")
st.caption("Hourly 2m air temperature by H3 cell. Select a date to explore. Taller hexagons = hotter zones.")

# ------------------------------------------------------------
# LOAD DATA
# ------------------------------------------------------------
@st.cache_data(ttl=3600)
def load_weather(city: str):
    sql = load_sql("app/sql/weather.sql")
    df = run_query(sql, params=[city])
    if df.empty:
        return df
    df["time_utc"] = pd.to_datetime(df["time_utc"])
    df["date"] = df["time_utc"].dt.date
    df["temperature_2m"] = pd.to_numeric(df["temperature_2m"], errors="coerce").round(2)
    return df

with st.spinner("Loading weather data..."):
    df = load_weather(city)

if df.empty:
    st.warning(f"No weather data available for {city}.")
    st.stop()

metric = "temperature_2m"

# ------------------------------------------------------------
# SUMMARY METRICS
# ------------------------------------------------------------
df_clean = df.dropna(subset=[metric])

if df_clean.empty:
    st.warning("No temperature data available for this city.")
    st.stop()

max_row  = df_clean.loc[df_clean[metric].idxmax()]
max_temp = max_row[metric]
max_date = max_row["time_utc"].strftime("%b %d, %H:%M UTC")
avg_temp = df_clean[metric].mean()
min_temp = df_clean[metric].min()

col1, col2, col3 = st.columns(3)
col1.metric("🥵 Hottest", f"{max_temp:.1f} °C", f"on {max_date}")
col2.metric("🌡️ Average", f"{avg_temp:.1f} °C")
col3.metric("❄️ Coolest", f"{min_temp:.1f} °C")

# ------------------------------------------------------------
# DATE SLIDER
# ------------------------------------------------------------
days = sorted(df["date"].unique())

if len(days) > 1:
    selected_day = st.slider(
        "📅 Select date",
        min_value=days[0],
        max_value=days[-1],
        value=days[0],
    )
else:
    selected_day = days[0]
    st.info(f"📅 Showing data for {selected_day}")

df_day = df[df["date"] == selected_day].copy()

if df_day.empty:
    st.warning("No data for this day.")
    st.stop()

# ------------------------------------------------------------
# COLOR CLASSES
# ------------------------------------------------------------
COLOR_CLASSES = [
    (0,  20, [255, 255, 204]),
    (20, 22, [255, 237, 160]),
    (22, 25, [254, 217, 118]),
    (25, 28, [254, 178,  76]),
    (28, 32, [253, 141,  60]),
    (32, 50, [128,   0,  38]),
]

def classify_temp(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return [200, 200, 200]
    for low, high, rgb in COLOR_CLASSES:
        if low <= v < high:
            return rgb
    return [128, 0, 38]

df_day["color"]   = df_day[metric].apply(classify_temp)
df_day["h3_cell"] = df_day["h3_cell"].astype(str)

# ------------------------------------------------------------
# MAP
# ------------------------------------------------------------
center_lat = float(df["lat"].mean())
center_lon = float(df["lon"].mean())

layer = pdk.Layer(
    "H3HexagonLayer",
    data=sanitize_for_pydeck(df_day[["h3_cell", "color", metric]]),
    get_hexagon="h3_cell",
    get_fill_color="color",
    get_elevation=metric,
    elevation_scale=30,
    extruded=True,
    pickable=True,
    opacity=0.85,
)

view_state = pdk.ViewState(
    latitude=center_lat,
    longitude=center_lon,
    zoom=9,
    pitch=45,
    bearing=20
)

deck = pdk.Deck(
    layers=[layer],
    initial_view_state=view_state,
    tooltip={
        "html": "<b>Temperature:</b> {temperature_2m} °C",
        "style": {"backgroundColor": "#111418", "color": "#E6E6E6", "fontSize": "13px"}
    },
    map_style="https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
)

st.pydeck_chart(deck, width="stretch")

# ------------------------------------------------------------
# TIME SERIES
# ------------------------------------------------------------
st.subheader(f"📈 Temperature Over Time — {city}")

ts = df.groupby("time_utc")[metric].mean().reset_index()
st.line_chart(ts.set_index("time_utc")[metric], color="#e31a1c", width="stretch")