"""3.173.0: the first-dam wizard does not run a cell finer than the DEM unless asked,
and can read a crest off a DEM. No QGIS window."""
import os
import tempfile

from damit_runner.tests._dwr_registry import make_case, need_osgeo, test
from damit_runner import wizard_logic as wl
from damit_runner.core import dem_3dep


@test
def finer_cell_needs_a_confirmation():
    assert wl.cell_finer_than_dem(10, 4)
    assert not wl.cell_finer_than_dem(10, 10)
    assert not wl.cell_finer_than_dem(10, 30)
    a = wl.default_answers()
    a["dem_cell_m"] = 10
    a["cell_m"] = 4
    a["fine_cell_ok"] = False
    errors, _w = wl.validate_page("model", a, models={"lisflood": False, "boann": True})
    assert any("finer" in e.lower() or "Tick" in e for e in errors), errors
    a["fine_cell_ok"] = True
    errors, _w = wl.validate_page("model", a, models={"lisflood": False, "boann": True})
    assert not any("Tick" in e for e in errors), errors


@test
def crest_from_a_metre_dem_is_feet():
    need_osgeo()
    from osgeo import gdal, osr
    import numpy as np
    fd, path = tempfile.mkstemp(suffix=".tif")
    os.close(fd)
    try:
        drv = gdal.GetDriverByName("GTiff")
        ds = drv.Create(path, 5, 5, 1, gdal.GDT_Float32)
        srs = osr.SpatialReference()
        srs.ImportFromEPSG(5070)
        ds.SetProjection(srs.ExportToWkt())
        # 10 m cells around a known 5070 point. Fill with 300 m, one 320 m peak.
        ds.SetGeoTransform((500000, 10, 0, 5300000, 0, -10))
        arr = np.full((5, 5), 300.0, dtype=np.float32)
        arr[2, 2] = 320.0
        ds.GetRasterBand(1).WriteArray(arr)
        ds.GetRasterBand(1).SetUnitType("metre")
        ds.FlushCache()
        ds = None
        # centre of the raster
        x, y = 500000 + 25, 5300000 - 25
        feet = wl.crest_ft_from_dem(path, x, y, "EPSG:5070", radius_m=30)
        assert feet is not None and abs(feet - 320.0 / 0.3048) < 1.0, feet
        as_feet = wl.crest_ft_from_dem(path, x, y, "EPSG:5070", radius_m=30, z_units="feet")
        assert as_feet is not None and abs(as_feet - 320.0) < 1.0, as_feet
        assert "/" not in wl.dem_stem("a/../b") and wl.dem_stem("a/../b") == "a_b"
    finally:
        os.remove(path)


@test
def crest_from_a_feet_dem_reads_a_metre_radius():
    """On a State Plane foot DEM the 30 m radius is 30 m of ground, not 30 map units."""
    need_osgeo()
    from osgeo import gdal, osr
    import numpy as np
    fd, path = tempfile.mkstemp(suffix=".tif")
    os.close(fd)
    try:
        drv = gdal.GetDriverByName("GTiff")
        ds = drv.Create(path, 11, 11, 1, gdal.GDT_Float32)
        srs = osr.SpatialReference()
        srs.ImportFromEPSG(2246)                                 # State Plane, feet
        assert abs(srs.GetLinearUnits() - 0.3048) < 0.001, srs.GetLinearUnits()
        ds.SetProjection(srs.ExportToWkt())
        # 32.8084 ft (10 m) cells. Flat 1000 ft, a 1020 ft peak 2 cells (20 m) east of the
        # point and a 1200 ft one 3 cells each way (42 m) off, outside the radius.
        cell = 32.8084
        ds.SetGeoTransform((1500000.0, cell, 0, 200000.0, 0, -cell))
        arr = np.full((11, 11), 1000.0, dtype=np.float32)
        arr[5, 7] = 1020.0
        arr[8, 8] = 1200.0
        ds.GetRasterBand(1).WriteArray(arr)
        ds.GetRasterBand(1).SetUnitType("foot")
        ds.FlushCache()
        ds = None
        # centre of cell (5, 5)
        x, y = 1500000.0 + 5.5 * cell, 200000.0 - 5.5 * cell
        feet = wl.crest_ft_from_dem(path, x, y, "EPSG:2246", radius_m=30)
        # A radius taken as raw map units read a 3x3 window masked to a 30 ft circle, so the
        # peak 20 m away was invisible and the flat came back. 1200 ft would mean the radius
        # was widened rather than converted.
        assert feet is not None and abs(feet - 1020.0) < 1.0, feet
    finally:
        os.remove(path)


