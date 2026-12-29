import tempfile
import unittest
from pathlib import Path

import numpy as np


class SceneIndicesTests(unittest.TestCase):
    def test_build_indices_masks_clouds_and_resamples_scl(self):
        import rasterio
        from rasterio.transform import from_origin

        from dune_ai_monitoring.preprocessing.scene_indices import build_indices

        def write(path, data, dtype, res):
            profile = {"driver": "GTiff", "height": data.shape[0], "width": data.shape[1], "count": 1,
                       "dtype": dtype, "crs": "EPSG:32630", "transform": from_origin(600000, 5000000, res, res)}
            with rasterio.open(path, "w", **profile) as dst:
                dst.write(data.astype(dtype), 1)

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            # 10 m bands, 4 x 4 pixels. Red 1000, NIR 3000, green 2000 everywhere.
            write(root / "red.tif", np.full((4, 4), 1000), "uint16", 10)
            write(root / "green.tif", np.full((4, 4), 2000), "uint16", 10)
            write(root / "nir.tif", np.full((4, 4), 3000), "uint16", 10)
            # SCL at 20 m, 2 x 2. Top-left class 9 (cloud) masks a 10 m quarter of the scene.
            write(root / "scl.tif", np.array([[9, 4], [4, 4]]), "uint8", 20)

            outputs = build_indices(root / "red.tif", root / "green.tif", root / "nir.tif",
                                    root / "scl.tif", root / "out", "test")

            with rasterio.open(outputs["ndvi"]) as src:
                ndvi = src.read(1)
            with rasterio.open(outputs["valid_mask"]) as src:
                mask = src.read(1)

        # NDVI = (3000 - 1000) / 4000 = 0.5 on clear pixels.
        self.assertAlmostEqual(float(ndvi[3, 3]), 0.5, places=4)
        # The top-left 20 m (2 x 2 pixels at 10 m) is cloud, so it is NaN and invalid.
        self.assertTrue(np.isnan(ndvi[0, 0]))
        self.assertTrue(np.isnan(ndvi[1, 1]))
        self.assertEqual(int(mask[0, 0]), 0)
        self.assertEqual(int(mask[3, 3]), 1)


if __name__ == "__main__":
    unittest.main()
