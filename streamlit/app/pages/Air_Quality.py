import numpy as np
import streamlit as st
import pandas as pd
import pydeck as pdk
from motherduck import run_query, load_sql

# =====================================================================================
# PAGE CONFIG
# =====================================================================================
st.set_page_config(
    page_title="Air Quality Index",
    page_icon="🌬️",
    layout="wide"
)

# =====================================================================================
# LIGHT THEME
# =====================================================================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600&family=DM+Serif+Display:ital@0;1&display=swap');

html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
    background-color: #F7F5F0;
    color: #1a1a1a;
}
.stApp { background-color: #F7F5F0; }

section[data-testid="stSidebar"] {
    background-color: #EEEAE2;
    border-right: 1px solid #D8D2C6;
}

h1, h2, h3 { font-family: 'DM Serif Display', serif; }

.stButton > button {
    background-color: #2D5016;
    color: white;
    border: none;
    border-radius: 6px;
    font-family: 'DM Sans', sans-serif;
    font-weight: 500;
}
.stButton > button:hover { background-color: #3d6b1e; }

.metric-card {
    background: white;
    border-radius: 10px;
    padding: 1rem 1.2rem;
    border: 1px solid #E0DAD0;
    box-shadow: 0 1px 4px rgba(0,0,0,0.05);
}

.timeline-container {
    background: white;
    border-radius: 10px;
    border: 1px solid #E0DAD0;
    padding: 1.2rem;
    margin-top: 0.5rem;
}

.timeline-row {
    display: flex;
    align-items: center;
    margin-bottom: 6px;
    gap: 8px;
}

.timeline-label {
    width: 55px;
    font-size: 11px;
    color: #666;
    text-align: right;
    flex-shrink: 0;
    font-weight: 500;
    letter-spacing: 0.03em;
}

.timeline-bar {
    display: flex;
    flex: 1;
    height: 22px;
    border-radius: 3px;
    overflow: hidden;
    gap: 1px;
}

.timeline-cell {
    flex: 1;
    height: 100%;
    transition: opacity 0.15s;
}

.timeline-cell:hover { opacity: 0.75; }

.timeline-axis {
    display: flex;
    margin-left: 63px;
    margin-bottom: 4px;
}

.timeline-tick {
    flex: 1;
    font-size: 10px;
    color: #aaa;
    text-align: center;
}
</style>
""", unsafe_allow_html=True)


# =====================================================================================
# EAQI
# =====================================================================================
EAQI_THRESHOLDS = {
    "no2":  [0, 40, 90, 120, 230, 340],
    "o3":   [0, 50, 100, 130, 240, 380],
    "pm10": [0, 10, 20, 25, 50, 75],
    "pm25": [0, 10, 20, 25, 50, 75],
    "so2":  [0, 100, 200, 350, 500, 750],
}

EAQI_COLORS_HEX = {
    1: "#50CCAA",
    2: "#A8E063",
    3: "#F0E641",
    4: "#FF5050",
    5: "#960032",
    6: "#7D2181",
}

EAQI_COLORS_RGB = {
    1: [80, 204, 170],
    2: [168, 224, 99],
    3: [240, 230, 65],
    4: [255, 80, 80],
    5: [150, 0, 50],
    6: [125, 33, 129],
}

EAQI_LABELS = {
    1: "Good",
    2: "Fair",
    3: "Moderate",
    4: "Poor",
    5: "Very Poor",
    6: "Extremely Poor",
}

def classify_pollutant(val, pollutant: str) -> int:
    if val is None or pd.isna(val):
        return 0
    thresholds = EAQI_THRESHOLDS[pollutant]
    for i, t in enumerate(reversed(thresholds)):
        if val >= t:
            return len(thresholds) - i
    return 1

def compute_eaqi(row) -> int:
    levels = [
        classify_pollutant(row.get("pm25"), "pm25"),
        classify_pollutant(row.get("pm10"), "pm10"),
        classify_pollutant(row.get("no2"),  "no2"),
        classify_pollutant(row.get("o3"),   "o3"),
        classify_pollutant(row.get("so2"),  "so2"),
    ]
    valid = [l for l in levels if l > 0]
    return max(valid) if valid else 1

def eaqi_rgb(level: int) -> list:
    return EAQI_COLORS_RGB.get(level, [180, 180, 180])


# =====================================================================================
# PYDECK HELPER
# =====================================================================================
def sanitize_for_pydeck(df: pd.DataFrame) -> list:
    df = df.copy()
    for col in df.columns:
        if pd.api.types.is_object_dtype(df[col]):
            continue
        df[col] = df[col].astype(object).where(df[col].notna(), other=None)
    return df.to_dict("records")


# =====================================================================================
# DATA LOADERS
# =====================================================================================
@st.cache_data(ttl=3600)
def load_cities():
    sql = "SELECT DISTINCT city FROM liveable.marts.mart_h3_hourly ORDER BY city"
    return run_query(sql)["city"].tolist()

@st.cache_data(ttl=1800)
def load_aq_data(city: str, days: int = 30):
    sql = f"""
        SELECT
            city, h3_cell, time_utc, date_utc,
            pm25, pm10, no2, o3, so2,
            aq_source, lat, lon
        FROM liveable.marts.mart_h3_hourly
        WHERE city = ?
          AND time_utc >= NOW() - INTERVAL '{days} days'
        ORDER BY time_utc
    """
    df = run_query(sql, params=[city])
    if df.empty:
        return df
    df["time_utc"] = pd.to_datetime(df["time_utc"])
    df["date_utc"] = pd.to_datetime(df["date_utc"]).dt.date
    for col in ["pm25", "pm10", "no2", "o3", "so2"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


# =====================================================================================
# SIDEBAR
# =====================================================================================
cities = load_cities()
default_index = cities.index("Berlin") if "Berlin" in cities else 0

st.sidebar.markdown(
    "<h2 style='font-family:DM Serif Display,serif; margin-bottom:0;'>🌬️ Air Quality</h2>",
    unsafe_allow_html=True
)
st.sidebar.markdown("---")

city = st.sidebar.selectbox("🌍 Select city", cities, index=default_index)

st.sidebar.markdown("---")
selected_label = st.sidebar.radio(
    "🗺️ Map layer",
    ["Overall EAQI", "PM₂.₅", "PM₁₀", "NO₂", "O₃", "SO₂"]
)
layer_map = {
    "Overall EAQI": "eaqi",
    "PM₂.₅": "pm25",
    "PM₁₀":  "pm10",
    "NO₂":   "no2",
    "O₃":    "o3",
    "SO₂":   "so2",
}
selected_layer = layer_map[selected_label]

st.sidebar.markdown("---")
# EAQI legend
st.sidebar.markdown("**EAQI Scale**")
for level, label in EAQI_LABELS.items():
    st.sidebar.markdown(
        f"<div style='display:flex;align-items:center;gap:8px;margin:3px 0;font-size:12px;'>"
        f"<div style='width:12px;height:12px;border-radius:3px;background:{EAQI_COLORS_HEX[level]};flex-shrink:0;'></div>"
        f"<span>{label}</span></div>",
        unsafe_allow_html=True
    )

st.sidebar.markdown("---")
st.sidebar.markdown(
    "<div style='font-size:11px;opacity:0.5;'>OpenAQ · Open-Meteo<br>© Madalina Gugulica</div>",
    unsafe_allow_html=True
)


# =====================================================================================
# HEADER
# =====================================================================================
st.markdown(f"""
<div style='padding: 1.5rem 0 0.5rem 0;'>
    <h1 style='font-size:2.5rem; margin-bottom:0.2rem; color:#1a1a1a;'>
        Air Quality in {city}
    </h1>
    <p style='font-size:1rem; color:#666; margin:0;'>
        European Air Quality Index (EAQI) · Hourly data by neighbourhood
    </p>
</div>
<div style='height:1px;background:#D8D2C6;margin:0.8rem 0 1.2rem 0;'></div>
""", unsafe_allow_html=True)


# =====================================================================================
# LOAD DATA
# =====================================================================================
with st.spinner("Loading air quality data..."):
    df = load_aq_data(city, days=30)

if df.empty:
    st.warning(f"No air quality data available for {city}.")
    st.stop()

# Compute EAQI
df["eaqi"] = df.apply(compute_eaqi, axis=1)


# =====================================================================================
# SUMMARY METRICS
# =====================================================================================
df_clean = df.dropna(subset=["eaqi"])
latest = df_clean[df_clean["time_utc"] == df_clean["time_utc"].max()]

avg_eaqi    = df_clean["eaqi"].mean()
worst_eaqi  = int(df_clean["eaqi"].max())
latest_eaqi = int(latest["eaqi"].mean().round()) if not latest.empty else 1
dominant_src = df_clean["aq_source"].value_counts().idxmax() if "aq_source" in df_clean.columns else "—"

src_labels = {"openaq_direct": "OpenAQ Direct", "openaq_neighbor": "OpenAQ Neighbor", "openmeteo": "Open-Meteo"}

c1, c2, c3, c4 = st.columns(4)
cards = [
    ("Current EAQI", EAQI_LABELS.get(latest_eaqi, "—"), EAQI_COLORS_HEX.get(latest_eaqi, "#ccc")),
    ("Worst (30 days)", EAQI_LABELS.get(worst_eaqi, "—"), EAQI_COLORS_HEX.get(worst_eaqi, "#ccc")),
    ("Avg EAQI Level", f"{avg_eaqi:.1f}", "#2D5016"),
    ("Primary Source", src_labels.get(dominant_src, dominant_src), "#555"),
]
for col, (title, value, color) in zip([c1, c2, c3, c4], cards):
    with col:
        st.markdown(f"""
        <div class='metric-card'>
            <div style='font-size:11px;color:#888;text-transform:uppercase;letter-spacing:0.08em;margin-bottom:4px;'>{title}</div>
            <div style='font-size:1.3rem;font-weight:600;color:{color};'>{value}</div>
        </div>""", unsafe_allow_html=True)

st.markdown("<div style='height:1.2rem;'></div>", unsafe_allow_html=True)


# =====================================================================================
# DATE SLIDER
# =====================================================================================
days_available = sorted(df["date_utc"].unique())

if len(days_available) > 1:
    selected_day = st.select_slider(
        "📅 Select date",
        options=days_available,
        value=days_available[-1],
    )
else:
    selected_day = days_available[0]
    st.info(f"📅 Showing data for {selected_day}")

df_day = df[df["date_utc"] == selected_day].copy()


# =====================================================================================
# MAP
# =====================================================================================
# Aggregate to daily avg per cell
if selected_layer == "eaqi":
    df_map = df_day.groupby(["h3_cell", "lat", "lon"]).agg(
        eaqi=("eaqi", "max"),  # worst hour of the day
        pm25=("pm25", "mean"),
        pm10=("pm10", "mean"),
        no2=("no2",   "mean"),
        o3=("o3",     "mean"),
        so2=("so2",   "mean"),
    ).reset_index()
    df_map["color"] = df_map["eaqi"].apply(eaqi_rgb)
    df_map["category"] = df_map["eaqi"].map(EAQI_LABELS)
    df_map["display_val"] = df_map["eaqi"]
else:
    df_map = df_day.groupby(["h3_cell", "lat", "lon"]).agg(
        eaqi=("eaqi", "max"),
        pm25=("pm25", "mean"),
        pm10=("pm10", "mean"),
        no2=("no2",   "mean"),
        o3=("o3",     "mean"),
        so2=("so2",   "mean"),
    ).reset_index()
    df_map["pollutant_level"] = df_map.apply(
        lambda r: classify_pollutant(r[selected_layer], selected_layer), axis=1
    )
    df_map["color"] = df_map["pollutant_level"].apply(eaqi_rgb)
    df_map["category"] = df_map["pollutant_level"].map(EAQI_LABELS)
    df_map["display_val"] = df_map[selected_layer].round(1)

center_lat = float(df["lat"].mean())
center_lon = float(df["lon"].mean())

hex_layer = pdk.Layer(
    "H3HexagonLayer",
    data=sanitize_for_pydeck(
        df_map[["h3_cell", "color", "category", "display_val", "pm25", "pm10", "no2", "o3", "so2"]]
    ),
    get_hexagon="h3_cell",
    get_fill_color="color",
    get_elevation="display_val",
    elevation_scale=500 if selected_layer == "eaqi" else 100,
    extruded=True,
    pickable=True,
    opacity=0.85,
    auto_highlight=True,
)

view_state = pdk.ViewState(
    latitude=center_lat,
    longitude=center_lon,
    zoom=9,
    pitch=45,
    bearing=20,
)

deck = pdk.Deck(
    layers=[hex_layer],
    initial_view_state=view_state,
    map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
    tooltip={
        "html": (
            "<div style='font-family:DM Sans,sans-serif;'>"
            "<b>EAQI:</b> {category}<br>"
            "<b>PM₂.₅:</b> {pm25} µg/m³ &nbsp; <b>PM₁₀:</b> {pm10} µg/m³<br>"
            "<b>NO₂:</b> {no2} µg/m³ &nbsp; <b>O₃:</b> {o3} µg/m³ &nbsp; <b>SO₂:</b> {so2} µg/m³"
            "</div>"
        ),
        "style": {
            "backgroundColor": "white",
            "color": "#1a1a1a",
            "fontSize": "12px",
            "border": "1px solid #ddd",
            "borderRadius": "6px",
            "padding": "8px",
        }
    }
)

st.pydeck_chart(deck, use_container_width=True, height=460)

st.markdown("<div style='height:1.5rem;'></div>", unsafe_allow_html=True)


# =====================================================================================
# TIMELINE VISUALIZATION (EEA-style horizontal stacked bars)
# =====================================================================================
st.markdown("<h3 style='margin-bottom:0.3rem;'>Pollution Timeline</h3>", unsafe_allow_html=True)

time_options = {"Last 24 hours": 1, "Last 7 days": 7, "Last 14 days": 14, "Last 30 days": 30}
selected_window = st.radio("Time window", list(time_options.keys()), horizontal=True, index=1)
n_days = time_options[selected_window]

df_timeline = df[df["time_utc"] >= df["time_utc"].max() - pd.Timedelta(days=n_days)].copy()

# City-level hourly average
if n_days == 1:
    # Hourly resolution
    df_agg = df_timeline.groupby("time_utc").agg(
        pm25=("pm25", "mean"), pm10=("pm10", "mean"),
        no2=("no2", "mean"),   o3=("o3", "mean"), so2=("so2", "mean")
    ).reset_index().sort_values("time_utc")
    time_col = "time_utc"
    tick_format = lambda t: t.strftime("%H:%M")
else:
    # Daily resolution
    df_agg = df_timeline.groupby("date_utc").agg(
        pm25=("pm25", "mean"), pm10=("pm10", "mean"),
        no2=("no2", "mean"),   o3=("o3", "mean"), so2=("so2", "mean")
    ).reset_index().sort_values("date_utc")
    time_col = "date_utc"
    tick_format = lambda t: pd.Timestamp(t).strftime("%b %d")

if df_agg.empty:
    st.info("No data available for this time window.")
else:
    pollutants = [
        ("EAQI",  None),
        ("PM2.5", "pm25"),
        ("PM10",  "pm10"),
        ("NO₂",   "no2"),
        ("O₃",    "o3"),
        ("SO₂",   "so2"),
    ]

    # Build cells
    n_cells = len(df_agg)

    # Axis ticks (show ~6 labels)
    step = max(1, n_cells // 6)
    tick_labels = []
    for i, row in enumerate(df_agg.itertuples()):
        t = getattr(row, time_col)
        tick_labels.append(tick_format(t) if i % step == 0 else "")

    # Build HTML
    html = "<div class='timeline-container'>"

    # Axis
    html += "<div class='timeline-axis'>"
    for tick in tick_labels:
        html += f"<div class='timeline-tick'>{tick}</div>"
    html += "</div>"

    for label, col in pollutants:
        html += "<div class='timeline-row'>"
        html += f"<div class='timeline-label'>{label}</div>"
        html += "<div class='timeline-bar'>"

        for _, row in df_agg.iterrows():
            if col is None:
                # Overall EAQI
                level = compute_eaqi({
                    "pm25": row.get("pm25"), "pm10": row.get("pm10"),
                    "no2":  row.get("no2"),  "o3":   row.get("o3"),
                    "so2":  row.get("so2"),
                })
            else:
                level = classify_pollutant(row.get(col), col)

            color = EAQI_COLORS_HEX.get(level, "#ddd")
            tooltip = f"{label}: {EAQI_LABELS.get(level, '—')}"
            html += f"<div class='timeline-cell' style='background:{color};' title='{tooltip}'></div>"

        html += "</div></div>"

    # Legend
    html += "<div style='display:flex;gap:12px;flex-wrap:wrap;margin-top:10px;padding-top:8px;border-top:1px solid #f0ece4;'>"
    for level, label in EAQI_LABELS.items():
        html += (
            f"<div style='display:flex;align-items:center;gap:4px;font-size:11px;color:#555;'>"
            f"<div style='width:10px;height:10px;border-radius:2px;background:{EAQI_COLORS_HEX[level]};'></div>"
            f"{label}</div>"
        )
    html += "</div></div>"

    st.markdown(html, unsafe_allow_html=True)

st.markdown("<div style='height:1.5rem;'></div>", unsafe_allow_html=True)
st.markdown(
    "<div style='font-size:11px;color:#aaa;text-align:center;'>European Air Quality Index (EAQI) · Data: OpenAQ & Open-Meteo · © Madalina Gugulica</div>",
    unsafe_allow_html=True
)