@test
def crest_from_a_geographic_dem_stays_within_the_radius():
    """A 1/3 arc-second DEM: degrees become metres, so the crest is not the whole raster's
    highest cell."""
    need_osgeo()
    from osgeo import gdal, osr
    import numpy as np
    fd, path = tempfile.mkstemp(suffix=".tif")
    os.close(fd)
    try:
        drv = gdal.GetDriverByName("GTiff")
        ds = drv.Create(path, 41, 41, 1, gdal.GDT_Float32)
        srs = osr.SpatialReference()
        srs.ImportFromEPSG(4269)
        ds.SetProjection(srs.ExportToWkt())
        # 1/3 arc-second cells, about 7 m east-west at this latitude and 10 m north-south.
        # Flat 500 m, a 520 m peak 2 cells (14 m) east of the point, 700 m 5 cells (35 m) east
        # of it - inside the window the converted radius reads, outside the 30 m circle, so it
        # is the mask that has to reject it - and 900 m in the far corner, about 250 m away.
        cell = 9.2593e-5
        ds.SetGeoTransform((-97.4, cell, 0, 47.0, 0, -cell))
        arr = np.full((41, 41), 500.0, dtype=np.float32)
        arr[20, 22] = 520.0
        arr[20, 25] = 700.0
        arr[40, 40] = 900.0
        ds.GetRasterBand(1).WriteArray(arr)
        ds.GetRasterBand(1).SetUnitType("metre")
        ds.FlushCache()
        ds = None
        # centre of cell (20, 20)
        x, y = -97.4 + 20.5 * cell, 47.0 - 20.5 * cell
        feet = wl.crest_ft_from_dem(path, x, y, "EPSG:4269", radius_m=30)
        # A radius taken as degrees read the whole raster and every degree-space distance fell
        # inside it, so the 900 m corner came back as the crest. A window converted without the
        # mask reads the 700 m cell 35 m away and returns that instead.
        assert feet is not None and abs(feet - 520.0 / 0.3048) < 1.0, feet
    finally:
        os.remove(path)


@test
def dem_box_is_centred_without_a_bearing():
    need_osgeo()
    box = dem_3dep.point_box(-97.39, 46.98, 1.0)
    assert box[2] > box[0] and box[3] > box[1]
    width = box[2] - box[0]
    assert abs(width - 2 * dem_3dep.MI) < 50, width
    tiles = list(dem_3dep.tile_extents(*box, 10))
    assert tiles

@test
def download_names_match_the_point_stem():
    """damit_run:downloaddem names the file from the dam id, else dam_<lon>_<lat>, else dam.
    The expression is the one in algorithms/dem.py, so dropping a wizard_logic import fails here."""
    import ast
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "algorithms", "dem.py")
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), path)
    expr, imported = None, {}
    for cls in ast.walk(tree):
        if not (isinstance(cls, ast.ClassDef) and cls.name == "DownloadDemAlgorithm"):
            continue
        for fn in cls.body:
            if not (isinstance(fn, ast.FunctionDef) and fn.name == "processAlgorithm"):
                continue
            for node in ast.walk(fn):
                if isinstance(node, ast.Assign) and any(
                        isinstance(t, ast.Name) and t.id == "dam_id" for t in node.targets):
                    expr = node.value
                if isinstance(node, ast.ImportFrom) and (node.module or "") == "wizard_logic":
                    for alias in node.names:
                        imported[alias.asname or alias.name] = getattr(wl, alias.name)
    assert expr is not None and imported

    def stem(dam_id, point_text):
        params = {"DAM_ID": dam_id, "DAM_POINT": point_text}
        alg = type("Alg", (), {"parameterAsString": lambda self, p, name, c: params.get(name, "")})()
        return eval(compile(ast.Expression(expr), path, "eval"), imported,
                    {"self": alg, "parameters": params, "context": None,
                     "raw": (point_text or "").strip()})

    assert stem("ND00123", "-100.5,46.8") == "ND00123"
    assert stem("ND 00123", "-100.5,46.8") == "ND_00123"
    assert stem("", "-100.5, 46.8") == "dam_-100.5_46.8"
    assert stem("", "") == "dam"
    assert wl.point_dem_stem((-100.5, 46.8)) == stem("", "-100.5,46.8")


