import numpy as np
import streamlit as st
import pandas as pd
import pydeck as pdk
from motherduck import run_query, load_sql


# =====================================================================================
# PAGE CONFIG
# =====================================================================================
st.set_page_config(
    page_title="Air Quality — Liveable Neighborhoods",
    page_icon="🌬️",
    layout="wide"
)

# =====================================================================================
# PYDECK HELPER
# =====================================================================================
def sanitize_for_pydeck(df: pd.DataFrame) -> list:
    """Convert DataFrame to plain Python dicts safe for pydeck JSON serialization."""
    df = df.copy()
    for col in df.columns:
        if df[col].dtype == object:
            continue
        df[col] = df[col].astype(object).where(df[col].notna(), other=None)
    return df.to_dict("records")


# =====================================================================================
# EPA AQI CONSTANTS
# =====================================================================================
AQI_BREAKPOINTS = {
    "pm25": [
        (0.0,   12.0,   0,  50),
        (12.1,  35.4,  51, 100),
        (35.5,  55.4, 101, 150),
        (55.5, 150.4, 151, 200),
        (150.5,250.4, 201, 300),
        (250.5,500.0, 301, 500),
    ],
    "o3": [
        (0,   54,   0,  50),
        (55,  70,  51, 100),
        (71,  85, 101, 150),
        (86, 105, 151, 200),
        (106,200, 201, 300),
        (201,500, 301, 500),
    ],
    "no2": [
        (0,    53,   0,  50),
        (54,  100,  51, 100),
        (101, 360, 101, 150),
        (361, 649, 151, 200),
        (650,1249, 201, 300),
        (1250,2000,301, 500),
    ],
}

AQI_COLORS = [
    (0,   50,  [217, 239, 139]),
    (51,  100, [255, 255, 191]),
    (101, 150, [254, 224, 139]),
    (151, 200, [253, 174,  97]),
    (201, 300, [244, 109,  67]),
    (301, 500, [215,  48,  39]),
]

AQI_NAMES = {
    (0,   50):  "Good",
    (51,  100): "Moderate",
    (101, 150): "Unhealthy for Sensitive Groups",
    (151, 200): "Unhealthy",
    (201, 300): "Very Unhealthy",
    (301, 500): "Hazardous",
}

AQI_LABELS = ["Good", "Moderate", "USG", "Unhealthy", "Very Unhealthy", "Hazardous"]


def compute_aqi(conc, pollutant):
    if conc is None or pd.isna(conc):
        return None
    for low, high, aqi_low, aqi_high in AQI_BREAKPOINTS[pollutant]:
        if low <= conc <= high:
            return ((aqi_high - aqi_low) / (high - low)) * (conc - low) + aqi_low
    return None

def classify_aqi_color(aqi):
    if aqi is None or (isinstance(aqi, float) and np.isnan(aqi)):
        return [200, 200, 200]
    for low, high, rgb in AQI_COLORS:
        if low <= aqi <= high:
            return rgb
    return [126, 0, 35]

def classify_aqi_category(aqi):
    if aqi is None or (isinstance(aqi, float) and np.isnan(aqi)):
        return "Unknown"
    for (low, high), name in AQI_NAMES.items():
        if low <= aqi <= high:
            return name
    return "Hazardous"


# =====================================================================================
# SIDEBAR
# =====================================================================================
st.sidebar.title("🏡 Liveable Neighborhoods")

@st.cache_data(ttl=3600)
def load_cities():
    sql = "SELECT DISTINCT city FROM liveable.marts.mart_h3_hourly ORDER BY city"
    return run_query(sql)["city"].tolist()

cities = load_cities()
default_index = cities.index("Berlin") if "Berlin" in cities else 0
city = st.sidebar.selectbox("🌍 Select city", cities, index=default_index)

st.sidebar.markdown("---")
selected_label = st.sidebar.radio(
    "🗺️ Map layer",
    ["😷 PM2.5 AQI", "🚗 NO₂ AQI", "☀️ O₃ AQI", "📊 Combined AQI"]
)

layer_options = {
    "😷 PM2.5 AQI":    "pm25_aqi",
    "🚗 NO₂ AQI":      "no2_aqi",
    "☀️ O₃ AQI":       "o3_aqi",
    "📊 Combined AQI": "aqi",
}
selected_layer = layer_options[selected_label]

st.sidebar.markdown("---")
st.sidebar.markdown(
    """
    <div style='font-size:11px; opacity:0.6;'>
        Data: <a href='https://openaq.org/' target='_blank' style='color:#aaa;'>OpenAQ</a>
        & <a href='https://open-meteo.com/' target='_blank' style='color:#aaa;'>Open-Meteo</a><br><br>
        © Madalina Gugulica
    </div>
    """,
    unsafe_allow_html=True
)

# =====================================================================================
# PAGE HEADER
# =====================================================================================
st.title(f"🌬️ Air Quality in {city}")
st.caption("EPA AQI standard. Select a date to explore daily pollution patterns across neighbourhoods.")

# =====================================================================================
# LOAD DATA
# =====================================================================================
@st.cache_data(ttl=3600)
def load_data(city: str):
    sql = load_sql("app/sql/air_quality.sql")
    df = run_query(sql, params=[city])
    if df.empty:
        return df
    df["time_utc"] = pd.to_datetime(df["time_utc"])
    df["date"] = df["time_utc"].dt.date
    df["pm25"] = pd.to_numeric(df["pm25"], errors="coerce").round(2)
    df["no2"]  = pd.to_numeric(df["no2"],  errors="coerce").round(2)
    df["o3"]   = pd.to_numeric(df["o3"],   errors="coerce").round(2)
    return df

