"""USGS 3DEP ImageServer download for one dam.

DamIT port of DamSafety Runner core/dem_3dep.py. DamSafety Screening's download tool remains
the full downloader there (county, state, ND LiDAR, 1 m lidar tiles). DamIT has no Screening
plugin, so this module is the download: a box around one dam point, EPSG:5070, elevations in
metres, written as one GeoTIFF. No QGIS import.
"""
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from .dem_refill import NODATA_OUT

EXPORT_URL = ("https://elevation.nationalmap.gov/arcgis/rest/services/"
              "3DEPElevation/ImageServer/exportImage")
TILE_PX = 1200
MI = 1609.344
RETRY_WAITS = (5, 15, 45)


class Cancelled(Exception):
    """The caller asked to stop between tiles."""


def point_box(lon, lat, buffer_mi, bearing_deg=None):
    """EPSG:5070 box (xmin, ymin, xmax, ymax) around a lon/lat point.

    buffer_mi is the half-width in miles. bearing_deg, compass degrees clockwise from north,
    shifts the same-size box downstream so the dam sits near the upstream edge.
    """
    from osgeo import osr
    src = osr.SpatialReference()
    dst = osr.SpatialReference()
    src.ImportFromEPSG(4326)
    dst.ImportFromEPSG(5070)
    src.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    x0, y0, _z = osr.CoordinateTransformation(src, dst).TransformPoint(float(lon), float(lat))
    b = float(buffer_mi) * MI
    if bearing_deg in (None, ""):
        return (x0 - b, y0 - b, x0 + b, y0 + b)
    br = math.radians(float(bearing_deg))
    shift = b * 0.75
    cx = x0 + math.sin(br) * shift
    cy = y0 + math.cos(br) * shift
    return (cx - b, cy - b, cx + b, cy + b)


def snap_box(box, cell):
    """`box` grown outward to whole multiples of `cell`. Every tile is then a whole number of cells
    wide, so all tiles share one grid; an edge tile with its own pixel size made the mosaic resample
    the others by up to a cell."""
    c = float(cell)
    return (math.floor(box[0] / c) * c, math.floor(box[1] / c) * c,
            math.ceil(box[2] / c) * c, math.ceil(box[3] / c) * c)


def tile_extents(xmin, ymin, xmax, ymax, cell):
    """Boxes no wider than TILE_PX cells. A 10 mi box at 10 m is about 3,200 pixels and
    the export service times out when that is one request."""
    step = TILE_PX * float(cell)
    x = xmin
    while x < xmax - 1e-6:
        y = ymin
        while y < ymax - 1e-6:
            yield (x, y, min(x + step, xmax), min(y + step, ymax))
            y += step
        x += step


def _tile_size(extent, cell):
    xmin, ymin, xmax, ymax = extent
    return max(1, int(round((xmax - xmin) / cell))), max(1, int(round((ymax - ymin) / cell)))


def _tile_ground(path, size):
    """(lowest, highest, cells without ground) of one tile; the first two are None when it holds no
    ground. IOError when GDAL cannot read it, or it is not the size asked for."""
    import numpy as np
    from ..compat import gdalsafe as GS
    try:
        ds = GS.open_raster(path)
        got = (ds.RasterXSize, ds.RasterYSize)
        band = ds.GetRasterBand(1)
        arr = band.ReadAsArray()
        nd = band.GetNoDataValue()
        ds = None
    except RuntimeError as e:
        raise IOError("the tile cannot be read ({})".format(e))
    if arr is None:
        raise IOError("the tile cannot be read")
    if got != tuple(size):
        raise IOError("the tile is {} x {} cells, not {} x {}".format(*(got + tuple(size))))
    good = np.isfinite(arr) & (arr > -1000)
    if nd is not None:
        good &= arr != nd
    if not good.any():
        return None, None, int(arr.size)
    v = arr[good]
    return float(v.min()), float(v.max()), int(arr.size - v.size)


