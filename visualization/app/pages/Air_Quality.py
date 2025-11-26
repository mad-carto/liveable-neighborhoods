import streamlit as st
import pandas as pd
import pydeck as pdk
from google.cloud import bigquery
from h3 import h3
from bq import run_query, load_sql

# =====================================================================================
# PAGE CONFIG — MUST BE FIRST
# =====================================================================================
st.set_page_config(
    page_title="🏡Liveable Neighbourhoods",
    page_icon="",   # ← your emoji here
    layout="wide"
)

# =====================================================================================
# 1. EPA AQI BREAKPOINTS & COLORS
# =====================================================================================

AQI_BREAKPOINTS = {
    "pm25": [
        (0.0, 12.0, 0, 50),
        (12.1, 35.4, 51, 100),
        (35.5, 55.4, 101, 150),
        (55.5, 150.4, 151, 200),
        (150.5, 250.4, 201, 300),
        (250.5, 500.0, 301, 500),
    ],
    "o3": [
        (0, 54, 0, 50),
        (55, 70, 51, 100),
        (71, 85, 101, 150),
        (86, 105, 151, 200),
        (106, 200, 201, 300),
        (201, 500, 301, 500),
    ],
    "no2": [
        (0, 53, 0, 50),
        (54, 100, 51, 100),
        (101, 360, 101, 150),
        (361, 649, 151, 200),
        (650, 1249, 201, 300),
        (1250, 2000, 301, 500),
    ],
}

AQI_COLORS = [
    (0, 50,   [217, 239, 139]),   # Good
    (51,100,  [255, 255, 191]),   # Moderate
    (101,150, [254, 224, 139]),   # USG
    (151,200, [253, 174, 97]),    # Unhealthy
    (201,300, [244, 109, 67]),    # Very Unhealthy
    (301,500, [215, 48, 39]),     # Hazardous
]


AQI_NAMES = {
    (0,50): "Good",
    (51,100): "Moderate",
    (101,150): "Unhealthy for Sensitive Groups",
    (151,200): "Unhealthy",
    (201,300): "Very Unhealthy",
    (301,500): "Hazardous",
}

def classify_aqi_color(aqi):
    for low, high, rgb in AQI_COLORS:
        if low <= aqi <= high:
            return rgb
    return [126, 0, 35]

def classify_aqi_category(aqi):
    for (low, high), name in AQI_NAMES.items():
        if low <= aqi <= high:
            return name
    return "Hazardous"

#----------------------------
# Credits
# --------------------------------

st.sidebar.markdown(
    """
    <div style='text-align:center; font-size:12px; margin-top:40px; opacity:0.7;'>
        Air Quality data provided by
        <a href='https://openaq.org/' target='_blank' style='color:#aaa;'>
        OpenAQ.org
        </a>
        &
        <a href='https://open-meteo.com/' target='_blank' style='color:#aaa;'>
        Open-Meteo.com
        </a>
    </div>
    """,
    unsafe_allow_html=True
)


# =====================================================================================
# 2. AQI FORMULA
# =====================================================================================

def compute_aqi(conc, pollutant):
    for low, high, aqi_low, aqi_high in AQI_BREAKPOINTS[pollutant]:
        if low <= conc <= high:
            return ((aqi_high - aqi_low) / (high - low)) * (conc - low) + aqi_low
    return None

# =====================================================================================
# LOAD CITY LIST
# =====================================================================================

@st.cache_data
def load_cities():
    sql = """
        SELECT DISTINCT city
        FROM `liveable-neighbourhoods.dbt_dev_liveable_neighbourhoods.stg_air_quality`
        ORDER BY city
    """
    return run_query(sql)["city"].tolist()

cities = load_cities()
city = st.sidebar.selectbox("City", cities)

st.title(f"🌬️ Air Quality in {city}")
st.subheader("Summer 2025")

# =====================================================================================
# LOAD DATA
# =====================================================================================

@st.cache_data
def load_data(city):
    sql = load_sql("app/sql/air_quality.sql")
    params = [bigquery.ScalarQueryParameter("city", "STRING", city)]
    df = run_query(sql, params=params)

    df["latitude"] = df["lat"]
    df["longitude"] = df["lon"]
    df["datetime_utc"] = pd.to_datetime(df["datetime_utc"])
    df['o3_average'] = df['o3_average'].round(2)
    df['no2_average'] = df['no2_average'].round(2)
    df['pm25_average'] = df['pm25_average'].round(2)
    df["h3_cell"] = df.apply(lambda r: h3.geo_to_h3(r.latitude, r.longitude, 7), axis=1)
    return df

df = load_data(city)


# =====================================================================================
# FIX H3 (your explicit request – KEEP THIS)
# =====================================================================================

def fix_h3(cell):
    lat, lon = h3.h3_to_geo(cell)
    return h3.geo_to_h3(lon, lat, 7)

df["h3_cell"] = df["h3_cell"].apply(fix_h3)

if df.empty:
    st.warning("No OpenAQ data for this city.")
    st.stop()

# =====================================================================================
# UNIT CONVERSIONS
# =====================================================================================

#df["no2_ugm3"] = df["no2_average"] * 1.88
#df["o3_ugm3"] = df["o3_average"] * 2.0

# =====================================================================================
# COMPUTE AQIs — EPA CORRECT VERSION
# =====================================================================================

