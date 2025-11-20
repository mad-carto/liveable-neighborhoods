import pandas as pd
import gcsfs
import os
import h3


def load_city_grid(path):
    """
    Loads ESA H3 grid. Returns:
        city_hexes      → ALL cells (interior + boundary)
        boundary_cells  → subset of cells on boundary
    """

    # -----------------------------------------------------------
    # Load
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

    city_hexes = df["h3_cell"].astype(str).tolist()
    city_hex_set = set(city_hexes)

    # -----------------------------------------------------------
    # Detect boundary vs interior
    # -----------------------------------------------------------
    boundary_cells = []
    interior_cells = []

    for cell in city_hexes:
        neighbors = h3.k_ring(cell, 1) - {cell}

        if any(n not in city_hex_set for n in neighbors):
            boundary_cells.append(cell)
        else:
            interior_cells.append(cell)

    print(f"🔹 Loaded ESA grid with {len(city_hexes)} cells")
    print(f"   → Boundary cells: {len(boundary_cells)}")
    print(f"   → Interior cells: {len(interior_cells)}")

    # -----------------------------------------------------------
    # FIX: Return ALL cells, not only interior ones
    # -----------------------------------------------------------
    return city_hexes, boundary_cells
