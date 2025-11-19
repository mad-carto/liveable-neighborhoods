import numpy as np
import h3


# ---------------------------------------------------------------------------
# H3 + GEODESIC UTILS
# ---------------------------------------------------------------------------

def haversine(lat1, lon1, lat2, lon2):
    """
    Compute the great-circle (Haversine) distance between two lat/lon points.
    Output in meters.

    We use Haversine because:
    - H3 cell size at resolution 7 is ~1.2 km
    - degrees of lat/lon are not uniform
    - air quality interpolations require physically meaningful distances
    """
    R = 6371000  # Earth's radius in meters

    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        np.sin(dlat / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2) ** 2
    )
    c = 2 * np.arctan2(np.sqrt(a), np.sqrt(1 - a))

    return R * c
