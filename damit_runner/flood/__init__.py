"""DamIT Runner's flood models (numpy + GDAL): breach hydrographs, breach inflow placement, the LISFLOOD-FP /
built-in engine runs with domain growth, the ANUGA tier, and the DamIT Screener's 2D screening flood (fv_engine).
Mostly vendored from the DamSafety Runner and Screening (nickdbendickson/DWR_Plugins 591f48d); see each file.

This is the live tree for `damit_run:rundam` and Screener screening floods. The larger ported DamSafety
batch/sensitivity stack lives under `damit_runner/core/` (see docs/REFERENCE.md). Do not delete or
fold this package into `core/` without a dedicated parity migration."""