df["pm25_aqi"] = df["pm25_average"].apply(lambda v: compute_aqi(v, "pm25"))
df["no2_aqi"]  = df["no2_average"].apply(lambda v: compute_aqi(v, "no2"))   # stays in ppb
df["o3_aqi"]   = df["o3_average"].apply(lambda v: compute_aqi(v, "o3"))    # stays in ppb

# Overall AQI = max pollutant AQI
df["aqi"] = df[["pm25_aqi", "no2_aqi", "o3_aqi"]].max(axis=1)

# Round values for display
df["aqi"] = df["aqi"].apply(lambda x: float(f"{x:.2f}"))
df["pm25_average"] = df["pm25_average"].apply(lambda x: float(f"{x:.2f}"))
df["no2_average"] = df["no2_average"].apply(lambda x: float(f"{x:.2f}"))
df["o3_average"] = df["o3_average"].apply(lambda x: float(f"{x:.2f}"))





# =====================================================================================
# DATE SLIDER
# =====================================================================================

days = sorted(df["datetime_utc"].dt.date.unique())

selected_day = st.slider(
    "Select Date",
    min_value=min(days),
    max_value=max(days),
    value=min(days),
    format="YYYY-MM-DD"
)

df_day = df[df["datetime_utc"].dt.date == selected_day]

# =====================================================================================
# WORST AQI IN ENTIRE PERIOD
# =====================================================================================

max_row = df.loc[df["aqi"].idxmax()]
max_aqi = max_row["aqi"]
max_date = max_row["datetime_utc"].date()
max_cat = classify_aqi_category(max_aqi)

st.metric(
    "📊 Worst Recorded AQI",
    f"{int(max_aqi)} ({max_cat})",
    f"Occurred on {max_date}"
)

# =====================================================================================
# SINGLE-LAYER SELECTION (RADIO)
# =====================================================================================

layer_options = {
    "😷 PM2.5 AQI": "pm25_aqi",
    "🚗💨 NO₂ AQI":   "no2_aqi",
    "☀️ O₃ AQI":    "o3_aqi",
    "📊 Combined AQI": "aqi",
}

selected_label = st.sidebar.radio("Select layer to display", list(layer_options.keys()))
selected_layer = layer_options[selected_label]

# =====================================================================================
# BUILD MAP LAYER
# =====================================================================================

df_day["color"]    = df_day[selected_layer].apply(classify_aqi_color)
df_day["category"] = df_day[selected_layer].apply(classify_aqi_category)

layer = pdk.Layer(
    "H3HexagonLayer",
    data=df_day,
    get_hexagon="h3_cell",
    get_fill_color="color",
    get_elevation=selected_layer,
    elevation_scale=10,
    extruded=True,
    pickable=True,
    opacity=0.8,
)

# =====================================================================================
# FIXED MAP CENTER (YOUR REQUEST)
# =====================================================================================

view_state = pdk.ViewState(
    latitude=52.52,
    longitude=13.40,
    zoom=9,
    pitch=45,
    bearing=30
)

deck = pdk.Deck(
    layers=[layer],
    initial_view_state=view_state,
    map_style="https://basemaps.cartocdn.com/gl/voyager-gl-style/style.json",
    tooltip={
        "html": (
            "<b>AQI:</b> {aqi}<br>"
            "<b>Category:</b> {category}<br>"
            "<b>PM₂.₅:</b> {pm25_average} µg/m³<br>"
            "<b>NO₂:</b> {no2_average} ppb<br>"
            "<b>O₃:</b> {o3_average} ppb"
        ),
        "style": {"color": "white"}
    }
)

st.pydeck_chart(deck)

# =====================================================================================
# LEGEND
# =====================================================================================

st.subheader("AQI Legend (EPA Standard)")
legend_html = "<div style='display:flex; height:20px;'>"
for low, high, rgb in AQI_COLORS:
    legend_html += f"<div style='flex:1; background:rgb{tuple(rgb)}'></div>"
legend_html += "</div>"
st.markdown(legend_html, unsafe_allow_html=True)

# =====================================================================================
# EPA BREAKPOINT TABLE
# =====================================================================================

with st.expander("📘 EPA Breakpoint Reference Table"):
    st.markdown("""
| Category                    | AQI Range | Meaning                              |
|-----------------------------|-----------|---------------------------------------|
| **Good**                    | 0–50      | Air quality is satisfactory           |
| **Moderate**                | 51–100    | Acceptable; some pollutants may pose a risk for a small number of people |
| **Unhealthy for Sensitive Groups (USG)** | 101–150 | Sensitive groups may experience health effects |
| **Unhealthy**               | 151–200   | Everyone may begin to experience health effects |
| **Very Unhealthy**          | 201–300   | Health alert; everyone may experience more serious effects |
| **Hazardous**               | 301–500   | Health warnings of emergency conditions |
    """)

# =====================================================================================
# TIME SERIES — SELECTABLE
# =====================================================================================

st.subheader(f"📈 Temporal Evolution of Air Quality in {city}")

graph_options = {
    "Combined AQI": "aqi",
    "PM₂.₅": "pm25_average",
    "NO₂ (ppb)": "no2_average",
    "O₃ (ppb)": "o3_average",
}

selected_graph = st.radio("Select indicator", list(graph_options.keys()))

col = graph_options[selected_graph]
ts = df.groupby("datetime_utc")[col].mean().reset_index()

st.line_chart(ts.set_index("datetime_utc")[col], color="#fdae61")
