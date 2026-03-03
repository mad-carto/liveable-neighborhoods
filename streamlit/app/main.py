# 🌿Greenness

import streamlit as st
import pandas as pd
import pydeck as pdk
from google.cloud import bigquery
from h3 import h3

from streamlit.app.motherduck import run_query, load_sql



# ------------------------------------------------------------
# LOAD CITY LIST
# ------------------------------------------------------------
@st.cache_data
def load_cities():
    sql = """
        SELECT DISTINCT city
        FROM `liveable-neighbourhoods.dev_liveable_NH_raw_data.land_cover`
        ORDER BY city
    """
    return run_query(sql)["city"].tolist()

cities = load_cities()
city = st.sidebar.selectbox("Select city", cities)

# ------------------------------------------------------------
# PAGE CONFIG
# ------------------------------------------------------------
st.set_page_config(
    page_title="🏡Liveable Neighbourhoods",
    page_icon="",   # ← your emoji here
    layout="wide"
)
st.title(f"🏡 Liveable Neighbourhoods")
st.subheader(f"🌿 How green is your neighbourhood in {city}?")



# ------------------------------------------------------------
# SIDEBAR — GREENNESS LEGEND
# ------------------------------------------------------------
st.sidebar.markdown("### 🌱 Greenness Scale")

legend_css = """
<style>
.greenness-legend {
    width: 100%;
    height: 20px;
    border-radius: 4px;
    margin-bottom: 8px;
    background: linear-gradient(to right,
        rgb(240,240,240) 0%,
        rgb(229,245,224) 33%,
        rgb(199,233,192) 66%,
        rgb(0,68,27) 100%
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
st.sidebar.markdown("<div class='greenness-legend'></div>", unsafe_allow_html=True)

st.sidebar.markdown("""
<div class='legend-row'>
Low vegetation &nbsp;&nbsp;→&nbsp;&nbsp; High vegetation
</div>
""", unsafe_allow_html=True)

st.sidebar.markdown(
    """
    <div style="margin-top: 40px; font-size: 12px; color: #66CC99; font-weight: 600;">
        © <br>
        Guilhem Dubernet PPA<br>
        Julien Gaudemer <br>
        Madalina Gugulica
    </div>
    """,
    unsafe_allow_html=True
)



st.sidebar.markdown(
    """
    <div style='text-align:center; font-size:12px; margin-top:60px; opacity:0.7;'>
        The Greeness Index was calculated based on data from <i>ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021)
        processed by the ESA WorldCover consortium </i>
    </div>
    """,
    unsafe_allow_html=True
)

# ------------------------------------------------------------
# LOAD GREEN INDEX DATA
# ------------------------------------------------------------
@st.cache_data
def load_greenness(city: str):
    sql = load_sql("app/sql/green_index.sql")
    params = [bigquery.ScalarQueryParameter("city", "STRING", city)]
    df = run_query(sql, params=params)
    return df

df = load_greenness(city)

#---------------------------------------
#FIX H3 INDEX
#----------------------------------------

def fix_h3(h):
    lat, lon = h3.h3_to_geo(h)      # centroid of wrong H3
    fixed_h3 = h3.geo_to_h3(lon, lat, 7)   # swapped!
    return fixed_h3

df["h3_cell"] = df["h3_cell"].apply(fix_h3)
df["green_index"] = df["green_index"].apply(lambda x: float(f"{x:.2f}"))


if df.empty:
    st.warning("No greenness data available.")
    st.stop()


# ------------------------------------------------------------
# H3 COLOR SCALE
# ------------------------------------------------------------
GREEN_CLASSES = [
    (0.00, 0.10, (240,240,240)),
    (0.00, 0.25, (247, 252, 245)),
    (0.25, 0.50, (229, 245, 224)),
    (0.50, 0.75, (199, 233, 192)),
    (0.75, 1.00, (0,68,27)),
]


def classify_green(v: float):
    for low, high, rgb in GREEN_CLASSES:
        if low <= v < high:
            return list(rgb)
    return list(GREEN_CLASSES[-1][2])   # fallback

df["color"] = df["green_index"].apply(classify_green)


# ------------------------------------------------------------
# PYDECK MAP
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
    opacity=0.8,
)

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
    tooltip={"text": "Greenness: {green_index}"},
    map_style="https://basemaps.cartocdn.com/gl/positron-gl-style/style.json",
)

st.pydeck_chart(deck)


# ============================================================
# CITY-WIDE LAND COVER PERCENTAGE SUMMARY (TEXT + EMOJIS)
# ============================================================
st.subheader("🌍 City-wide Land Cover Overview")

# List all mapped components
cols = [
    "trees_m2",
    "grassland_m2",
    "cropland_m2",
    "built_m2",
    "bare_m2",
    "water_m2",
    "wetland_m2"
]

# Sum per city
totals = df[cols].sum()
total_area = totals.sum()

# Convert to percentages
pct = (totals / total_area * 100).round(1)

# Emoji mapping
EMOJIS = {
    "trees_m2": "🌳 Forest / Trees",
    "grassland_m2": "🌾 Grassland",
    "cropland_m2": "🌱 Cropland",
    "built_m2": "🏙️ Built-up Area",
    "bare_m2": "🏜️ Bare Soil",
    "water_m2": "🌊 Water",
    "wetland_m2": "🪵 Wetlands",
}

# Build nice text block
lines = []
for col in cols:
    label = EMOJIS[col]
    value = pct[col]
    lines.append(f"{label}: {value}%")

summary_text = "<br>".join(lines)

st.markdown(f"""
<div style='font-size:22px; line-height:1.6;'>
{summary_text}
</div>
""", unsafe_allow_html=True)
