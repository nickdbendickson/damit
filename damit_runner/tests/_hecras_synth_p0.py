"""Synthetic dam folder for test_hecras_a3_fixes: DamSafety Runner tests/test_hecras_p0.py (a valley
with a 10 m dam, as a finished run leaves it), trimmed to what build_model reads. DamIT does not
carry that test file or HEC's keyword list, so the keyword check is not ported."""
import json
import os

import numpy as np

from damit_runner.core import hecras
from damit_runner.flood import breach as br

X0, Y0 = 500000.0, 5200000.0          # NAD83 / UTM 14N: lon -99, lat 46.9 (ND South zone)
FLOOR_M, H_M = 300.0, 10.0
TOP_M = FLOOR_M + H_M
HILL = (X0 - 280.0, Y0 - 280.0)       # 396 m from the dam point, 40 m above the floor


def _gdal():
    try:
        from osgeo import gdal, osr
        gdal.UseExceptions()
        return gdal, osr
    except ImportError:
        return None, None


def _ground(X, Y, hill=True):
    """A valley sloping south (the flow), walls 2% each side, a 10 m dam along y = Y0 for
    |x - X0| <= 250 m, and a hill to the south-west."""
    z = FLOOR_M + 0.002 * (Y - Y0) + 0.02 * np.abs(X - X0)
    dam = (np.abs(Y - Y0) <= 15.0) & (np.abs(X - X0) <= 250.0)
    z = np.where(dam, np.maximum(z, TOP_M), z)
    if hill:
        z = z + 40.0 * np.exp(-((X - HILL[0]) ** 2 + (Y - HILL[1]) ** 2) / (2 * 60.0 ** 2))
    return z


def _tif(path, a, x0, ytop, dx, epsg=26914):
    gdal, osr = _gdal()
    ds = gdal.GetDriverByName("GTiff").Create(path, a.shape[1], a.shape[0], 1, gdal.GDT_Float32)
    ds.SetGeoTransform((x0, dx, 0, ytop, 0, -dx))
    s = osr.SpatialReference()
    s.ImportFromEPSG(epsg)
    ds.SetProjection(s.ExportToWkt())
    b = ds.GetRasterBand(1)
    b.SetNoDataValue(-9999.0)
    b.WriteArray(a.astype(np.float32))
    ds = None


def _dam(**k):
    d = dict(dam_id="SYN-1", dam_height_ft=H_M / 0.3048, storage_top_acft=600.0,
             top_of_dam_ft=TOP_M / 0.3048, name="Synthetic")
    d.update(k)
    return br.DamData(**d)


def _run(folder, inflow_xy=(X0, Y0 - 60.0), dam=None, dam_json_len_ft=None):
    """A dam folder as a finished Runner run leaves it (only what build_model reads)."""
    dam = dam or _dam()
    dx = 10.0
    x0, x1, y0, y1 = X0 - 3000, X0 + 3000, Y0 - 6000, Y0 + 2500
    nx, ny = int((x1 - x0) / dx), int((y1 - y0) / dx)
    X, Y = np.meshgrid(x0 + (np.arange(nx) + 0.5) * dx, y1 - (np.arange(ny) + 0.5) * dx)
    dem = os.path.join(folder, "dem.tif")
    _tif(dem, _ground(X, Y), x0, y1, dx)
    depth = np.where((Y < Y0 - 20) & (Y > Y0 - 5000) & (np.abs(X - X0) < 400.0), 1.5, -9999.0)
    _tif(os.path.join(folder, "Depth (Max).tif"), depth / 1.0, x0, y1, dx)
    m = os.path.join(folder, hecras.MODEL_FOLDER)
    os.makedirs(m)
    hy = br.make_hydrograph(dam, br.METHOD_PIPING)
    hy.to_csv(os.path.join(m, hecras.HYDROGRAPH_CSV))
    rep = {"tool": "ND Dam Breach Runner test", "dam": br.dam_to_dict(dam), "dam_xy": [X0, Y0],
           "hydrograph": hy.summary(), "scenario": "sunny",
           "work_crs": "EPSG:26914", "dem_z_to_m": 1.0, "dem_elevation_units": "metres",
           "settings": {"cell_size_m": 20.0, "manning_n": 0.06, "input_files": {"DEM": dem}},
           "summary": {"latest_arrival_hr": 2.0, "max_velocity_fps": 10.0, "max_depth_ft": 5.0}}
    if inflow_xy is not None:
        rep["inflow_point"] = {"xy": list(inflow_xy), "how": "test"}
    with open(os.path.join(m, hecras.RUN_REPORT_JSON), "w", encoding="utf-8") as f:
        json.dump(rep, f)
    if dam_json_len_ft:
        with open(os.path.join(folder, "dam.json"), "w", encoding="utf-8") as f:
            json.dump({"format": "nd_dam_suite/dam_record", "format_version": 1,
                       "fields": {"dam_id": "SYN-1", "dam_length_ft": dam_json_len_ft}}, f)
    return dem


def _skip():
    return _gdal()[0] is None
