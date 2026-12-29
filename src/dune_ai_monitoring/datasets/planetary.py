"""Planetary Computer STAC helpers for Sentinel-2 imagery."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any
from urllib import parse, request

PLANETARY_STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
PLANETARY_SAS_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token"
SENTINEL2_COLLECTION = "sentinel-2-l2a"


def search_sentinel2_items(
    bbox: tuple[float, float, float, float],
    date_range: str,
    *,
    max_cloud_cover: float = 20.0,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Search Planetary Computer for Sentinel-2 L2A STAC items."""

    payload = {
        "collections": [SENTINEL2_COLLECTION],
        "bbox": list(bbox),
        "datetime": date_range,
        "query": {"eo:cloud_cover": {"lt": max_cloud_cover}},
        "limit": limit,
    }
    response = _json_request(PLANETARY_STAC_URL, payload)
    return list(response.get("features", []))


def select_least_cloudy(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Select the least cloudy STAC item from search results."""

    if not items:
        raise ValueError("no Sentinel-2 items matched the search")
    return min(items, key=lambda item: item.get("properties", {}).get("eo:cloud_cover", 100.0))


def signed_asset_href(item: dict[str, Any], asset_key: str) -> str:
    """Return a signed href for one item asset."""

    assets = item.get("assets", {})
    if asset_key not in assets:
        available = ", ".join(sorted(assets))
        raise ValueError(f"asset '{asset_key}' not found. Available assets: {available}")

    token_url = f"{PLANETARY_SAS_URL}/{SENTINEL2_COLLECTION}"
    with request.urlopen(token_url) as response:
        token_payload = json.loads(response.read().decode("utf-8"))
    token = token_payload["token"]
    href = assets[asset_key]["href"]
    separator = "&" if parse.urlparse(href).query else "?"
    return f"{href}{separator}{token}"


def download_asset(href: str, destination: str | Path) -> Path:
    """Download an asset href to a local file."""

    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with request.urlopen(href) as response, path.open("wb") as handle:
        shutil.copyfileobj(response, handle)
    return path


def crop_geotiff_to_bbox(path: str | Path, bbox: tuple[float, float, float, float]) -> Path:
    """Crop a GeoTIFF in place to a lon/lat bounding box.

    Sentinel-2 assets cover a whole 110 km tile, so a full band is hundreds of megabytes even when
    the area of interest is a few kilometres wide. The bounding box is converted into the file's
    own coordinate system, the pixels inside it are kept, and the file is replaced with the result.
    """

    import rasterio  # imported here so the rest of the package works without the GeoTIFF library
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds

    path = Path(path)
    temp_path = path.with_suffix(".cropping.tif")
    with rasterio.open(path) as src:
        west, south, east, north = transform_bounds("EPSG:4326", src.crs, *bbox)
        window = from_bounds(west, south, east, north, transform=src.transform)
        window = window.round_offsets().round_lengths()
        if window.width <= 0 or window.height <= 0:
            raise ValueError(f"bounding box {bbox} does not overlap the GeoTIFF {path.name}")
        data = src.read(window=window)
        profile = src.profile.copy()
        profile.update(
            height=data.shape[1],
            width=data.shape[2],
            transform=src.window_transform(window),
            compress="deflate",
        )
        with rasterio.open(temp_path, "w", **profile) as dst:
            dst.write(data)
    temp_path.replace(path)
    return path


def item_datetime(item: dict[str, Any]) -> str | None:
    """Return the date portion of a STAC item's datetime."""

    value = item.get("properties", {}).get("datetime")
    return value[:10] if value else None


def item_cloud_cover(item: dict[str, Any]) -> float | None:
    """Return a STAC item's cloud cover if present."""

    value = item.get("properties", {}).get("eo:cloud_cover")
    return float(value) if value is not None else None


def _json_request(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req = request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with request.urlopen(req) as response:
        return json.loads(response.read().decode("utf-8"))

