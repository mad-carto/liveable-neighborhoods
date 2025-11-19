import pandas as pd
import gcsfs
import os
import h3

def load_city_grid(path):
    """
    Loads ESA H3 grid from GCS or local file.
    Automatically determines boundary cells based on H3 adjacency.
    """

    # -----------------------------------------------------------
    # Load dataframe (GCS or local)
    # -----------------------------------------------------------
    if path.startswith("gs://"):
        fs = gcsfs.GCSFileSystem()
        print(f"🔹 Reading ESA grid from GCS: {path}")
        with fs.open(path, "rb") as f:
            df = pd.read_parquet(f)
    else:
        print(f"🔹 Reading ESA grid locally: {path}")
        if not os.path.exists(path):
            raise FileNotFoundError(f"ESA grid not found: {path}")
        df = pd.read_parquet(path)

    # -----------------------------------------------------------
    # Validate
    # -----------------------------------------------------------
    if "h3_cell" not in df.columns:
        raise ValueError("ESA grid missing required column 'h3_cell'.")

    # Make list of all H3 cells in the grid
    city_hexes = df["h3_cell"].astype(str).tolist()
    city_hex_set = set(city_hexes)

    # -----------------------------------------------------------
    # AUTO-DETECT boundary cells
    # -----------------------------------------------------------
    boundary_cells = []
    interior_cells = []

    for cell in city_hexes:
        neighbors = h3.k_ring(cell, 1) - {cell}

        # if ANY neighbor is not in the grid → boundary
        if any(n not in city_hex_set for n in neighbors):
            boundary_cells.append(cell)
        else:
            interior_cells.append(cell)

    print(f"🔹 Loaded ESA grid with {len(city_hexes)} cells")
    print(f"   → Boundary cells: {len(boundary_cells)}")
    print(f"   → Interior cells: {len(interior_cells)}")

    return interior_cells, boundary_cells
