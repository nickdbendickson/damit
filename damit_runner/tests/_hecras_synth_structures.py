"""Synthetic road-over-channel terrain for test_hecras_a3_fixes: DamSafety Runner
tests/test_hecras_structures.py (ND South feet), trimmed to what the A3 / 78 h tests read."""
import numpy as np

from damit_runner.core import hecras_model as hm
from damit_runner.tests._dwr_registry import need_osgeo

EPSG = 2266                       # ND South, international ft (the model CRS and units)
X0, Y0 = 2700000.0, 480000.0
HALF = 3000.0                     # the 2D area: a 6,000 ft square
CELL = 100.0
PIX = 16.0
FLOOR, ROAD, CHANNEL = 1000.0, 1006.0, 996.0


def _gdal():
    need_osgeo()
    from osgeo import gdal, osr
    gdal.UseExceptions()
    return gdal, osr


def _terrain(path):
    """Flat ground at FLOOR; a road along y = Y0 (crest 30 ft wide at ROAD, 3:1 side slopes);
    a channel along x = X0 (40 ft wide, CHANNEL) that stops at the road (a culvert crossing)."""
    gdal, osr = _gdal()
    n = int(2 * (HALF + 400) / PIX)
    xs = X0 - HALF - 400 + (np.arange(n) + 0.5) * PIX
    ys = Y0 + HALF + 400 - (np.arange(n) + 0.5) * PIX
    X, Y = np.meshgrid(xs, ys)
    z = np.full(X.shape, FLOOR)
    dy = np.abs(Y - Y0)
    road = np.clip(ROAD - np.maximum(dy - 15.0, 0.0) / 3.0, FLOOR, ROAD)
    z = np.maximum(z, road)
    ch = (np.abs(X - X0) <= 20.0) & (dy > 45.0)
    z[ch] = CHANNEL
    ds = gdal.GetDriverByName("GTiff").Create(path, n, n, 1, gdal.GDT_Float32)
    ds.SetGeoTransform((X0 - HALF - 400, PIX, 0, Y0 + HALF + 400, 0, -PIX))
    s = osr.SpatialReference()
    s.ImportFromEPSG(EPSG)
    ds.SetProjection(s.ExportToWkt())
    ds.GetRasterBand(1).WriteArray(z.astype(np.float32))
    ds.GetRasterBand(1).SetNoDataValue(-9999)
    ds = None
    return path


def _perimeter():
    return np.array([[X0 - HALF, Y0 - HALF], [X0 + HALF, Y0 - HALF], [X0 + HALF, Y0 + HALF],
                     [X0 - HALF, Y0 + HALF]])


def _srs():
    s = hm.srs_from("EPSG:{}".format(EPSG))
    return s
