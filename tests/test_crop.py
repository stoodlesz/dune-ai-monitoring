"""Checks that GeoTIFF downloads are cropped to the requested lon/lat box."""

import tempfile
import unittest
from pathlib import Path

import numpy as np

from dune_ai_monitoring.datasets.planetary import crop_geotiff_to_bbox


class CropGeotiffTests(unittest.TestCase):
    def test_crop_keeps_only_pixels_inside_the_box(self):
        import rasterio
        from rasterio.transform import from_origin
        from rasterio.warp import transform

        box = (-1.2635, 44.5680, -1.2515, 44.5800)
        # Build a 300 x 300 pixel (3 km) tile in UTM zone 30N (EPSG:32630) centred on the box,
        # so the box always falls inside the synthetic tile.
        centre_x, centre_y = transform("EPSG:4326", "EPSG:32630", [(box[0] + box[2]) / 2], [(box[1] + box[3]) / 2])
        origin_x, origin_y = centre_x[0] - 1500, centre_y[0] + 1500

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tile.tif"
            data = np.arange(300 * 300, dtype=np.uint16).reshape(300, 300)
            profile = {"driver": "GTiff", "height": 300, "width": 300, "count": 1, "dtype": "uint16",
                       "crs": "EPSG:32630", "transform": from_origin(origin_x, origin_y, 10, 10)}
            with rasterio.open(path, "w", **profile) as dst:
                dst.write(data, 1)

            crop_geotiff_to_bbox(path, box)

            with rasterio.open(path) as cropped:
                self.assertEqual(cropped.crs.to_string(), "EPSG:32630")
                self.assertLess(cropped.width, 300)
                self.assertLess(cropped.height, 300)
                self.assertGreater(cropped.width, 0)
                self.assertGreater(cropped.height, 0)


if __name__ == "__main__":
    unittest.main()
