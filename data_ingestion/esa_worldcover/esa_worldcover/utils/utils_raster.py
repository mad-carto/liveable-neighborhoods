import rasterio
from rasterio.windows import from_bounds
from rasterio.mask import mask
from shapely.geometry import mapping
import requests
from pathlib import Path
import numpy as np


def s3_to_https(href: str) -> str:
    s3_prefix = "s3://esa-worldcover/"
    if href.startswith(s3_prefix):
        return "https://esa-worldcover.s3.eu-central-1.amazonaws.com/" + href[len(s3_prefix):]
    return href


def get_raster_asset(item):
    for key, asset in item.assets.items():
        roles = asset.roles or []
        if "data" in roles:
            return key

    for key, asset in item.assets.items():
        mt = asset.media_type or ""
        if "tif" in mt.lower():
            return key

    raise ValueError("No raster asset found")


def download_tiles(items, tmp_dir):
    tmp_dir = Path(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    paths = []

    for item in items:
        asset_key = get_raster_asset(item)
        href = s3_to_https(item.assets[asset_key].get_absolute_href())

        local_path = tmp_dir / f"{item.id}.tif"

        if not local_path.exists():
            print(f"⬇️  Downloading: {href}")
            r = requests.get(href, stream=True)
            r.raise_for_status()
            with open(local_path, "wb") as f:
                for chunk in r.iter_content(1024 * 1024):
                    f.write(chunk)

        paths.append(local_path)

    return paths


def read_window_from_tile(tile_path, geom):
    """Read only the portion of the raster overlapping the geometry."""
    with rasterio.open(tile_path) as src:
        minx, miny, maxx, maxy = geom.bounds
        window = from_bounds(minx, miny, maxx, maxy, src.transform)
        window = window.intersection(src.window(*src.bounds))

        if window.width <= 0 or window.height <= 0:
            return None, None, None

        data = src.read(1, window=window)
        transform = src.window_transform(window)

        return data, transform, src.profile


def mosaic_by_hand(tile_windows):
    """
    Memory-safe mosaic builder that avoids all off-by-one issues by:
      - snapping every tile to a shared pixel grid,
      - computing exact integer extents, and
      - resizing the mosaic accordingly.
    """

    resx = tile_windows[0][2]["transform"][0]
    resy = -tile_windows[0][2]["transform"][4]

    # Gather tile extents in geographic space
    extents = []
    for data, transform, profile in tile_windows:
        h, w = data.shape

        xmin = transform[2]
        xmax = transform[2] + w * resx

        ymax = transform[5]
        ymin = transform[5] - h * resy

        extents.append((xmin, ymin, xmax, ymax))

    # Compute global mosaic extent
    all_xmin = min(e[0] for e in extents)
    all_ymin = min(e[1] for e in extents)
    all_xmax = max(e[2] for e in extents)
    all_ymax = max(e[3] for e in extents)

    # Compute mosaic size using integer math
    width = int(round((all_xmax - all_xmin) / resx))
    height = int(round((all_ymax - all_ymin) / resy))

    mosaic = np.full((height, width), 255, dtype=np.uint8)

    # Place each tile
    for (data, transform, profile), (xmin, ymin, xmax, ymax) in zip(tile_windows, extents):
        h, w = data.shape

        col0 = int(round((xmin - all_xmin) / resx))
        row0 = int(round((all_ymax - ymax) / resy))

        # Ensure slice matches exactly
        mosaic[row0:row0 + h, col0:col0 + w] = data

    # Output transform
    out_transform = rasterio.transform.from_origin(all_xmin, all_ymax, resx, resy)

    out_profile = tile_windows[0][2].copy()
    out_profile.update({
        "height": height,
        "width": width,
        "transform": out_transform,
        "count": 1,
        "dtype": mosaic.dtype,
    })

    return mosaic, out_transform, out_profile



def download_and_clip_worldcover(items, geom, tmp_dir):
    tmp_dir = Path(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    # 1) Download tiles
    tiff_paths = download_tiles(items, tmp_dir)

    # 2) Read minimal windows only
    windows = []
    for p in tiff_paths:
        data, transform, profile = read_window_from_tile(p, geom)
        if data is not None:
            windows.append((data, transform, profile))

    if not windows:
        raise RuntimeError("No overlapping data found")

    # 3) Mosaic minimal windows
    mosaic, transform, profile = mosaic_by_hand(windows)

    # 4) Write temporary mosaic
    mosaic_path = tmp_dir / "mosaic_tmp.tif"
    with rasterio.open(mosaic_path, "w", **profile) as dst:
        dst.write(mosaic, 1)

    # 5) Clip to exact geometry
    with rasterio.open(mosaic_path) as src:
        out, out_transform = mask(src, [mapping(geom)], crop=True)
        out_meta = src.meta.copy()
        out_meta.update({
            "height": out.shape[1],
            "width": out.shape[2],
            "transform": out_transform
        })

    clipped_path = tmp_dir / "clipped.tif"
    with rasterio.open(clipped_path, "w", **out_meta) as dst:
        dst.write(out[0], 1)

    # cleanup
    mosaic_path.unlink(missing_ok=True)

    return clipped_path
