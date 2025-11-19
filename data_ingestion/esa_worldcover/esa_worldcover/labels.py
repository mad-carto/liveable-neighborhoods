import enum
import numpy as np

class LabelsClasses(enum.Enum):
    NO_DATA = (0, 'nodata')
    TREE    = (10, 'trees')
    SHRUB   = (20, 'shrubland')
    GRASS   = (30, 'grassland')
    CROP    = (40, 'cropland')
    BUILT   = (50, 'built')
    BARE    = (60, 'bare')
    SNOW    = (70, 'snow')
    WATER   = (80, 'water')
    WETLAND = (90, 'wetland')
    MANGROVE= (95, 'mangroves')
    LICHEN  = (100, 'lichen')

    def __init__(self, id, cls):
        self.id = id                # numeric value in raster
        self.cls = cls       # simple short label

# ---- Assigning Labels ---- #

# Numeric class → short name (lowercase, easy for analytics)
ESA_CLASS = {lc.id: lc.cls for lc in LabelsClasses}
