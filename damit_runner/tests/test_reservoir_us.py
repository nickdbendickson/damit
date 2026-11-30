"""DamIT Runner 0.20.0: the reservoir bed for U.S. dams (flood/reservoir_us.py). The target from the NID
(maximum at the top of dam, or normal below the LiDAR water), a user stage-storage table, a GLOBathy curve
or the lake area x 0.30 x the dam height; the red flags; the 50 ac-ft floor; one check on a synthetic DEM
file (the winding valley of test_reservoir_bed)."""
import os
import shutil
import tempfile

import numpy as np

from damit_runner.core import reservoir_carve as rc
from damit_runner.core.units import ACFT, ACRE, FT
from damit_runner.flood import reservoir_us as RU
from damit_runner.tests import _reservoir_base as base
from damit_runner.tests import test_reservoir_bed as tb
from damit_runner.tests._dwr_registry import Skip, make_case, need_osgeo, test

X0, Y0, TOP, H = base.X0, base.Y0, base.TOP, base.H


def _csv(path, text):
    with open(path, "w") as fh:
        fh.write(text)
    return path


@test
def reservoir_us_names_and_plausible():
    assert RU.normalize_bed(None) == "off" and RU.normalize_bed("Valley") == "valley"
    assert RU.normalize_bed(1) == "bowl" and RU.normalize_bed(9) == "off"
    assert RU.normalize_target(None) == "max" and RU.normalize_target(1) == "normal"
    assert RU.normalize_target("Normal pool") == "normal"
    assert RU.plausible(None, 10, 10) == (False, "not given")
    assert RU.plausible(50, 10, 10)[0]
    assert not RU.plausible(150, 10, 10)[0], "more than area x height"
    assert not RU.plausible(1, 10, 10)[0], "under 2% of area x height"


@test
def reservoir_us_target_order():
    p = dict(max_storage_acft=1000.0, normal_storage_acft=300.0, nid_area_ac=60.0, height_ft=20.0,
             top_ft=1500.0)
    t = RU.resolve_target(p)
    assert t["acft"] == 1000.0 and t["at"] == "top" and t["source"] == "NID maximum storage"
    t = RU.resolve_target(dict(p, reservoir_target="normal"))
    assert t["acft"] == 300.0 and t["at"] == "water" and t["choice"] == "normal"
    # an implausible normal storage: area x 0.30 x height (GLOBathy only without an area or height)
    assert RU.AREA_DEPTH_FACTOR == 0.30
    notes = []
    t = RU.resolve_target(dict(p, reservoir_target="normal", normal_storage_acft=5000.0), notes)
    assert t["at"] == "water" and abs(t["acft"] - 60.0 * 0.30 * 20.0) < 1e-9, t
    assert "more than the lake area" in notes[0] and "x 0.3 x" in notes[0]
    tmp = tempfile.mkdtemp()
    try:
        g = _csv(os.path.join(tmp, "globathy.csv"), "depth_m,area_m2,volume_m3\n0,0,0\n2,1e5,1233481.84\n")
        notes = []
        t = RU.resolve_target(dict(p, reservoir_target="normal", normal_storage_acft=None,
                                   reservoir_globathy=g), notes)
        assert abs(t["acft"] - 360.0) < 1e-9 and t["source"].startswith("lake area"), t
        assert abs(t["globathy_acft"] - 1000.0) < 1e-6 and "cross-check" in notes[0], notes
        t = RU.resolve_target(dict(p, reservoir_target="normal", normal_storage_acft=None, nid_area_ac=None,
                                   reservoir_globathy=g))
        assert abs(t["acft"] - 1000.0) < 1e-6 and t["source"].startswith("the GLOBathy curve")
        c = _csv(os.path.join(tmp, "curve.csv"), "Elevation_ft,Storage_acft\n1480,0\n1490,400\n1500,900\n")
        t = RU.resolve_target(dict(p, reservoir_curve=c))
        assert t["acft"] == 900.0 and t["at"] == "top" and t["curve"][0] == [1480.0, 0.0]
        notes = []
        t = RU.resolve_target(dict(p, reservoir_curve=c, top_ft=1505.0), notes)
        assert t["acft"] == 900.0 and "ends at" in notes[0]
        try:
            RU.read_curve(_csv(os.path.join(tmp, "bad.csv"), "a,b\n1,2\n3,4\n"))
        except ValueError:
            pass
        else:
            raise AssertionError("a table with no elevation column was read")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert RU.resolve_target(dict(max_storage_acft=None, height_ft=None), []) is None


@test
def reservoir_us_off_and_small_pond():
    assert RU.check({"reservoir_bed": "off"}, None, {}, "/nonexistent", log=lambda m: None) is None
    out = RU.check({"reservoir_bed": "valley", "max_storage_acft": 20.0}, None, {}, "/nonexistent",
                   log=lambda m: None)
    assert not out["applied"] and "small pond" in out["why"]
    assert RU.banner_lines(out) == []


def _write_dem(path, fn, half=2600.0, dx=5.0):
    from osgeo import gdal, osr
    g = base._grid(fn, half=half, dx=dx)
    ny, nx = g.data.shape
    ds = gdal.GetDriverByName("GTiff").Create(path, nx, ny, 1, gdal.GDT_Float32)
    ds.SetGeoTransform((g.x0, g.dx, 0.0, g.y0, 0.0, -g.dx))
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(26914)
    ds.SetProjection(sr.ExportToWkt())
    ds.GetRasterBand(1).WriteArray(g.data.astype(np.float32))
    ds.GetRasterBand(1).SetNoDataValue(-9999.0)
    ds = None
    return sr.ExportToWkt()


@test
def reservoir_us_check_on_a_dem_file():
    need_osgeo()
    try:
        import scipy  # noqa: F401
    except ImportError:
        raise Skip("no scipy")
    dam = tb._wind_dam()
    tmp = tempfile.mkdtemp()
    try:
        dem = os.path.join(tmp, "dem.tif")
        wkt = _write_dem(dem, tb._wind_lidar)
        p = dict(dam_id="US-1", dem=dem, z_units="m", reservoir_bed="valley", height_ft=H / FT,
                 top_ft=TOP / FT, max_storage_acft=dam.storage_top_acft, normal_storage_acft=None,
                 nid_area_ac=dam.surface_area_top_ac)
        s = {"dam_xy": (X0, Y0), "downstream": (1.0, 0.0), "line": None}
        logs = []
        out = RU.check(p, wkt, s, os.path.join(tmp, "model"), log=logs.append)
        assert out["applied"], out.get("why")
        assert out["bed_method"] == "valley" and out["target_choice"] == "max"
        assert abs(out["after"]["volume_error_pct"]) < 2.0, out["after"]
        assert "not used by the flood model" in out["hydraulics"]
        assert os.path.isfile(os.path.join(tmp, "model", "US-1_carve_depth.tif"))
        lines = RU.banner_lines(out)
        assert "NID maximum storage" in lines[0] and "at the top of dam" in lines[0]
        assert any("| " in ln for ln in lines), lines
        # the NID area at the normal pool 3x the LiDAR water: a red flag, in the run warnings
        out = RU.check(dict(p, nid_area_ac=3.0 * dam.surface_area_top_ac), wkt, s,
                       os.path.join(tmp, "model2"), log=lambda m: None)
        assert any("CHECK:" in w and "area" in w for w in out["warnings"]), out["warnings"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


DamSafetyTests = make_case(__name__)
