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

# ---- damit_run:downloaddem against a fake 3DEP service (no network) ------------------------------

def _fake_3dep(value, breaks=(), keep=0.02):
    """urlopen for dem_3dep: `value(x, y)` gives a cell's elevation at its centre, None where 3DEP has
    no ground. The answer carries the NoData tag only when it was asked for, as the service does; the
    requests numbered in `breaks` (from 0) get a TIFF cut off at the `keep` share of its bytes."""
    import io
    import urllib.parse
    from osgeo import gdal, osr
    import numpy as np
    asked = []

    def urlopen(url, timeout=None):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
        n = len(asked)
        asked.append(q)
        w, h = (int(v) for v in q["size"].split(","))
        x0, y0, x1, y1 = (float(v) for v in q["bbox"].split(","))
        nodata = float(q["noData"]) if "noData" in q else None
        cw, ch = (x1 - x0) / w, (y1 - y0) / h
        arr = np.zeros((h, w), dtype=np.float32)
        for r in range(h):
            for c in range(w):
                v = value(x0 + (c + 0.5) * cw, y1 - (r + 0.5) * ch)
                arr[r, c] = v if v is not None else (0.0 if nodata is None else nodata)
        mem = "/vsimem/fake3dep.tif"
        ds = gdal.GetDriverByName("GTiff").Create(mem, w, h, 1, gdal.GDT_Float32)
        ds.SetGeoTransform((x0, cw, 0, y1, 0, -ch))
        srs = osr.SpatialReference()
        srs.ImportFromEPSG(5070)
        ds.SetProjection(srs.ExportToWkt())
        if nodata is not None:
            ds.GetRasterBand(1).SetNoDataValue(nodata)
        ds.GetRasterBand(1).WriteArray(arr)
        ds = None
        f = gdal.VSIFOpenL(mem, "rb")
        body = gdal.VSIFReadL(1, gdal.VSIStatL(mem).size, f)
        gdal.VSIFCloseL(f)
        gdal.Unlink(mem)
        body = bytes(body)
        return io.BytesIO(body[:max(60, int(len(body) * keep))] if n in breaks else body)

    return urlopen, asked


def _download(value, breaks=(), cell=100, buffer_mi=1.0, tile_px=20, cancel=None, keep=0.02,
              point=(-97.39, 46.98)):
    """Run dem_3dep.download_dam on the fake service. Returns what it wrote (or raised), the
    requests, the log, and the files left in the folder."""
    import shutil
    from osgeo import gdal
    out = tempfile.mkdtemp()
    log = []
    urlopen, asked = _fake_3dep(value, breaks, keep)
    old = dem_3dep.urllib.request.urlopen, dem_3dep.TILE_PX, dem_3dep.RETRY_WAITS
    dem_3dep.urllib.request.urlopen, dem_3dep.TILE_PX, dem_3dep.RETRY_WAITS = urlopen, tile_px, (0, 0)
    got = {"error": None}
    try:
        path = dem_3dep.download_dam(point[0], point[1], buffer_mi, cell, out, "dam", log=log.append,
                                     cancel=cancel(asked) if cancel else None)
        ds = gdal.Open(path)
        band = ds.GetRasterBand(1)
        got.update(name=os.path.basename(path), gt=ds.GetGeoTransform(), arr=band.ReadAsArray(),
                   nodata=band.GetNoDataValue(), unit=band.GetUnitType())
        ds = None
        with open(os.path.splitext(path)[0] + "_dem.txt", encoding="utf-8") as f:
            got["note"] = f.read()
    except (IOError, ValueError, dem_3dep.Cancelled) as e:
        got["error"] = e.with_traceback(None)
    finally:
        dem_3dep.urllib.request.urlopen, dem_3dep.TILE_PX, dem_3dep.RETRY_WAITS = old
        got.update(asked=asked, log="\n".join(log), left=sorted(os.listdir(out)))
        shutil.rmtree(out, ignore_errors=True)
    return got


def _slope(x, y):
    """A plane, about 2,000 m at the test point: 0.1 m a cell."""
    return 2000.0 + (x + 100e3) * 1e-3 - (y - 2.66e6) * 1e-3


