import pydeck as pdk

# -------------------------
# Greenness
# -------------------------
def create_green_layer(df):
    return pdk.Layer(
        "H3HexagonLayer",
        data=df,
        get_hexagon="h3_cell",
        get_fill_color="[255 * (1 - green_index), 255 * green_index, 60]",
        get_elevation="green_index",
        elevation_scale=100,
        extruded=True,
        pickable=True
    )

# -------------------------
# Air Quality Layer
# -------------------------
def create_aq_layer(df, value_col):
    return pdk.Layer(
        "H3HexagonLayer",
        data=df,
        get_hexagon="h3_cell",
        get_fill_color=f"[255 * ({value_col} / 50), 150, 120]",
        get_elevation=value_col,
        elevation_scale=50,
        extruded=True,
        pickable=True
    )

# -------------------------
# Heat exposure layer (if available)
# -------------------------
def create_heat_layer(df):
    return pdk.Layer(
        "H3HexagonLayer",
        data=df,
        get_hexagon="h3_cell",
        get_fill_color="[255, 140, 0]",
        get_elevation="heat_index",
        elevation_scale=100,
        extruded=True,
        pickable=True
    )
