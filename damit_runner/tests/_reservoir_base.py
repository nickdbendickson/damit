"""Synthetic reservoir helpers from DamSafety Runner tests/test_reservoir_carve.py (DWR_Plugins),
shared by DamIT's test_reservoir_bed and test_reservoir_us. Not a test module."""

import numpy as np

from damit_runner.core import breach as br
from damit_runner.core import reservoir_carve as rc
from damit_runner.core import workflow
from damit_runner.core.grid import Grid
from damit_runner.core.units import ACFT, ACRE, FT

TOP = 100.0                  # m
H = 8.0                      # dam height, m: true bottom 92 m at the dam
WATER = TOP - 1.2            # LiDAR water surface
X0, Y0 = 500000.0, 5200000.0
DX = 5.0


def _true(X, Y):
    """The real ground (metres): a valley falling towards the dam (x = X0) with parabolic
    sides, an embankment 0 <= x <= 25 m, and the valley below the dam."""
    x, y = X - X0, Y - Y0
    up = 92.0 + 0.004 * np.clip(-x, 0, None) + 10.0 * (np.abs(y) / 220.0) ** 2
    down = 91.0 - 0.001 * np.clip(x, 0, None) + 10.0 * (np.abs(y) / 220.0) ** 2
    z = np.where(x < 0, up, down)
    emb = (x >= 0) & (x <= 25.0) & (np.abs(y) <= 400.0)
    return np.where(emb, np.maximum(z, TOP + 0.5), z)


def _lidar(X, Y):
    """What the LiDAR saw: the reservoir as a flat water surface (upstream only)."""
    z = _true(X, Y)
    return np.where((X - X0 < 0) & (z < WATER), WATER, z)


def _grid(fn, half=2600.0, dx=DX):
    n = int(2 * half / dx)
    xs = X0 - half + (np.arange(n) + 0.5) * dx
    ys = Y0 + half - (np.arange(n) + 0.5) * dx
    X, Y = np.meshgrid(xs, ys)
    return Grid(fn(X, Y), X0 - half, Y0 + half, dx, crs_wkt="EPSG:26914")


def _truth():
    """Storage (acre-ft) and surface area (ac) of the TRUE reservoir at the top of dam, over the
    same footprint rule the carve uses."""
    g = _grid(_true)
    F, _ = rc.footprint(g, (X0, Y0), (1.0, 0.0), TOP, rc.RADIUS_MAX_M)
    a = g.dx ** 2
    z = g.masked()
    return rc.dem_volume(z, F, a, TOP) / ACFT, rc.dem_area(z, F, a, TOP) / ACRE


def _dam(**k):
    v, sa = _truth()
    d = dict(dam_id="CARVE-1", dam_height_ft=H / FT, storage_top_acft=v,
             top_of_dam_ft=TOP / FT, surface_area_top_ac=sa, name="Synthetic carve")
    d.update(k)
    return br.DamData(**d)


class _Terrain(object):
    z_to_m = 1.0
    z_note = "metres (synthetic)"

    def __init__(self, fn):
        self.fn = fn

    def read(self, bounds, cell):
        xmin, ymin, xmax, ymax = bounds
        nx, ny = int(round((xmax - xmin) / cell)), int(round((ymax - ymin) / cell))
        X, Y = np.meshgrid(xmin + (np.arange(nx) + 0.5) * cell, ymax - (np.arange(ny) + 0.5) * cell)
        return Grid(self.fn(X, Y), xmin, ymax, cell, crs_wkt="EPSG:26914")

    def manning(self, bounds, cell):
        return None


def _gdal():
    try:
        from osgeo import gdal, osr
        return gdal, osr
    except ImportError:
        return None, None


