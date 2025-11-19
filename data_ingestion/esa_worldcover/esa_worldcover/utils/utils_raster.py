import rasterio
from rasterio.merge import merge
from rasterio.mask import mask
from rasterio.shutil import copy as rio_copy
from pathlib import Path


# ------------------------------------------------------------
# Convert S3 → HTTPS
# ------------------------------------------------------------

def s3_to_https(href: str) -> str:
    s3_prefix = "s3://esa-worldcover/"
    if href.startswith(s3_prefix):
        return "https://esa-worldcover.s3.eu-central-1.amazonaws.com/" + href[len(s3_prefix):]
    return href


# ------------------------------------------------------------
# Detect correct raster asset from STAC item
# ------------------------------------------------------------

def get_raster_asset(item):
    """
    Return the primary ESA WorldCover raster asset.

    We filter assets by STAC 'roles':
        - roles=["data"] → land cover raster
        - roles=["metadata"], ["quality"], etc. → ignore
    """
    # 1. Prefer assets labeled as "data"
    for key, asset in item.assets.items():
        roles = asset.roles or []
        if "data" in roles:
            return key

    # 2. Fallback: TIFF-like file
    for key, asset in item.assets.items():
        mt = asset.media_type or ""
        if "tif" in mt.lower() or "image/tiff" in mt.lower():
            return key

    raise ValueError(
        f"No valid raster asset found in item {item.id}. "
        f"Assets: {list(item.assets.keys())}"
    )


# ------------------------------------------------------------
# Download tiles
# ------------------------------------------------------------

def download_tiles(items, tmp_dir):
    tmp_dir = Path(tmp_dir)
    paths = []

    for item in items:
        asset_key = get_raster_asset(item)
        asset = item.assets[asset_key]

        href = s3_to_https(asset.get_absolute_href())

        print(f"⬇️  Downloading: {href}")

        out_path = tmp_dir / f"{item.id}.tif"
        rio_copy(href, out_path)
        paths.append(out_path)

    return paths


# ------------------------------------------------------------
# Mosaic tiles
# ------------------------------------------------------------

def mosaic_tiles(tiff_paths):
    srcs = [rasterio.open(p) for p in tiff_paths]

    mosaic, transform = merge(srcs)   # may return 3D or 4D

    # -------------------------------
    # FIX: remove all singleton dims
    # -------------------------------
    mosaic = mosaic.squeeze()
    print("🔍 RAW mosaic shape returned by merge():", mosaic.shape)

    # mosaic should now be 2D or 3D
    # Ensure it’s shaped (1, H, W)
    if mosaic.ndim == 2:
        mosaic = mosaic.reshape(1, mosaic.shape[0], mosaic.shape[1])
    elif mosaic.ndim != 3:
        raise ValueError(f"Unexpected mosaic shape after squeeze: {mosaic.shape}")

    # Prepare profile
    profile = srcs[0].profile.copy()
    profile.update({
        "height": mosaic.shape[1],
        "width": mosaic.shape[2],
        "transform": transform,
        "count": 1,
        "dtype": mosaic.dtype,
    })

    for s in srcs:
        s.close()

    return mosaic, transform, profile



# ------------------------------------------------------------
# Clip mosaic
# ------------------------------------------------------------

def clip_mosaic(mosaic, transform, profile, geom, tmp_dir):
    tmp_dir = Path(tmp_dir)
    tmp_dir.mkdir(exist_ok=True, parents=True)

    mosaic_path = tmp_dir / "mosaic.tif"
    clipped_path = tmp_dir / "clipped.tif"

    # ---- Save mosaic to disk (NOT MemoryFile) ----
    profile.update({
        "height": mosaic.shape[1],
        "width": mosaic.shape[2],
        "transform": transform,
        "count": 1,
        "dtype": mosaic.dtype,
    })

    with rasterio.open(mosaic_path, "w", **profile) as dst:
        dst.write(mosaic[0], 1)

    # ---- Now open the mosaic from disk and clip it ----
    with rasterio.open(mosaic_path) as src:
        out_image, out_transform = mask(
            src, [geom.__geo_interface__], crop=True
        )
        out_meta = src.meta.copy()

    out_meta.update({
        "height": out_image.shape[1],
        "width": out_image.shape[2],
        "transform": out_transform,
        "count": 1,
    })

    # ---- Save clipped result ----
    with rasterio.open(clipped_path, "w", **out_meta) as dst:
        dst.write(out_image[0], 1)

    # Cleanup mosaic file
    mosaic_path.unlink(missing_ok=True)

    return clipped_path

# ------------------------------------------------------------
# Combined step
# ------------------------------------------------------------

def download_and_clip_worldcover(items, geom, tmp_dir):
    tmp_dir = Path(tmp_dir)
    tmp_dir.mkdir(exist_ok=True, parents=True)

    tiff_paths = download_tiles(items, tmp_dir)
    mosaic, transform, profile = mosaic_tiles(tiff_paths)
    clipped = clip_mosaic(mosaic, transform, profile, geom, tmp_dir)

    for p in tiff_paths:
        try: p.unlink()
        except: pass

    return clipped
