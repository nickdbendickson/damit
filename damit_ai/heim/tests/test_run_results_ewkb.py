"""run_results 1.1.2 (audit 2026-12-19, #291): GeoPackage blobs with PostGIS EWKB type words are centred right.

gpkg_center falls back to the geometry's vertices when the blob has no envelope (how QGIS writes points, and how
other writers can write anything). _wkb_coords read a ZM EWKB geometry (flags 0xC0000000) as 3 values a vertex,
so every vertex after the first was off by 8 bytes; an M-only EWKB geometry (0x40000000) matched no type and gave
no vertex; and the SRID flag (0x20000000) was neither stripped nor its 4-byte SRID skipped. The centres feed the
features table `heim runs at` measures nearest-feature distances from. Stdlib only, no GDAL.
"""
import importlib.util
import os
import struct
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
SRC = os.path.join(TOOLS, "run_results.py")
sys.path.insert(0, HERE)
from strict import StrictCase  # noqa: E402

EWKB_Z, EWKB_M, EWKB_SRID = 0x80000000, 0x40000000, 0x20000000


def load():
    spec = importlib.util.spec_from_file_location("run_results_ewkb_test", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def gp(wkb, srs=26914):
    """A GeoPackage blob with NO envelope around a WKB body (little-endian header)."""
    return b"GP" + bytes([0, 0b00000001]) + struct.pack("<i", srs) + wkb


def linestring(verts, gtype, srid=None):
    """WKB LINESTRING of `verts` (tuples of 2, 3 or 4 values) under a given type word."""
    body = struct.pack("<BI", 1, gtype)
    if srid is not None:
        body += struct.pack("<I", srid)
    body += struct.pack("<I", len(verts)) + b"".join(struct.pack("<%dd" % len(v), *v) for v in verts)
    return body


LINE_XY = [(100.0, 200.0), (300.0, 400.0), (500.0, 600.0)]
CENTRE = (300.0, 400.0)


class Ewkb(StrictCase):
    @classmethod
    def setUpClass(cls):
        cls.RR = load()

    def test_iso_codes_still_centre(self):
        for gtype, extra in ((2, ()), (1002, (9.0,)), (2002, (7.0,)), (3002, (9.0, 7.0))):
            verts = [p + extra for p in LINE_XY]
            self.assertEqual(self.RR.gpkg_center(gp(linestring(verts, gtype))), CENTRE, hex(gtype))

    def test_ewkb_z(self):
        verts = [p + (9.0,) for p in LINE_XY]
        self.assertEqual(self.RR.gpkg_center(gp(linestring(verts, 2 | EWKB_Z))), CENTRE)

    def test_ewkb_zm_reads_four_values_a_vertex(self):
        verts = [p + (9.0, 7.0) for p in LINE_XY]
        self.assertEqual(self.RR.gpkg_center(gp(linestring(verts, 2 | EWKB_Z | EWKB_M))), CENTRE)

    def test_ewkb_m_only_is_not_empty(self):
        verts = [p + (7.0,) for p in LINE_XY]
        self.assertEqual(self.RR.gpkg_center(gp(linestring(verts, 2 | EWKB_M))), CENTRE)

    def test_ewkb_srid_word_is_skipped(self):
        self.assertEqual(self.RR.gpkg_center(gp(linestring(LINE_XY, 2 | EWKB_SRID, srid=26914))), CENTRE)
        verts = [p + (9.0, 7.0) for p in LINE_XY]
        self.assertEqual(self.RR.gpkg_center(gp(linestring(verts, 2 | EWKB_Z | EWKB_M | EWKB_SRID, srid=26914))),
                         CENTRE)

    def test_ewkb_point_and_multi(self):
        pt = struct.pack("<BI", 1, 1 | EWKB_Z | EWKB_M | EWKB_SRID) + struct.pack("<I", 26914) + \
            struct.pack("<dddd", 10.0, 20.0, 9.0, 7.0)
        self.assertEqual(self.RR.gpkg_center(gp(pt)), (10.0, 20.0))
        parts = [linestring([p + (1.0,) for p in LINE_XY[:2]], 2 | EWKB_Z),
                 linestring([p + (1.0,) for p in LINE_XY[2:]], 2 | EWKB_Z)]
        multi = struct.pack("<BI", 1, 5 | EWKB_Z | EWKB_SRID) + struct.pack("<I", 26914) + \
            struct.pack("<I", len(parts)) + b"".join(parts)
        self.assertEqual(self.RR.gpkg_center(gp(multi)), CENTRE)

    def test_wkb_coords_offset_lands_after_the_geometry(self):
        verts = [p + (9.0, 7.0) for p in LINE_XY]
        wkb = linestring(verts, 2 | EWKB_Z | EWKB_M | EWKB_SRID, srid=26914)
        pts, off = self.RR._wkb_coords(wkb, 0)
        self.assertEqual(pts, LINE_XY)
        self.assertEqual(off, len(wkb))


if __name__ == "__main__":
    unittest.main()
