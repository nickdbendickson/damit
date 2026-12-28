"""DamIT Runner 0.38.1: the pack-crossings switch can do nothing in DamIT; CULVERT_INVENTORY does the work.

DamSafety's Runner takes SARP / USGS stream crossing points from its offline pack
(core/culvert_guess.py pack_crossing_files, switch CULVERT_PACK_CROSSINGS). DamIT Runner has no lookup
of a pack's layers by name: compat.suitedata has neither active_pack nor pack_file. So
pack_crossing_files() finds no file whatever the environment names, and the switch is hidden
(tests/test_qgis_integration.py checks that half in QGIS). The points still reach a run when
CULVERT_INVENTORY names their GeoPackages: read_inventory_gpkg reads a SARP or a USGS point as a crossing
point, which tags a road-crossing guess or becomes a crossing of its own.

Pure Python (sqlite3, json, tempfile); numpy only through the crossing finder. No QGIS, no GDAL."""
import importlib
import inspect
import json
import os
import re
import shutil
import sqlite3
import tempfile
import unittest
from unittest import mock

from damit_runner.compat import suitedata as SD
from damit_runner.compat import suitegpkg as G
from damit_runner.core import culvert_guess as cg


def _pack(folder):
    """A format-2 pack folder holding the three crossing GeoPackages (empty files: only found, not read)."""
    os.makedirs(os.path.join(folder, "barriers"))
    files = {n: "barriers/{}.gpkg".format(n) for n in cg.PACK_CROSSINGS}
    for rel in files.values():
        open(os.path.join(folder, *rel.split("/")), "wb").close()
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump({"format": "nd-dam-hazard-offline-pack", "format_version": 2, "layout": "gpkg",
                   "datasets": {n: {"file": rel} for n, rel in files.items()}}, fh)
    return folder


def _points_gpkg(path, layer, fields, rows, spatial_index=False):
    w = G.GpkgWriter(path)
    lyr = w.layer(layer, "POINT", fields, G.EPSG_4326, spatial_index=spatial_index)
    for x, y, attrs in rows:
        lyr.add({"type": "Point", "coordinates": [x, y]}, attrs)
    w.close()
    return path


def _has_rtree():
    """Whether this Python's SQLite can make an R*Tree table, the spatial index of a GeoPackage."""
    con = sqlite3.connect(":memory:")
    try:
        con.execute("CREATE VIRTUAL TABLE t USING rtree(id, minx, maxx, miny, maxy)")
        return True
    except sqlite3.Error:
        return False
    finally:
        con.close()