def _fetch_tile(extent, cell, out_path, timeout=120, log=None, cancel=None):
    """Download one tile and return its _tile_ground. A tile that cannot be read is asked for again,
    like a service that did not answer."""
    xmin, ymin, xmax, ymax = extent
    w, h = _tile_size(extent, cell)
    params = {
        "f": "image", "format": "tiff", "pixelType": "F32",
        "bbox": "{},{},{},{}".format(xmin, ymin, xmax, ymax),
        "bboxSR": 5070, "imageSR": 5070,
        "size": "{},{}".format(w, h), "interpolation": "RSP_BilinearInterpolation",
        # without it, ground 3DEP does not have comes back as 0 m, and a breach model runs on a
        # 0 m pit as if it were terrain (the same as dem_refill.fetch_3dep)
        "noData": NODATA_OUT,
    }
    url = EXPORT_URL + "?" + urllib.parse.urlencode(params)
    last = None
    for attempt, wait in enumerate(RETRY_WAITS + (None,)):
        if cancel is not None and cancel():
            raise Cancelled("3DEP download cancelled")
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                body = r.read()
            if body[:4] not in (b"II*\x00", b"MM\x00*"):
                raise IOError("response is not a TIFF")
            with open(out_path, "wb") as f:
                f.write(body)
            return _tile_ground(out_path, (w, h))
        except Cancelled:
            raise
        except Exception as e:  # noqa: BLE001 - retry a busy service
            # the text only: a kept exception keeps its traceback, which holds the tile open in
            # GDAL, and Windows then refuses to delete it
            last = str(e)
            if isinstance(e, urllib.error.HTTPError):
                e.close()
            if wait is None:
                break
            if log:
                log("3DEP did not answer ({}); trying again in {} s".format(e, wait))
            time.sleep(wait)
    raise IOError("3DEP request failed: {}".format(last))


def _in_3dep_area(lon, lat):
    """True for a point where 3DEP can have ground: the US and its territories. Two swapped numbers are
    outside it, and so is a longitude that lost its minus sign, except for the islands between Atka and
    Attu, where both signs are land. False for nan."""
    if -180 <= lon <= -60:
        return -15 <= lat <= 72
    if 172 <= lon <= 180:                                            # the Aleutians past 180
        return 50 <= lat <= 54
    # Guam to Wake, without the box where Hawaii lands when it loses its minus sign
    return 140 <= lon <= 172 and 0 <= lat <= 21 and not (154 <= lon <= 161 and lat >= 18)


def download_dam(lon, lat, buffer_mi, cell_m, out_dir, stem, bearing_deg=None,
                 log=None, progress=None, cancel=None):
    """Write <out_dir>/<stem>_<cell>m_5070.tif and return its path. Elevations stay in metres; ground
    3DEP does not have is NoData. The tiles go to <out_dir>/<stem>_src and are removed at the end,
    also when the download is cancelled or fails."""
    if not _in_3dep_area(float(lon), float(lat)):
        raise ValueError("the dam point {},{} is not longitude,latitude in the area 3DEP covers. Check the "
                         "order and the minus sign (-97.39,46.98)".format(lon, lat))
    os.makedirs(out_dir, exist_ok=True)
    cell = float(cell_m)
    dest = os.path.join(out_dir, "{}_{}m_5070.tif".format(stem, int(round(cell))))
    if os.path.commonpath([os.path.abspath(out_dir), os.path.abspath(dest)]) != os.path.abspath(out_dir):
        raise ValueError("dam id is not a safe file name")
    extent = snap_box(point_box(lon, lat, buffer_mi, bearing_deg), cell)
    tiles = list(tile_extents(*extent, cell))
    cells = sum(w * h for w, h in (_tile_size(ext, cell) for ext in tiles))
    if log:
        log("3DEP: {:,} request(s), about {:.2g} GB of tiles before compression{}".format(
            len(tiles), cells * 4 / 1e9,
            ". Cancel and choose a smaller buffer or 10 m if that is too much"
            if len(tiles) > 100 else ""))
    work = os.path.join(out_dir, stem + "_src")
    os.makedirs(work, exist_ok=True)
    paths = [os.path.join(work, "{}_t{}.tif".format(stem, i)) for i in range(len(tiles))]
    vrt = os.path.join(work, stem + ".vrt")
    try:
        missing = _fetch_and_mosaic(tiles, paths, cell, cells, vrt, dest, log, progress, cancel)
    finally:
        _remove_work(work, paths + [vrt])
    side = os.path.splitext(dest)[0] + "_dem.txt"
    with open(side, "w", encoding="utf-8") as f:
        f.write("source: USGS 3DEP ImageServer\ncrs: EPSG:5070\nunits: metres\n"
                "cell_m: {:g}\n".format(cell))
        if missing:
            f.write("cells_without_ground: {} of {} (NoData)\n".format(missing, cells))
    return dest