@test
def download_point_is_longitude_latitude():
    """wizard_logic._lonlat: degrees pass through; a projected point goes through QGIS."""
    import sys
    import types
    assert wl._lonlat(None) is None and wl._lonlat(()) is None
    assert wl._lonlat((-100.5, 46.8)) == (-100.5, 46.8)
    assert wl._lonlat((-100.5, 46.8, "")) == (-100.5, 46.8)
    assert wl._lonlat((-100.5, 46.8, "EPSG:4326")) == (-100.5, 46.8)
    assert wl._lonlat((-100.5, 46.8, "ogc:crs84")) == (-100.5, 46.8)
    core = types.ModuleType("qgis.core")
    calls = []

    class Crs(object):
        KEYS = {"EPSG:4326": "wgs", "CRS:84": "wgs", "EPSG:26914": "utm14"}

        def __init__(self, authid):
            self.key = Crs.KEYS.get(str(authid).upper(), "")

        def isValid(self):
            return bool(self.key)

        def __eq__(self, other):
            return self.key == other.key

    class Pt(object):
        def __init__(self, x, y):
            self.xy = (x, y)

        def x(self):
            return self.xy[0]

        def y(self):
            return self.xy[1]

    class Tr(object):
        def __init__(self, src, dst, project):
            calls.append((src.key, dst.key, project))

        def transform(self, pt):
            return Pt(-100.5, 46.8)

    core.QgsCoordinateReferenceSystem = Crs
    core.QgsCoordinateTransform = Tr
    core.QgsPointXY = Pt
    core.QgsProject = type("QgsProject", (), {"instance": staticmethod(lambda: "project")})
    old = sys.modules.get("qgis.core")
    sys.modules["qgis.core"] = core
    try:
        assert wl._lonlat((350000.0, 5230000.0, "EPSG:26914")) == (-100.5, 46.8)
        assert calls == [("utm14", "wgs", "project")]
        assert wl._lonlat((-100.5, 46.8, "CRS:84")) == (-100.5, 46.8)
        assert wl._lonlat((-100.5, 46.8, "EPSG:99999")) == (-100.5, 46.8)
        assert wl._lonlat((350000.0, 5230000.0, "EPSG:99999")) is None
    finally:
        if old is None:
            sys.modules.pop("qgis.core", None)
        else:
            sys.modules["qgis.core"] = old


@test
def review_names_the_same_engine_the_run_uses():
    """A setup with no engine choice is LISFLOOD-FP in both the parameters and the review."""
    a = wl.default_answers()
    assert wl.build_rundam_params(a)["FLOOD_ENGINE"] == 0
    assert a["cell_m"] == 10.0
    assert wl.build_rundam_params(a)["CELL"] == 10.0
    text = wl.engine_text(a)
    assert text.startswith("LISFLOOD-FP"), text
    assert "LISFLOOD-FP" in wl.review_text(a)
    _e, w = wl.validate_page("model", a, models={"lisflood": False, "boann": True})
    joined = "\n".join(w)
    assert "built-in engine" in joined, joined
    assert "uses Boann" not in joined


@test
def download_cell_uses_res_and_falls_back_to_cell():
    assert wl.download_cell_m(0, 1) == 10.0
    assert wl.download_cell_m(1, 10) == 1.0
    assert wl.download_cell_m(None, 1) == 1.0
    assert wl.download_cell_m("", 5) == 5.0
    assert wl.download_cell_m(None, None) == 10.0
    assert wl.download_cell_m(None, 0.1) == 10.0


DamSafetyTests = make_case(__name__)