def _index_tables(path):
    con = sqlite3.connect(path)
    try:
        return sorted(r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'rtree!_%!_geom' ESCAPE '!'"))
    finally:
        con.close()


class PackCrossings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="damit_pack_crossings_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_damit_has_no_pack_lookup(self):
        # the day DamIT gets one, the switch can work: show it again (algorithms/engine.py) and correct
        # the 0.38.1 notes
        for name in ("active_pack", "pack_file"):
            self.assertFalse(hasattr(SD, name), "compat.suitedata now has {}".format(name))

    def test_no_crossing_file_is_found_whatever_the_environment_names(self):
        pack = _pack(os.path.join(self.tmp, "pack"))
        self.assertEqual(cg.pack_crossing_files({}), [])
        for loc in (pack, os.path.join(pack, "manifest.json"), os.path.join(self.tmp, "not there"), "  "):
            self.assertEqual(cg.pack_crossing_files({"ND_DAM_HAZARD_OFFLINE_PACK": loc}), [], loc)
        with mock.patch.dict(os.environ, {"ND_DAM_HAZARD_OFFLINE_PACK": pack}):
            self.assertEqual(cg.pack_crossing_files(), [])

    def test_the_module_asked_for_the_pack_folder_has_that_function(self):
        # until 0.38.1 it was compat.suitegpkg, which has no pack_folder_of (DamSafety: damsuite.gpkgpack);
        # the AttributeError was swallowed
        # 3.191.0 moved the pack-folder lookup into _pack_roots, which pack_crossing_files calls.
        src = inspect.getsource(cg.pack_crossing_files) + inspect.getsource(cg._pack_roots)
        m = re.search(r"from \.\.compat import (\w+) as GP\b", src)
        self.assertIsNotNone(m, "pack_crossing_files no longer imports a module as GP")
        mod = importlib.import_module("damit_runner.compat." + m.group(1))
        self.assertTrue(callable(getattr(mod, "pack_folder_of", None)),
                        "compat.{} has no pack_folder_of".format(m.group(1)))

    def test_a_pack_named_by_a_file_in_it_is_looked_up_by_its_folder(self):
        # with the two helpers DamIT lacks stood in, a pack named by one of its files is its folder, as in
        # DamSafety, and the three files come back in PACK_CROSSINGS order
        pack = os.path.abspath(_pack(os.path.join(self.tmp, "pack")))
        asked = []

        def pack_file(name, folder):
            asked.append(folder)
            p = os.path.join(folder, "barriers", name + ".gpkg")
            return p if os.path.isfile(p) else ""
        with mock.patch.object(SD, "active_pack", lambda *a, **k: "", create=True), \
                mock.patch.object(SD, "pack_file", pack_file, create=True):
            got = cg.pack_crossing_files({"ND_DAM_HAZARD_OFFLINE_PACK": os.path.join(pack, "manifest.json")})
        self.assertEqual(set(asked), {pack})
        self.assertEqual([os.path.basename(p) for p in got], [n + ".gpkg" for n in cg.PACK_CROSSINGS])

    def _crossing_files(self, spatial_index=False):
        """A SARP and a USGS crossing GeoPackage with the field names of the real ones; one SARP point lies
        outside the search square."""
        folder = os.path.join(self.tmp, "indexed" if spatial_index else "plain")
        os.makedirs(folder)
        sarp = _points_gpkg(
            os.path.join(folder, "ABI_small_barriers_surveyed.gpkg"), "ABI_small_barriers_surveyed",
            [("SARPID", "text"), ("CrossingType", "text"), ("Removed", "text"), ("Road", "text"),
             ("River", "text"), ("YearSurveyed", "int")],
            [(-97.30, 46.90, {"SARPID": "sm1", "CrossingType": "Culvert", "Removed": "no", "Road": "Cass 10",
                              "River": "Maple River", "YearSurveyed": 2019}),
             (-97.31, 46.90, {"SARPID": "sm2", "CrossingType": "Bridge", "Removed": "no"}),
             (-99.00, 46.90, {"SARPID": "far", "CrossingType": "Culvert", "Removed": "no"})], spatial_index)
        usgs = _points_gpkg(
            os.path.join(folder, "USGS_stream_crossings.gpkg"), "USGS_stream_crossings",
            [("stream_crossing_id", "text"), ("crossing_type", "text"), ("tiger2020_feature_names", "text")],
            [(-97.32, 46.90, {"stream_crossing_id": "u1", "crossing_type": "tiger2020 road",
                              "tiger2020_feature_names": "County Rd 26"})], spatial_index)
        return sarp, usgs

    def _read(self, sarp, usgs):
        box = lambda srs: (-97.5, 46.8, -97.2, 47.0)                # noqa: E731 - the search square
        recs = cg.read_inventory_gpkg(sarp, None, box) + cg.read_inventory_gpkg(usgs, None, box)
        self.assertEqual(sorted((r["source"], r["id"], r["kind"], r["crossing_type"]) for r in recs),
                         [("SARP", "sm1", "crossing", "culvert"), ("SARP", "sm2", "crossing", "bridge"),
                          ("USGS", "u1", "crossing", "unknown")])
        return recs

    def test_crossing_geopackages_named_in_the_inventory_are_read_as_crossing_points(self):
        sarp, usgs = self._crossing_files()
        self.assertEqual(_index_tables(sarp) + _index_tables(usgs), [])
        recs = self._read(sarp, usgs)
        for r in recs:                                             # they place and type; never a size
            self.assertEqual((r["span_ft"], r["rise_ft"], r["barrels"], r["shape"]), (None,) * 4, r["id"])
        self.assertEqual(cg.split_crossings(recs), ([], recs))
        self.assertEqual([b["source"] for b in cg.bridge_crossings(recs)], ["SARP sm2"])

    @unittest.skipUnless(_has_rtree(), "this Python's SQLite has no R*Tree module")
    def test_crossing_geopackages_with_a_spatial_index_are_read_the_same(self):
        # the crossing GeoPackages of a DamSafety pack carry an R*Tree index, and the reader then takes the
        # points of the search square from the index instead of going through every row
        sarp, usgs = self._crossing_files(spatial_index=True)
        self.assertEqual(_index_tables(sarp), ["rtree_ABI_small_barriers_surveyed_geom"])
        self.assertEqual(_index_tables(usgs), ["rtree_USGS_stream_crossings_geom"])
        self._read(sarp, usgs)

    def test_those_points_tag_a_guess_and_add_a_crossing(self):
        # what workflow does with them: one point sits on a road-crossing guess, one where no road crosses
        path = [(-1000.0, 0.0), (1000.0, 0.0)]                      # the flow path, along x
        rows = cg.guess_crossings([[(0.0, -500.0), (0.0, 500.0)]], [path])
        self.assertEqual(len(rows), 1)
        on_guess = cg.inventory_record({"SARPID": "sm1", "CrossingType": "Culvert", "Removed": "no"}, (5.0, 5.0))
        alone = cg.inventory_record({"stream_crossing_id": "u1", "crossing_type": "culvert"}, (600.0, 10.0))
        out, notes = cg.apply_crossings(rows, [on_guess, alone], [path])
        self.assertEqual(len(out), 2)
        self.assertEqual((out[0]["crossing_source"], out[0]["crossing_type"]), ("SARP sm1", "culvert"))
        self.assertTrue(out[1].get("from_crossing"))
        self.assertEqual(out[1]["crossing_source"], "USGS u1")
        self.assertIn("1 tag a road-crossing guess", notes[0])
        self.assertIn("1 added as crossings of their own", notes[0])


if __name__ == "__main__":
    unittest.main()