@test
def download_mosaics_the_tiles_on_one_grid():
    need_osgeo()
    import numpy as np
    r = _download(_slope)
    assert r["error"] is None, r["error"]
    assert len(r["asked"]) == 4, len(r["asked"])                 # 33 or 34 cells each way, 20 a tile
    assert r["unit"] == "metre" and r["nodata"] == -9999.0
    gt, (h, w) = r["gt"], r["arr"].shape
    assert gt[1] == 100.0 and gt[5] == -100.0 and gt[0] % 100 == 0 and gt[3] % 100 == 0, gt
    # every cell is the service's own value at that cell: no tile was resampled onto another's grid
    x = gt[0] + (np.arange(w) + 0.5) * 100.0
    y = gt[3] - (np.arange(h) + 0.5) * 100.0
    want = _slope(x[None, :], y[:, None])
    assert np.abs(r["arr"] - want).max() < 0.01, np.abs(r["arr"] - want).max()
    assert r["left"] == ["dam_100m_5070.tif", "dam_100m_5070_dem.txt"], r["left"]
    assert "4 request(s)" in r["log"], r["log"]
    assert "cells_without_ground" not in r["note"]


@test
def ground_3dep_does_not_have_is_nodata_not_zero():
    need_osgeo()
    box = dem_3dep.snap_box(dem_3dep.point_box(-97.39, 46.98, 1.0), 100)
    west = box[0] + 500.0                                        # the first 5 columns have no ground
    r = _download(lambda x, y: None if x < west else _slope(x, y))
    assert r["error"] is None, r["error"]
    assert (r["arr"][:, :5] == -9999).all() and (r["arr"][:, 5:] > 1000).all()
    gaps = 5 * r["arr"].shape[0]
    assert "cells_without_ground: {} of {}".format(gaps, r["arr"].size) in r["note"], r["note"]
    assert "no 3DEP ground" in r["log"], r["log"]


@test
def a_box_with_no_ground_or_one_flat_value_is_an_error():
    need_osgeo()
    r = _download(lambda x, y: None)
    assert isinstance(r["error"], IOError) and "minus sign" in str(r["error"]), r["error"]
    assert r["left"] == [], r["left"]
    r = _download(lambda x, y: 0.0)
    assert isinstance(r["error"], IOError) and "flat" in str(r["error"]), r["error"]
    assert r["left"] == [], r["left"]


@test
def a_tile_gdal_cannot_read_is_asked_for_again_then_stops_the_download():
    need_osgeo()
    r = _download(_slope, breaks=(1,))
    assert r["error"] is None and len(r["asked"]) == 5, (r["error"], len(r["asked"]))
    assert (r["arr"] > 1000).all()
    r = _download(_slope, breaks=(1, 2, 3))
    assert isinstance(r["error"], IOError) and len(r["asked"]) == 4, (r["error"], len(r["asked"]))
    assert r["left"] == [], r["left"]


@test
def a_cancelled_download_leaves_nothing_behind():
    need_osgeo()
    r = _download(_slope, cancel=lambda asked: lambda: len(asked) >= 2)
    assert isinstance(r["error"], dem_3dep.Cancelled) and len(r["asked"]) == 2, r["error"]
    assert r["left"] == [], r["left"]


def _both_gdal_modes(check):
    """Run `check` with GDAL's Python exceptions off and on (QGIS's Processing plugin switches them on)."""
    from osgeo import gdal
    was = gdal.GetUseExceptions()
    try:
        for on in (False, True):
            (gdal.UseExceptions if on else gdal.DontUseExceptions)()
            check(on)
    finally:
        (gdal.UseExceptions if was else gdal.DontUseExceptions)()


@test
def no_tile_stays_open_when_gdal_raises():
    """A tile cut in its pixels opens and then fails to read, so GDAL's exception held it open and
    Windows kept the file. (Linux deletes an open file: there this passes either way.)"""
    need_osgeo()

    def check(on):
        r = _download(_slope, breaks=(1,), keep=0.6)
        assert r["error"] is None and len(r["asked"]) == 5, (on, r["error"], len(r["asked"]))
        assert r["left"] == ["dam_100m_5070.tif", "dam_100m_5070_dem.txt"], (on, r["left"])
        r = _download(_slope, breaks=(1, 2, 3), keep=0.6)
        assert isinstance(r["error"], IOError) and r["left"] == [], (on, r["error"], r["left"])
        r = _download(_slope, breaks=(1,), keep=0.6, cancel=lambda asked: lambda: len(asked) >= 2)
        assert isinstance(r["error"], dem_3dep.Cancelled) and r["left"] == [], (on, r["left"])

        # the mosaic cannot be written: a tile is cut after it was checked
        real = dem_3dep._tile_ground

        def cut_later(path, size):
            got = real(path, size)
            if path.endswith("_t3.tif"):
                with open(path, "r+b") as f:
                    f.truncate(int(os.path.getsize(path) * 0.6))
            return got

        dem_3dep._tile_ground = cut_later
        try:
            r = _download(_slope)
        finally:
            dem_3dep._tile_ground = real
        assert isinstance(r["error"], IOError) and "could not write" in str(r["error"]), (on, r["error"])
        assert not [f for f in r["left"] if "_src" in f], (on, r["left"])

    _both_gdal_modes(check)


