import streamlit as st
import pandas as pd
import pydeck as pdk
from motherduck import run_query, load_sql


# ------------------------------------------------------------
# PAGE CONFIG
# ------------------------------------------------------------
st.set_page_config(
    page_title="🏡 Liveable Neighborhoods",
    page_icon="🏡",
    layout="wide"
)

# ------------------------------------------------------------
# LOAD CITY LIST
# ------------------------------------------------------------
@st.cache_data(ttl=3600)
def load_cities():
    sql = "SELECT DISTINCT city FROM liveable.marts.mart_h3_hourly ORDER BY city"
    return run_query(sql)["city"].tolist()

cities = load_cities()

# ------------------------------------------------------------
# SIDEBAR
# ------------------------------------------------------------
st.sidebar.title("🏡 Liveable Neighborhoods")
default_index = cities.index("Berlin") if "Berlin" in cities else 0
city = st.sidebar.selectbox("🌍 Select city", cities, index=default_index)

st.sidebar.markdown("---")
st.sidebar.markdown("### 🌱 Greenness Scale")
st.sidebar.markdown("""
<style>
.greenness-legend {
    width: 100%;
    height: 16px;
    border-radius: 4px;
    margin-bottom: 6px;
    background: linear-gradient(to right,
        rgb(240,240,240) 0%,
        rgb(229,245,224) 33%,
        rgb(199,233,192) 66%,
        rgb(0,68,27) 100%
    );
    border: 1px solid #333;
}
</style>
<div class='greenness-legend'></div>
<div style='font-size:11px; display:flex; justify-content:space-between;'>
    <span>Low</span><span>High</span>
</div>
""", unsafe_allow_html=True)

st.sidebar.markdown("---")
st.sidebar.markdown(
    """
    <div style='font-size:11px; opacity:0.6;'>
        Greenness data: <i>ESA WorldCover 2021 /
        Copernicus Sentinel data processed by
        the ESA WorldCover consortium</i><br><br>
        © Madalina Gugulica
    </div>
    """,
    unsafe_allow_html=True
)

# ------------------------------------------------------------
# PAGE HEADER
# ------------------------------------------------------------
st.title("🏡 Liveable Neighborhoods")
st.subheader(f"🌿 Greenness in {city}")
st.caption("Explore how much green space exists across neighbourhoods. Taller and darker hexagons = more vegetation.")

# ------------------------------------------------------------
# LOAD DATA
# ------------------------------------------------------------
@st.cache_data(ttl=3600)
def load_greenness(city: str):
    sql = load_sql("app/sql/green_index.sql")
    return run_query(sql, params=[city])

with st.spinner("Loading greenness data..."):
    df = load_greenness(city)

if df.empty:
    st.warning("No greenness data available for this city.")
    st.stop()

df = df.rename(columns={"green_fraction": "green_index"})
df["green_index"] = df["green_index"].apply(lambda x: round(float(x), 2))

# ------------------------------------------------------------
# SUMMARY METRICS
# ------------------------------------------------------------
col1, col2, col3 = st.columns(3)
col1.metric("🌿 Avg Green Fraction", f"{df['green_index'].mean():.0%}")
col2.metric("🏆 Most Green Cell", f"{df['green_index'].max():.0%}")
col3.metric("🏙️ Least Green Cell", f"{df['green_index'].min():.0%}")

# ------------------------------------------------------------
# COLOR SCALE
# ------------------------------------------------------------
GREEN_CLASSES = [
    (0.00, 0.10, (240, 240, 240)),
    (0.10, 0.25, (247, 252, 245)),
    (0.25, 0.50, (229, 245, 224)),
    (0.50, 0.75, (199, 233, 192)),
    (0.75, 1.00, (0,   68,  27)),
]

def classify_green(v: float):
    for low, high, rgb in GREEN_CLASSES:
        if low <= v < high:
            return list(rgb)
    return list(GREEN_CLASSES[-1][2])

df["color"] = df["green_index"].apply(classify_green)

# ------------------------------------------------------------
# DYNAMIC MAP CENTER
# ------------------------------------------------------------
center_lat = df["lat"].mean()
center_lon = df["lon"].mean()

# ------------------------------------------------------------
# MAP
# ------------------------------------------------------------
layer = pdk.Layer(
    "H3HexagonLayer",
    data=df,
    get_hexagon="h3_cell",
    get_fill_color="color",
    get_elevation="green_index",
    elevation_scale=1000,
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
    tooltip={
        "html": "<b>Green fraction:</b> {green_index}",
        "style": {"backgroundColor": "#111418", "color": "#E6E6E6", "fontSize": "13px"}
    },
    map_style="https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
)

st.pydeck_chart(deck, use_container_width=True)