"""Compute NDVI and NDWI rasters from cropped Sentinel-2 GeoTIFF bands."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from dune_ai_monitoring.preprocessing.indices import ndvi, ndwi

# Sentinel-2 SCL classes that mean "not usable for a surface index".
# 3 = cloud shadow, 8/9 = cloud medium/high probability, 10 = thin cirrus, 1 = saturated/defective.
INVALID_SCL_CLASSES = (1, 3, 8, 9, 10)


def _read_band(path: Path) -> tuple[np.ndarray, dict]:
    import rasterio

    with rasterio.open(path) as src:
        return src.read(1), src.profile.copy()


def _scl_on_band_grid(scl_path: Path, profile: dict) -> np.ndarray:
    """Read SCL (20 m) and resample it to the 10 m band grid using nearest-neighbour."""

    import rasterio
    from rasterio.enums import Resampling

    with rasterio.open(scl_path) as src:
        return src.read(
            1,
            out_shape=(profile["height"], profile["width"]),
            resampling=Resampling.nearest,
        )


def write_raster(path: Path, data: np.ndarray, profile: dict, dtype: str) -> Path:
    import rasterio

    out_profile = profile.copy()
    out_profile.update(count=1, dtype=dtype, nodata=np.nan if dtype == "float32" else 0, compress="deflate")
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", **out_profile) as dst:
        dst.write(data.astype(dtype), 1)
    return path


def build_indices(
    red_path: Path,
    green_path: Path,
    nir_path: Path,
    scl_path: Path,
    out_dir: Path,
    prefix: str,
) -> dict[str, Path]:
    """Write NDVI, NDWI and a valid-pixel mask. Masked pixels are NaN in the index rasters."""

    red, profile = _read_band(red_path)
    green, _ = _read_band(green_path)
    nir, _ = _read_band(nir_path)
    scl = _scl_on_band_grid(scl_path, profile)

    for name, band in (("green", green), ("nir", nir)):
        if band.shape != red.shape:
            raise ValueError(f"{name} band shape {band.shape} does not match red {red.shape}")

    valid = ~np.isin(scl, INVALID_SCL_CLASSES)
    ndvi_arr = np.where(valid, ndvi(nir, red), np.nan)
    ndwi_arr = np.where(valid, ndwi(green, nir), np.nan)

    return {
        "ndvi": write_raster(out_dir / f"{prefix}_ndvi.tif", ndvi_arr, profile, "float32"),
        "ndwi": write_raster(out_dir / f"{prefix}_ndwi.tif", ndwi_arr, profile, "float32"),
        "valid_mask": write_raster(out_dir / f"{prefix}_valid_mask.tif", valid.astype(np.uint8), profile, "uint8"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compute NDVI, NDWI and a valid-pixel mask from cropped bands.")
    parser.add_argument("--raw-dir", default="data/raw/sentinel2", help="Folder with the cropped band GeoTIFFs.")
    parser.add_argument("--out-dir", default="data/processed", help="Folder for the output rasters.")
    parser.add_argument("--date", default="2025_07", help="Date tag used in the input file names.")
    parser.add_argument("--prefix", default="dune_pilat", help="Prefix for the input and output file names.")
    args = parser.parse_args(argv)

    raw = Path(args.raw_dir)
    base = f"{args.prefix}"
    outputs = build_indices(
        red_path=raw / f"{base}_B04_{args.date}.tif",
        green_path=raw / f"{base}_B03_{args.date}.tif",
        nir_path=raw / f"{base}_B08_{args.date}.tif",
        scl_path=raw / f"{base}_SCL_{args.date}.tif",
        out_dir=Path(args.out_dir),
        prefix=f"{base}_{args.date}",
    )
    for name, path in outputs.items():
        print(f"{name}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