def _remove_work(work, files):
    """Delete this download's own files, then the folder when nothing else is in it."""
    for p in files:
        try:
            os.remove(p)
        except OSError:                              # never written, or still open elsewhere
            pass
    try:
        os.rmdir(work)
    except OSError:
        pass


def _fetch_and_mosaic(tiles, paths, cell, cells, vrt, dest, log, progress, cancel):
    """Download the tiles and write `dest` from them. Returns the number of cells without ground."""
    from osgeo import gdal
    lows, highs, missing = [], [], 0
    for i, ext in enumerate(tiles):
        if progress:
            progress(i, len(tiles))
        if log:
            log("3DEP tile {} of {}".format(i + 1, len(tiles)))
        low, high, gaps = _fetch_tile(ext, cell, paths[i], log=log, cancel=cancel)
        missing += gaps
        if low is not None:
            lows.append(low)
            highs.append(high)
    if not lows:
        raise IOError("3DEP has no ground in this box. Check the dam point: longitude,latitude, with "
                      "a minus sign for a longitude west of Greenwich (-97.39,46.98)")
    if not missing and min(lows) == max(highs):
        raise IOError("3DEP returned one flat value ({:g} m) for the whole box: not ground".format(lows[0]))
    if missing and log:
        log("WARNING: {:.1%} of the box has no 3DEP ground and is NoData in the DEM".format(
            missing / float(cells)))
    vrt_ds = gdal.BuildVRT(vrt, paths, srcNodata=NODATA_OUT, VRTNodata=NODATA_OUT)
    if vrt_ds is None:
        raise IOError("could not mosaic the 3DEP tiles")
    used = {os.path.basename(p) for p in (vrt_ds.GetFileList() or [])}
    left_out = [os.path.basename(p) for p in paths if os.path.basename(p) not in used]
    vrt_ds = None
    if left_out:                                     # GDAL only prints a warning for these
        raise IOError("the 3DEP mosaic left out {} tile(s): {}".format(len(left_out),
                                                                       ", ".join(left_out[:5])))
    # a 1 m box wider than about 25 miles passes the 4 GB a classic TIFF can hold
    why = ""
    try:
        out_ds = gdal.Translate(dest, vrt, format="GTiff",
                                creationOptions=["TILED=YES", "COMPRESS=DEFLATE", "BIGTIFF=IF_SAFER"])
    except RuntimeError as e:                        # GDAL's exception mode, which QGIS switches on
        out_ds, why = None, " ({})".format(e)
    if out_ds is None or not os.path.isfile(dest):   # raised here, when the tiles are closed again
        raise IOError("could not write {}{}".format(dest, why))
    out_ds = None
    ds = gdal.Open(dest, gdal.GA_Update)
    if ds is not None:
        band = ds.GetRasterBand(1)
        band.SetUnitType("metre")
        ds.SetMetadataItem("SOURCE", "USGS 3DEP ImageServer")
        ds.FlushCache()
        ds = None
    return missing