@test
def a_swapped_dam_point_is_named_before_any_request():
    need_osgeo()

    def check(on):
        for point in ((46.98, -97.39), (37.5, -78.5), (97.39, 46.98), (float("nan"), 46.98),
                      (149.9, 61.2), (157.8, 21.35), (155.1, 19.7), (170.7, -14.3)):   # Alaska, Hawaii, Samoa
            r = _download(_slope, point=point)
            assert isinstance(r["error"], ValueError) and "longitude,latitude" in str(r["error"]), r["error"]
            assert not r["asked"] and r["left"] == [], (on, r["asked"], r["left"])

    _both_gdal_modes(check)
    from damit_runner.core.dem_3dep import _in_3dep_area
    for name, lon, lat in (("ND", -97.39, 46.98), ("Maine", -67.0, 44.9), ("Key West", -81.8, 24.5),
                           ("Utqiagvik", -156.8, 71.3), ("Adak", -176.6, 51.9), ("Shemya", 174.1, 52.7),
                           ("Attu", 173.2, 52.9), ("Kauai", -159.5, 22.1), ("Hilo", -155.1, 19.7),
                           ("Guam", 144.8, 13.4), ("Pagan", 145.8, 18.1), ("Wake", 166.6, 19.3),
                           ("Pago Pago", -170.7, -14.3), ("St Croix", -64.7, 17.7)):
        assert _in_3dep_area(lon, lat), name


@test
def the_model_page_asks_about_the_engine_that_was_chosen():
    def page(lisflood, boann, **answers):
        a = wl.default_answers()
        a.update(answers)
        e, w = wl.validate_page("model", a, models={"lisflood": lisflood, "boann": boann})
        return "\n".join(e), "\n".join(w)

    # LISFLOOD-FP (the default) without its program: the built-in engine runs, Boann or not
    for boann in (True, False):
        e, w = page(False, boann)
        assert "engine" not in e.lower() and "built-in engine" in w, (e, w)
    # Recommended (auto) takes either one, and stops only when there is neither
    for have in ((True, False), (False, True), (True, True)):
        e, w = page(*have, engine=wl.ENGINE_AUTO)
        assert "LISFLOOD" not in e + w and "Boann" not in e + w, (have, e, w)
    e, w = page(False, False, engine=wl.ENGINE_AUTO)
    assert "No engine can run" in e, (e, w)
    # a Boann engine or the Final run: a missing LISFLOOD-FP is no concern of theirs
    for chosen in ({"engine": 1}, {"final_run": True}):
        e, w = page(False, True, **chosen)
        assert "LISFLOOD" not in e + w, (e, w)
        e, w = page(True, False, **chosen)
        assert ("Turn the Final run off" if "final_run" in chosen else "Choose LISFLOOD-FP") in e, (e, w)
    # so the Final run must not send LISFLOOD-FP, DamIT's default, along with its preset
    a = wl.default_answers()
    a["final_run"] = True
    p = wl.build_rundam_params(a)
    assert p["FINAL_RUN"] is True and p["FLOOD_ENGINE"] == wl.ENGINE_FV1, p


@test
def the_mesh_row_keeps_the_cvt_failure_when_gmsh_took_over():
    from damit_runner.core import hecras_model as hm
    info = {"cells": 1200, "cell": 50.0, "mesh_seeds": {"asked": "gmsh", "used": "gmsh",
            "gmsh_version": "4.13", "cvt_failed": True, "cvt_why": "SeedError: no room"}}
    row = hm.computation_points_row(info, "ft")
    assert "from gmsh 4.13" in row and "CVT asked for, failed: SeedError: no room" in row, row
    info["mesh_seeds"].pop("cvt_failed")
    assert "CVT" not in hm.computation_points_row(info, "ft")


DamSafetyTests = make_case(__name__)
