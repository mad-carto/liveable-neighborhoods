import enum
import numpy as np

class LabelsColors(enum.Enum):
    NO_DATA = (0, 'nodata', 'nodata', 'No Data')
    TREE    = (10, 'tree', 'tree', 'Trees')
    SHRUB   = (20, 'shrub', 'shrub', 'Shrubland')
    GRASS   = (30, 'grass', 'grass', 'Grassland')
    CROP    = (40, 'crop', 'crop', 'Cropland')
    BUILT   = (50, 'built', 'built', 'Built-up')
    BARE    = (60, 'bare', 'bare', 'Bare')
    SNOW    = (70, 'snow', 'snow', 'Snow/Ice')
    WATER   = (80, 'water', 'water', 'Water')
    WETLAND = (90, 'wetland', 'wetland', 'Wetland')
    MANGROVE= (95, 'mangrove','mangrove','Mangroves')
    LICHEN  = (100, 'lichen', 'lichen', 'Lichen/Moss')

    def __init__(self, id, short, long, human):
        self.id = id                # numeric value in raster
        self.short = short          # simple short label
        self.long = long            # long analytic label
        self.human = human          # human readable label

# ---- Analytics Mappings ---- #

# Numeric class → human-readable name
ESA_CLASS_HUMAN = {lc.id: lc.human for lc in LabelsColors}

# Numeric class → short name (lowercase, easy for analytics)
ESA_CLASS_SHORT = {lc.id: lc.short for lc in LabelsColors}