with st.spinner("Loading air quality data..."):
    df = load_data(city)

if df.empty:
    st.warning(f"No air quality data available for {city}.")
    st.stop()

# =====================================================================================
# COMPUTE AQIs
# =====================================================================================
df["pm25_aqi"] = df["pm25"].apply(lambda v: compute_aqi(v, "pm25"))
df["no2_aqi"]  = df["no2"].apply(lambda v: compute_aqi(v, "no2"))
df["o3_aqi"]   = df["o3"].apply(lambda v: compute_aqi(v, "o3"))
df["aqi"]      = df[["pm25_aqi", "no2_aqi", "o3_aqi"]].max(axis=1)
df["aqi"]      = df["aqi"].round(2)

# =====================================================================================
# SUMMARY METRICS
# =====================================================================================
df_clean = df.dropna(subset=["aqi"])

if df_clean.empty:
    st.warning("No AQI data available for this city.")
    st.stop()

max_row  = df_clean.loc[df_clean["aqi"].idxmax()]
max_aqi  = max_row["aqi"]
max_cat  = classify_aqi_category(max_aqi)
max_date = max_row["time_utc"].strftime("%b %d, %H:%M UTC")
avg_aqi  = df_clean["aqi"].mean()
avg_cat  = classify_aqi_category(avg_aqi)

col1, col2, col3 = st.columns(3)
col1.metric("📊 Worst AQI", f"{int(max_aqi)} — {max_cat}", f"on {max_date}")
col2.metric("📈 Average AQI", f"{avg_aqi:.0f} — {avg_cat}")
col3.metric("🏙️ City", city)

# =====================================================================================
# DATE SLIDER
# =====================================================================================
days = sorted(df["date"].unique())

if len(days) > 1:
    selected_day = st.slider(
        "📅 Select date",
        min_value=days[0],
        max_value=days[-1],
        value=days[0],
        format="YYYY-MM-DD"
    )
else:
    selected_day = days[0]
    st.info(f"📅 Showing data for {selected_day}")

df_day = df[df["date"] == selected_day].copy()
df_day["color"]    = df_day[selected_layer].apply(classify_aqi_color)
df_day["category"] = df_day[selected_layer].apply(classify_aqi_category)
df_day["h3_cell"]  = df_day["h3_cell"].astype(str)

# =====================================================================================
# MAP
# =====================================================================================
center_lat = float(df["lat"].mean())
center_lon = float(df["lon"].mean())

layer = pdk.Layer(
    "H3HexagonLayer",
    data=sanitize_for_pydeck(
        df_day[["h3_cell", "color", "category", "aqi", "pm25", "no2", "o3", selected_layer]]
    ),
    get_hexagon="h3_cell",
    get_fill_color="color",
    get_elevation=selected_layer,
    elevation_scale=10,
    extruded=True,
    pickable=True,
    opacity=0.85,
)

view_state = pdk.ViewState(
    latitude=center_lat,
    longitude=center_lon,
    zoom=9,
    pitch=45,
    bearing=30
)

deck = pdk.Deck(
    layers=[layer],
    initial_view_state=view_state,
    map_style="https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
    tooltip={
        "html": (
            "<b>AQI:</b> {aqi}<br>"
            "<b>Category:</b> {category}<br>"
            "<b>PM₂.₅:</b> {pm25} µg/m³<br>"
            "<b>NO₂:</b> {no2} ppb<br>"
            "<b>O₃:</b> {o3} ppb"
        ),
        "style": {"backgroundColor": "#111418", "color": "#E6E6E6", "fontSize": "13px"}
    }
)

st.pydeck_chart(deck, width="stretch")

# =====================================================================================
# AQI LEGEND
# =====================================================================================
st.markdown("**AQI Scale (EPA)**")
legend_html = "<div style='display:flex; height:18px; border-radius:4px; overflow:hidden; margin-bottom:4px;'>"
for low, high, rgb in AQI_COLORS:
    legend_html += f"<div style='flex:1; background:rgb{tuple(rgb)}'></div>"
legend_html += "</div>"
legend_html += "<div style='display:flex; font-size:11px; opacity:0.7;'>"
for label in AQI_LABELS:
    legend_html += f"<div style='flex:1;'>{label}</div>"
legend_html += "</div>"
st.markdown(legend_html, unsafe_allow_html=True)

with st.expander("📘 Full EPA AQI Breakpoint Table"):
    st.markdown("""
| Category | AQI | Meaning |
|---|---|---|
| **Good** | 0–50 | Satisfactory air quality |
| **Moderate** | 51–100 | Acceptable; minor risk for sensitive individuals |
| **Unhealthy for Sensitive Groups** | 101–150 | Sensitive groups may experience effects |
| **Unhealthy** | 151–200 | Everyone may experience effects |
| **Very Unhealthy** | 201–300 | Health alert for all |
| **Hazardous** | 301–500 | Emergency conditions |
    """)

# =====================================================================================
# TIME SERIES
# =====================================================================================
st.subheader(f"📈 Air Quality Over Time — {city}")

graph_options = {
    "Combined AQI": "aqi",
    "PM₂.₅ (µg/m³)": "pm25",
    "NO₂ (ppb)": "no2",
    "O₃ (ppb)": "o3",
}

selected_graph = st.radio("Select indicator", list(graph_options.keys()), horizontal=True)
col = graph_options[selected_graph]
ts = df.groupby("time_utc")[col].mean().reset_index()
st.line_chart(ts.set_index("time_utc")[col], color="#fdae61", width="stretch")