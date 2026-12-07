"""The bare '3dep' file-name cue is not a trusted metre assumption.

Mirrors damit_runner/flood/rasters.py (abdb4b3): a USGS source tag or USGS_* names still
mean metres, but '3dep' in the name alone is a weak cue, and it is refused when the
horizontal CRS is projected in feet. A reprojected tile keeps the word in its name;
reading those elevations as metres inflates ground ~3.28x and a water-surface-minus-ground
receptor scores dry. The cue tests need no GDAL; the file tests are skipped without it.
Module-level test functions, as run_tests.py collects (it does not run TestCase classes).
The module needs numpy (rasters imports it), so the numpy-free engine job skips it; the
QGIS job, which asserts numpy and GDAL import, runs all of it.
"""
import os
import tempfile
import unittest
import warnings

from _helpers import ROOT  # noqa: F401  (puts damit_hazard on the path)

try:
    from damit_hazard.sampling import rasters as S
except ImportError as e:                    # fast CI job: no numpy
    raise unittest.SkipTest("numpy not available: {}".format(e))

try:
    from osgeo import gdal, osr
except Exception:  # the cue logic is tested either way; file round-trips need GDAL
    gdal = osr = None


def _blank(path, wkt, source=None):
    ds = gdal.GetDriverByName("GTiff").Create(path, 2, 2, 1, gdal.GDT_Float32)
    ds.SetGeoTransform((500000.0, 10.0, 0.0, 5200000.0, 0.0, -10.0))
    ds.SetProjection(wkt)
    if source:
        ds.SetMetadataItem("SOURCE", source)
    ds.GetRasterBand(1).Fill(1600.0)
    ds = None
    return path


def _epsg_wkt(code):
    s = osr.SpatialReference()
    s.ImportFromEPSG(code)
    return s.ExportToWkt()


US_FT_WKT = (
    'PROJCS["test_usft",GEOGCS["GCS",DATUM["D",SPHEROID["S",6378137,298.257223563]],'
    'PRIMEM["Greenwich",0],UNIT["Degree",0.0174532925199433]],'
    'PROJECTION["Transverse_Mercator"],PARAMETER["latitude_of_origin",0],'
    'PARAMETER["central_meridian",0],PARAMETER["scale_factor",0.9996],'
    'PARAMETER["false_easting",0],PARAMETER["false_northing",0],'
    'UNIT["US survey foot",0.3048006096012192]]')


def _need_gdal():
    if gdal is None:
        raise unittest.SkipTest("GDAL not installed")


def _close(a, b):
    return round(a - b, 7) == 0


# The decision, given an info dict. No GDAL: this is what scoring calls.

def test_source_tag_is_metres():
    how = S._3dep_metres_reason({
        "z_unit": "", "z_vert": "", "z_source": "USGS 3DEP ImageServer",
        "path": "terrain.tif",
    })
    assert "USGS 3DEP" in how, how
    assert "WEAK" not in how, how


def test_usgs_star_names_are_metres():
    how = S._3dep_metres_reason({
        "path": "/tmp/x.vrt",
        "files": ["/tmp/USGS_13_n46w098.tif"],
    })
    assert "USGS_*" in how, how
    assert "WEAK" not in how, how


def test_name_only_is_weak_and_warns():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        how = S._3dep_metres_reason({"z_unit": "", "path": "clip_3dep_10m.tif"})
    assert "WEAK" in how, how
    assert any("3DEP" in str(w.message) for w in caught)


def test_name_only_on_a_feet_crs_is_refused():
    assert S._3dep_metres_reason(
        {"path": "clip_3dep_10m.tif", "xy_projected_nonmetre": True}) is None


def test_name_only_without_the_feet_flag_is_not_refused():
    how = S._3dep_metres_reason({"path": "clip_3dep_10m.tif"})
    assert "WEAK" in how, how


def test_no_cue_is_none():
    assert S._3dep_metres_reason({"path": "terrain_10m.tif", "files": []}) is None


# The same decisions read off a real GeoTIFF, including the feet-CRS flag (GDAL).

def test_file_on_a_metre_crs_with_only_the_name_is_weak_metres():
    _need_gdal()
    d = tempfile.mkdtemp(prefix="hz_3dep_")
    path = _blank(os.path.join(d, "clip_3dep_10m.tif"), _epsg_wkt(32614))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        sc, how = S.resolve_terrain_scale_to_ft(path)
    assert _close(sc, S.FT_PER_M), sc
    assert "WEAK" in how, how
    assert any("3DEP" in str(w.message) for w in caught)


def test_file_reprojected_to_feet_is_not_read_as_metres():
    _need_gdal()
    d = tempfile.mkdtemp(prefix="hz_3dep_ft_")
    path = _blank(os.path.join(d, "clip_3dep_10m.tif"), US_FT_WKT)
    sc, why = S.resolve_terrain_scale_to_ft(path)
    assert sc is None, sc
    assert "projected in feet" in why, why


def test_source_tag_on_a_feet_crs_is_still_metres():
    # The trusted provenance tag is not the weak name cue, so a feet horizontal CRS
    # does not strip it. An explicit unit still wins (next test).
    _need_gdal()
    d = tempfile.mkdtemp(prefix="hz_3dep_src_")
    path = _blank(os.path.join(d, "clip_3dep_10m.tif"), US_FT_WKT,
                  source="USGS 3DEP ImageServer")
    sc, how = S.resolve_terrain_scale_to_ft(path)
    assert _close(sc, S.FT_PER_M), sc
    assert "USGS 3DEP source" in how, how
    assert "WEAK" not in how, how


def test_explicit_feet_wins_over_the_name():
    _need_gdal()
    d = tempfile.mkdtemp(prefix="hz_3dep_chosen_")
    path = _blank(os.path.join(d, "clip_3dep_10m.tif"), _epsg_wkt(32614))
    sc, how = S.resolve_terrain_scale_to_ft(path, z_units="ft")
    assert sc == 1.0, sc
    assert "chosen" in how, how


def test_unitless_without_a_cue_is_unknown():
    _need_gdal()
    d = tempfile.mkdtemp(prefix="hz_nounit_")
    path = _blank(os.path.join(d, "terrain_10m.tif"), _epsg_wkt(32614))
    sc, why = S.resolve_terrain_scale_to_ft(path)
    assert sc is None, sc
    assert "no elevation unit" in why, why


def test_info_flags_a_projected_feet_crs():
    _need_gdal()
    d = tempfile.mkdtemp(prefix="hz_flag_")
    path = _blank(os.path.join(d, "clip_3dep_10m.tif"), US_FT_WKT)
    info = S._raster_z_info(path)
    assert info.get("xy_projected_nonmetre")
    metric = _blank(os.path.join(d, "utm.tif"), _epsg_wkt(32614))
    assert not S._raster_z_info(metric).get("xy_projected_nonmetre")
