"""Write damit_runner/compat/vertcon_conus.bin: NOAA's VERTCON NGVD29 -> NAVD88 grid for the
lower 48 states (damit_runner/compat/vertcon_conus.py reads it; no pyproj). DamIT Crest's desktop
server reads the same file. Same bytes as damit-desk's app/desktop/damit_desktop/vertcon_conus.bin.

Sources (public domain, "Derived from work by NOAA"; PROJ-data, VERTCON 2.x converted from NGS's
vertcon{w,c,e}.gtx of 2018-10-05; NGVD29 height EPSG:7968 -> NAVD88 height EPSG:5703, metres,
0.05 deg nodes, AREA_OR_POINT=Point, lat 24 .. 50):
    us_noaa_vertconw.tif  lon -125 .. -102  sha256 c9f314340de964cbe21f499b20615475ef3f73a2a02bab3a3f80a6d21af55522
    us_noaa_vertconc.tif  lon -107 ..  -84  sha256 2e56823c84d9e191e3c5157da37e31ce6489e9e750f162524173ba3a940916c9
    us_noaa_vertcone.tif  lon  -89 ..  -66  sha256 867f1a943bce71a8c8ed5b43cce0c3590d49f94c1054793497e083cc53f3d3b0
from https://cdn.proj.org/ (or github.com/OSGeo/PROJ-data, us_noaa/).

    python3 scripts/make_vertcon_conus.py FOLDER_WITH_THE_THREE_TIFS        (needs GDAL and numpy)

One grid, lon -125 .. -66 (1181 nodes), lat 50 .. 24 (521 nodes, row 0 = north). Where two source
grids overlap the west one is kept, then the central (the order PROJ reads them in; the overlaps agree
to the stored precision or the script stops). Stored as zlib of little-endian int16 in tenths of a
millimetre (round-off <= 0.05 mm); -32768 = no value (the east grid's sea nodes)."""
import hashlib
import os
import sys
import zlib

SHA = {"w": "c9f314340de964cbe21f499b20615475ef3f73a2a02bab3a3f80a6d21af55522",
       "c": "2e56823c84d9e191e3c5157da37e31ce6489e9e750f162524173ba3a940916c9",
       "e": "867f1a943bce71a8c8ed5b43cce0c3590d49f94c1054793497e083cc53f3d3b0"}
LON0, LAT_TOP, STEP, NCOLS, NROWS, SCALE, NODATA = -125.0, 50.0, 0.05, 1181, 521, 10000, -32768
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "damit_runner", "compat", "vertcon_conus.bin")


def main(argv):
    import numpy as np
    from osgeo import gdal
    gdal.UseExceptions()
    folder = argv[1]
    out = np.full((NROWS, NCOLS), NODATA, np.int32)
    for key in "ecw":                                   # written last wins: west over central over east
        path = os.path.join(folder, "us_noaa_vertcon{}.tif".format(key))
        with open(path, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != SHA[key]:
                raise SystemExit("{} is not the file this script was written for (sha256)".format(path))
        ds = gdal.Open(path)
        gt = ds.GetGeoTransform()
        if abs(gt[1] - STEP) > 1e-9 or abs(gt[5] + STEP) > 1e-9 or ds.RasterYSize != NROWS \
                or abs(gt[3] - STEP / 2 - LAT_TOP) > 1e-6:
            raise SystemExit("{}: not the 0.05 degree, lat 24 .. 50 grid".format(path))
        col0 = int(round((gt[0] + STEP / 2 - LON0) / STEP))
        a = ds.ReadAsArray().astype(np.float64)
        nd = ds.GetRasterBand(1).GetNoDataValue()
        bad = ~np.isfinite(a) | (a == nd if nd is not None else False) | (np.abs(a) > 3.0)
        q = np.where(bad, NODATA, np.round(np.where(bad, 0.0, a) * SCALE)).astype(np.int32)
        part = out[:, col0:col0 + ds.RasterXSize]
        both = (part != NODATA) & (q != NODATA)
        if both.any() and int(np.abs(part[both] - q[both]).max()) > 1:
            raise SystemExit("{} disagrees with its neighbour grid where they overlap".format(path))
        part[q != NODATA] = q[q != NODATA]
    data = zlib.compress(out.astype("<i2").tobytes(), 9)
    with open(OUT, "wb") as f:
        f.write(data)
    print("{}: {} bytes, sha256 {}, {} nodes with a value".format(
        OUT, len(data), hashlib.sha256(data).hexdigest(), int((out != NODATA).sum())))


if __name__ == "__main__":
    main(sys.argv)
