"""NGVD29 -> NAVD88 at a point in the lower 48 states, from NOAA's VERTCON grid shipped with DamIT.

NAVD88 = NGVD29 + shift. The grid (vertcon_conus.bin, written by scripts/make_vertcon_conus.py from PROJ-data's
us_noaa_vertcon{w,c,e}.tif; public domain, derived from NOAA / NGS work) has a node every 0.05 degrees, longitude
-125 .. -66 and latitude 24 .. 50, and the shift is read bilinearly between the four nodes around the point, as
PROJ's vgridshift does. Standard library only: the packaged desk has no pyproj, and a pyproj without the grid
file answers 0 (a "ballpark" transformation) instead of failing.

    shift_m(lon, lat)   -> metres, or None outside the grid or beside a node with no value (sea)
    shift_ft(lon, lat)  -> international feet, or None
"""
from __future__ import annotations

import array
import math
import sys
import zlib
from pathlib import Path

SOURCE = "NOAA VERTCON (PROJ-data us_noaa_vertcon w/c/e, 2018-10-05), bundled lower-48 grid"
LON0, LAT_TOP, STEP, NCOLS, NROWS, SCALE, NODATA = -125.0, 50.0, 0.05, 1181, 521, 10000, -32768
FT = 0.3048
_grid: array.array | None = None


def _file() -> Path:
    """The grid file: beside this module in the packaged app (damit_crest.spec copies it there), else DamIT Runner's
    copy in the repository or the plugins folder (damit_runner/compat/vertcon_conus.bin, the one file both read)."""
    here = Path(__file__).resolve().parent
    for p in (here / "vertcon_conus.bin", here.parents[2] / "damit_runner" / "compat" / "vertcon_conus.bin"):
        if p.is_file():
            return p
    raise OSError("vertcon_conus.bin not found")


def _load() -> array.array:
    global _grid
    if _grid is None:
        raw = zlib.decompress(_file().read_bytes())
        a = array.array("h")
        a.frombytes(raw)
        if sys.byteorder != "little":
            a.byteswap()
        if len(a) != NCOLS * NROWS:
            raise ValueError("vertcon_conus.bin is not the grid this module reads")
        _grid = a
    return _grid


def shift_m(lon: float, lat: float) -> float | None:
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


def shift_ft(lon: float, lat: float) -> float | None:
    s = shift_m(lon, lat)
    return None if s is None else s / FT
