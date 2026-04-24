import streamlit as st
import pandas as pd
import pydeck as pdk
from motherduck import run_query

st.set_page_config(page_title="Liveable Neighborhoods", page_icon="🏡", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600&family=DM+Serif+Display:ital@0;1&display=swap');
h1, h2, h3 { font-family: 'DM Serif Display', serif !important; }
.metric-card {
    background: white; border-radius: 10px; padding: 1rem 1.2rem;
    border: 1px solid #E0DAD0; box-shadow: 0 1px 4px rgba(0,0,0,0.05);
}
.stButton > button { width: 100%; }
</style>
""", unsafe_allow_html=True)

EAQI_THRESHOLDS = {
    "no2":  [0, 40, 90, 120, 230, 340],
    "o3":   [0, 50, 100, 130, 240, 380],
    "pm10": [0, 10, 20, 25, 50, 75],
    "pm25": [0, 10, 20, 25, 50, 75],
    "so2":  [0, 100, 200, 350, 500, 750],
}
EAQI_COLORS_HEX = {1:"#50CCAA",2:"#A8E063",3:"#F0E641",4:"#FF5050",5:"#960032",6:"#7D2181"}
EAQI_COLORS_RGB = {1:[80,204,170],2:[168,224,99],3:[240,230,65],4:[255,80,80],5:[150,0,50],6:[125,33,129]}
EAQI_LABELS     = {1:"Good",2:"Fair",3:"Moderate",4:"Poor",5:"Very Poor",6:"Extremely Poor"}

def classify_pollutant(val, pollutant):
    if val is None or pd.isna(val): return 0
    for i, t in enumerate(reversed(EAQI_THRESHOLDS[pollutant])):
        if val >= t: return len(EAQI_THRESHOLDS[pollutant]) - i
    return 1

def compute_eaqi(row):
    levels = [classify_pollutant(row.get(p), p) for p in ["pm25","pm10","no2","o3","so2"]]
    valid = [l for l in levels if l > 0]
    return max(valid) if valid else 1

def sanitize_for_pydeck(df):
    df = df.copy()
    for col in df.columns:
        if not pd.api.types.is_object_dtype(df[col]):
            df[col] = df[col].astype(object).where(df[col].notna(), other=None)
    return df.to_dict("records")

@st.cache_data(ttl=3600)
def load_cities():
    return run_query("SELECT DISTINCT city FROM liveable.marts.mart_h3_hourly ORDER BY city")["city"].tolist()

@st.cache_data(ttl=1800)
def load_sensor_locations():
    """Latest OpenAQ sensor readings only — no Open-Meteo fallback."""
    sql = """
        SELECT
            m.city,
            m.lat,
            m.lon,
            COALESCE(s.locality, m.city)             AS locality,
            ROUND(AVG(CASE WHEN m.parameter = 'pm25' THEN m.value END), 2) AS pm25,
            ROUND(AVG(CASE WHEN m.parameter = 'pm10' THEN m.value END), 2) AS pm10,
            ROUND(AVG(CASE WHEN m.parameter = 'no2'  THEN m.value END), 2) AS no2,
            ROUND(AVG(CASE WHEN m.parameter = 'o3'   THEN m.value END), 2) AS o3,
            ROUND(AVG(CASE WHEN m.parameter = 'so2'  THEN m.value END), 2) AS so2,
            MAX(m.time_utc)                           AS time_utc
        FROM liveable.raw.openaq_measurements m
        LEFT JOIN liveable.raw.openaq_sensors s
            ON m.sensor_id = s.sensor_id
        WHERE m.time_utc >= NOW() - INTERVAL '24 hours'
          AND m.lat IS NOT NULL
          AND m.lon IS NOT NULL
        GROUP BY m.city, m.lat, m.lon, s.locality
    """
    return run_query(sql)

@st.cache_data(ttl=3600)
def load_city_summary():
    sql = """
        SELECT city, AVG(lat) as lat, AVG(lon) as lon,
            AVG(pm25) as pm25, AVG(pm10) as pm10,
            AVG(no2) as no2, AVG(o3) as o3, AVG(so2) as so2
        FROM liveable.marts.mart_h3_hourly
        WHERE time_utc >= NOW() - INTERVAL '24 hours'
        GROUP BY city
    """
    return run_query(sql)

@st.cache_data(ttl=86400)
def load_greenness_all():
    sql = """
        SELECT h3_cell, green_fraction AS green_index
        FROM liveable.marts.mart_h3_greenness
        WHERE h3_cell IS NOT NULL
    """
    return run_query(sql)

@st.cache_data(ttl=1800)
def load_last_updated():
    sql = "SELECT MAX(time_utc) as last_updated FROM liveable.marts.mart_h3_hourly"
    result = run_query(sql)
    if result.empty or result["last_updated"].isna().all():
        return None
    return pd.to_datetime(result["last_updated"].iloc[0])

# Sidebar
st.sidebar.markdown("<h2 style='font-family:DM Serif Display,serif;'>🏡 Liveable<br>Neighborhoods</h2>", unsafe_allow_html=True)
st.sidebar.caption("Urban air quality & greenness explorer")
st.sidebar.divider()

cities = load_cities()
default_index = cities.index("Berlin") if "Berlin" in cities else 0
selected_city = st.sidebar.selectbox("🌍 Explore a city", cities, index=default_index)
if st.sidebar.button("→ View Air Quality Map"):
    st.switch_page("pages/Air_Quality.py")

st.sidebar.divider()
st.sidebar.markdown("**EAQI Scale**")
for level in range(1, 7):
    label = EAQI_LABELS[level]
    color = EAQI_COLORS_HEX[level]
    st.sidebar.markdown(
        f"<div style='display:flex;align-items:center;gap:8px;margin:3px 0;font-size:12px;'>"
        f"<div style='width:12px;height:12px;border-radius:3px;background:{color};'></div>"
        f"<span>{label}</span></div>", unsafe_allow_html=True)

st.sidebar.divider()
st.sidebar.caption("ESA WorldCover · OpenAQ · Open-Meteo\n© Madalina Gugulica")

# Header
last_updated = load_last_updated()
if last_updated:
    ts = last_updated.strftime("%d %b %Y, %H:%M UTC")
    badge = f"<span style='background:#EAF4E8;color:#2D5016;font-size:12px;font-weight:500;padding:3px 10px;border-radius:20px;border:1px solid #C5DEB8;'>🕐 Last updated: {ts}</span>"
else:
    badge = ""

st.markdown(
    f"<div style='display:flex;align-items:center;gap:12px;flex-wrap:wrap;padding:1.5rem 0 0.3rem 0;'>"
    f"<h1 style='font-size:2.8rem;margin:0;'>Air Quality Across Europe</h1>"
    f"{badge}</div>",
    unsafe_allow_html=True
)
st.markdown("<p style='font-size:1.1rem;color:#666;max-width:650px;margin-bottom:0.5rem;'>Real-time EAQI from ground sensors and model estimates — neighbourhood by neighbourhood, across 42 cities.</p>", unsafe_allow_html=True)

with st.expander("ℹ️ About this app"):
    st.markdown("""
**Liveable Neighborhoods** explores two dimensions of urban liveability across European capitals:

🌬️ **Air Quality** — hourly pollution levels (PM₂.₅, PM₁₀, NO₂, O₃, SO₂) mapped to H3 hexagonal grid cells
using the **European Air Quality Index (EAQI)**. Data comes from ground-level sensors via OpenAQ,
with Open-Meteo model estimates filling gaps where sensors are sparse.

🌿 **Green Index** — vegetation coverage per neighbourhood derived from **ESA WorldCover 2021**
satellite imagery at 10m resolution. A weighted index gives more credit to trees than grassland,
reflecting their greater ecological value for cooling and air filtration.

**How it works:** Each city is divided into uniform H3 hexagons (~1.2 km² each).
Air quality readings from nearby sensors are assigned to each cell — directly if a sensor sits inside,
or interpolated from neighbouring cells if not. Where no sensor data exists, Open-Meteo fills in.
Green coverage is computed from ESA land cover classes per hexagon.

**Data sources:** [OpenAQ](https://openaq.org) · [Open-Meteo](https://open-meteo.com) · [ESA WorldCover](https://esa-worldcover.org)
    """)

st.divider()

# Load
with st.spinner("Loading sensor data..."):
    df_sensors   = load_sensor_locations()
    df_cities    = load_city_summary()
    df_greenness = load_greenness_all()

if df_sensors.empty:
    st.warning("No sensor data available.")
    st.stop()

df_sensors["eaqi_level"] = df_sensors.apply(lambda r: compute_eaqi(r.to_dict()), axis=1)
df_sensors["color"]      = df_sensors["eaqi_level"].apply(lambda l: EAQI_COLORS_RGB.get(l, [180,180,180]))
df_sensors["label"]      = df_sensors["eaqi_level"].map(EAQI_LABELS)

# Metrics
if not df_cities.empty:
    df_cities["eaqi_level"] = df_cities.apply(lambda r: compute_eaqi(r.to_dict()), axis=1)
    worst_city = df_cities.loc[df_cities["eaqi_level"].idxmax(), "city"]
    best_city  = df_cities.loc[df_cities["eaqi_level"].idxmin(), "city"]

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(f"<div class='metric-card'><div style='font-size:11px;color:#888;text-transform:uppercase;letter-spacing:0.08em;'>Cities Monitored</div><div style='font-size:2rem;font-weight:600;color:#2D5016;'>{len(df_cities)}</div></div>", unsafe_allow_html=True)
    with c2:
        st.markdown(f"<div class='metric-card'><div style='font-size:11px;color:#888;text-transform:uppercase;letter-spacing:0.08em;'>Active Sensors</div><div style='font-size:2rem;font-weight:600;color:#2D5016;'>{len(df_sensors):,}</div></div>", unsafe_allow_html=True)
    with c3:
        st.markdown(f"<div class='metric-card'><div style='font-size:11px;color:#888;text-transform:uppercase;letter-spacing:0.08em;'>Worst Air Quality</div><div style='font-size:1.4rem;font-weight:600;color:#c0392b;'>{worst_city}</div></div>", unsafe_allow_html=True)
    with c4:
        st.markdown(f"<div class='metric-card'><div style='font-size:11px;color:#888;text-transform:uppercase;letter-spacing:0.08em;'>Best Air Quality</div><div style='font-size:1.4rem;font-weight:600;color:#2D5016;'>{best_city}</div></div>", unsafe_allow_html=True)

st.markdown("<div style='height:1.2rem;'></div>", unsafe_allow_html=True)

# Map layer toggle
map_col, toggle_col = st.columns([5, 1])
with toggle_col:
    show_greenness = st.toggle("🌿 Green layer", value=True)

# Map
def green_to_rgb(v):
    if v is None or (isinstance(v, float) and v != v): return [220, 220, 220, 80]
    if v < 0.10: return [240, 240, 240, 100]
    if v < 0.25: return [199, 233, 192, 120]
    if v < 0.50: return [116, 196, 118, 140]
    if v < 0.75: return [49, 163, 84, 160]
    return [0, 109, 44, 180]

if not df_greenness.empty:
    df_greenness["color"] = df_greenness["green_index"].apply(green_to_rgb)
    df_greenness["green_pct"] = (df_greenness["green_index"] * 100).round(1).astype(str) + "%"

green_layer = pdk.Layer(
    "H3HexagonLayer",
    data=sanitize_for_pydeck(df_greenness[["h3_cell","color","green_pct"]]) if (not df_greenness.empty and show_greenness) else [],
    get_hexagon="h3_cell",
    get_fill_color="color",
    extruded=False,
    pickable=show_greenness,
    opacity=0.6,
)

scatter_layer = pdk.Layer(
    "ScatterplotLayer",
    data=sanitize_for_pydeck(df_sensors[["lat","lon","city","locality","color","label","pm25","pm10","no2","o3","so2"]]),
    get_position=["lon","lat"], get_fill_color="color",
    get_radius=8000, radius_min_pixels=3, radius_max_pixels=10,
    pickable=not show_greenness,  # only pickable when green layer is off
    opacity=0.85, stroked=True,
    get_line_color=[255,255,255], line_width_min_pixels=1,
)

# Tooltip switches based on active layer
if show_greenness:
    tooltip = {
        "html": (
            "<div style='font-family:sans-serif;padding:6px;'>"
            "<b>Green Index:</b> {green_pct}"
            "</div>"
        ),
        "style": {"backgroundColor":"white","color":"#1a1a1a","fontSize":"12px","border":"1px solid #ddd","borderRadius":"6px"}
    }
else:
    tooltip = {
        "html": (
            "<div style='font-family:sans-serif;padding:6px;'>"
            "<b style='font-size:13px;'>{city}</b>"
            "<span style='color:#888;font-size:11px;'> · {locality}</span><br>"
            "<span style='color:#888;font-size:11px;'>EAQI: </span><b>{label}</b><br>"
            "<span style='color:#888;font-size:11px;'>PM₂.₅:</span> {pm25} &nbsp;"
            "<span style='color:#888;font-size:11px;'>PM₁₀:</span> {pm10} &nbsp;"
            "<span style='color:#888;font-size:11px;'>NO₂:</span> {no2}<br>"
            "<span style='color:#888;font-size:11px;'>O₃:</span> {o3} &nbsp;"
            "<span style='color:#888;font-size:11px;'>SO₂:</span> {so2} µg/m³"
            "</div>"
        ),
        "style": {"backgroundColor":"white","color":"#1a1a1a","fontSize":"12px","border":"1px solid #ddd","borderRadius":"6px"}
    }

deck = pdk.Deck(
    layers=[green_layer, scatter_layer],
    initial_view_state=pdk.ViewState(latitude=51.5, longitude=10.0, zoom=3.8, pitch=0),
    map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
    tooltip=tooltip,
)
st.pydeck_chart(deck, use_container_width=True, height=520)

# Legend
col_leg1, col_leg2 = st.columns(2)
with col_leg1:
    legend_html = "<div style='display:flex;align-items:center;gap:4px;flex-wrap:wrap;margin-top:8px;'><span style='font-size:12px;color:#888;margin-right:6px;'>🔴 EAQI (dots):</span>"
    for level, label in EAQI_LABELS.items():
        legend_html += f"<div style='display:flex;align-items:center;gap:4px;margin-right:8px;'><div style='width:10px;height:10px;border-radius:50%;background:{EAQI_COLORS_HEX[level]};'></div><span style='font-size:12px;color:#444;'>{label}</span></div>"
    legend_html += "</div>"
    st.markdown(legend_html, unsafe_allow_html=True)
with col_leg2:
    green_legend = "<div style='display:flex;align-items:center;gap:4px;flex-wrap:wrap;margin-top:8px;'><span style='font-size:12px;color:#888;margin-right:6px;'>🟢 Green Index (hex):</span>"
    for rgb, label in [([240,240,240],"Low"),([199,233,192],""),([116,196,118],""),([49,163,84],""),([0,109,44],"High")]:
        green_legend += f"<div style='width:20px;height:10px;border-radius:2px;background:rgb{tuple(rgb)};display:inline-block;margin-right:2px;'></div>"
    green_legend += "<span style='font-size:12px;color:#444;margin-left:4px;'>Low → High</span></div>"
    st.markdown(green_legend, unsafe_allow_html=True)
st.markdown("<div style='height:2rem;'></div>", unsafe_allow_html=True)
st.caption("European Air Quality Index (EAQI) · Data: OpenAQ & Open-Meteo · © Madalina Gugulica")
