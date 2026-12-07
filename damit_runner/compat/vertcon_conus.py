"""NGVD29 -> NAVD88 at a point in the lower 48 states, from NOAA's VERTCON grid shipped with DamIT.

NAVD88 = NGVD29 + shift. The grid (vertcon_conus.bin, written by scripts/make_vertcon_conus.py from
PROJ-data's us_noaa_vertcon{w,c,e}.tif; public domain, derived from NOAA / NGS work) has a node every
0.05 degrees, longitude -125 .. -66 and latitude 24 .. 50, and the shift is read bilinearly between
the four nodes around the point, as PROJ's vgridshift does (the two agree within 0.05 mm). Standard
library only: a QGIS without PROJ's grid file cannot make this shift, and a pyproj CRS-to-CRS
transformation without it answers 0 (a "ballpark" transformation) instead of failing.

    shift_m(lon, lat)   -> metres, or None outside the grid or beside a node with no value (sea)
    shift_ft(lon, lat)  -> international feet, or None
"""
import array
import math
import os
import sys
import zlib

SOURCE = "NOAA VERTCON (PROJ-data us_noaa_vertcon w/c/e, 2018-10-05), bundled lower-48 grid"
LON0, LAT_TOP, STEP, NCOLS, NROWS, SCALE, NODATA = -125.0, 50.0, 0.05, 1181, 521, 10000, -32768
FT = 0.3048
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vertcon_conus.bin")
_grid = None


def _load():
    global _grid
    if _grid is None:
        with open(FILE, "rb") as f:
            raw = zlib.decompress(f.read())
        a = array.array("h")
        a.frombytes(raw)
        if sys.byteorder != "little":
            a.byteswap()
        if len(a) != NCOLS * NROWS:
            raise ValueError("vertcon_conus.bin is not the grid this module reads")
        _grid = a
    return _grid


def shift_m(lon, lat):
    try:
        lon, lat = float(lon), float(lat)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lon) and math.isfinite(lat)):
        return None
    x, y = (lon - LON0) / STEP, (LAT_TOP - lat) / STEP
    if not (0.0 <= x <= NCOLS - 1 and 0.0 <= y <= NROWS - 1):
        return None
    try:
        g = _load()
    except (OSError, ValueError, zlib.error):
        return None
    i, j = min(int(x), NCOLS - 2), min(int(y), NROWS - 2)
    tx, ty = x - i, y - j
    v = (g[j * NCOLS + i], g[j * NCOLS + i + 1], g[(j + 1) * NCOLS + i], g[(j + 1) * NCOLS + i + 1])
    if NODATA in v:
        return None
    top, bot = v[0] * (1 - tx) + v[1] * tx, v[2] * (1 - tx) + v[3] * tx
    return (top * (1 - ty) + bot * ty) / SCALE


def shift_ft(lon, lat):
    s = shift_m(lon, lat)
    return None if s is None else s / FT
