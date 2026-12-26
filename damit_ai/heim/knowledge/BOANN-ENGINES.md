# Boann: the suite's own flood engines (DamSafety Runner)

As of DamSafety Runner 3.48.0 (2026-11-22). Boann lives in DWR_Plugins
`DamSafety_Runner/core/metalflood/`; a byte-identical copy of the shared files is in
`DamSafety_Screening/core/metalflood/` (Screening's tests check it). DamIT's Runner carries
the same Boann (`damit_runner/boann/`): `damit_run:batch`, `:sensitivity`, `:cascade` and `:estimate` offer every
engine below except the retired `gpu-sgc`; `damit_run:rundam` and the DamIT Screener run ACC only. **Boann is not LISFLOOD-FP**: reports, the run manifest and
the classification record name the engine. Confirm a final hazard classification with LISFLOOD-FP.

Names: **BoannHydro** = the flood solvers below; **BoannGrid** = the terrain conditioner (channel and
ditch burns, culvert carve, levee raise, freeze mask that protects dam crests).

## The engines and how to choose one

Chosen with the Runner's "Flood engine" field, or the engine word wherever a LISFLOOD-FP executable
is asked for (also CLI `model.lisflood_exe`). `core/lisflood.resolve_exe` is the one map from word
to engine; a test checks every word.

| Word | Scheme | Use it for | Notes |
|---|---|---|---|
| `gpu` | ACC: LISFLOOD-FP 8.3's local-inertial scheme on the GPU | Same answer as LISFLOOD-FP ACC, much faster on a Mac | Matches LF 8.3 on the same deck (DWR-2801 30 m: CSI 1.000, depth MAE 0.001 ft) |
| `gpu-fv` (`shock`) | FV1: first-order HLLC finite volume, full shallow-water equations | Steep dam-break fronts, hydraulic jumps | CFL capped at 0.45 |
| `gpu-fv2` | FV2: MUSCL reconstruction + SSP-RK2 | Sharper fronts than FV1 | CFL capped at 0.45 |
| `gpu-dg2` | DG2: second-order RK discontinuous Galerkin (slope-decoupled, as LF 8.0) | Highest order | CFL capped at 1/3. Slope limiter ON by default (float32 round-off at a standing lake otherwise grows until the step collapses); `.par` keyword `nolimitslopes` turns it off, for dynamic flows only |
| `gpu-sgc` | ACC with LISFLOOD-FP-style sub-grid channels (SGC) | Rivers narrower than a cell | Lake Delhi 2010: mean +1.20 ft at 8 USGS marks, about LF 8.3 SGC (+1.07) and half the ACC bias (+2.06) |
| `gpu-subfv` | Sub-grid FV (Devi & Kuiry 2024): HLLC on a coarse grid of dx·r, each cell keeping its r×r LiDAR sub-cells as stage tables | Big domains at LiDAR detail: r² cheaper, outputs downscaled to the native grid | Runner only (not Screening). `.par` keyword `subgrid <r>`, run-tool `SUBGRID_R` 1-8, blank = 4 |

### Sub-grid FV (`gpu-subfv`) and its r setting

The engine word for Boann's sub-grid finite-volume solver is **`gpu-subfv`**. Its one setting is
**r**, the sub-grid factor: the `.par` keyword `subgrid <r>`, the run tool's `SUBGRID_R` field (1-8,
blank = 4). The solver runs on a **coarse grid of cell size dx·r**, and each
coarse cell keeps its **r×r** fine LiDAR cells as a stage-volume table, so a run costs about **r²**
less than the native grid while depths are downscaled back to the native grid. r=1 is plain FV1 on
the native grid. Bigger r = faster and coarser hydraulics; r=4 is the default and was confirmed on
Lake Delhi.

### Why the DG2 slope limiter is on, and how to turn it off

Boann's DG2 solver is the engine word **`gpu-dg2`** (this is Boann's own DG2, not LISFLOOD-FP's DG2,
which the Runner does not offer). Its **slope limiter is ON by default** because the GPU works in
**float32**: at a standing lake the **round-off** in the slope terms grows until the time step
collapses. To turn the limiter off, put the `.par` keyword **`nolimitslopes`** in the deck. Do that
only for strongly dynamic flows (a dam-break front), never for a run that holds a still pool.

Where it runs: the Mac's Metal GPU when there is one; on Windows an Intel Arc, through OpenCL, for ACC, FV1,
FV2, DG2 and sub-grid FV; else the CPU build of the same kernels (any other OpenCL GPU only when asked for). Since
Runner 3.43.0 the CPU build uses every core (OpenMP; `DAMSAFETY_MF_THREADS` sets the count,
`DAMSAFETY_MF_OPENMP=0` forces one core) and release zips ship it prebuilt for Linux, Windows and
macOS (the DamIT Runner zip for Windows only), so no compiler is needed there; multi-core and one-core give the same numbers bit for bit.
`DAMSAFETY_MF_BACKEND=metal|opencl|cpu` forces one backend. The GPU and CPU builds agree
to round-off in the same precision (tests, and on real Apple GPUs in CI); ACC and sub-grid local inertial run in double
on the CPU and in single on a GPU unless told otherwise, so those can differ a little more. Speed-ups seen on an M2 Pro GPU: about 18-30x over
LISFLOOD-FP on the CPU. Metal kernels are limited to 31 buffers, which shapes the FV2/DG2 layouts.

### Single or double precision

DamIT Runner 0.37.0 can choose the numbers Boann computes in: **`BOANN_PRECISION`**, an advanced field of
`damit_run:batch`, `:sensitivity`, `:cascade` and `:estimate` (0 Automatic, the default; 1 Single; 2 Double), or the
environment variable **`DAMSAFETY_MF_PRECISION=single|double`**, set before QGIS starts. `damit_run:rundam` and the
Screener have no such field and follow the variable. The field wins over the variable.

- **Automatic** is what each solver always ran in: double (float64) for ACC, quadtree ACC and sub-grid local
  inertial (NIT) on the CPU, single (float32) for everything else.
- **Single** is right for most flood maps. **Double** is for a small inflow or light rain on deep water, for a
  volume balance that must close, and for checking whether a result depends on rounding.
- **Cost of double:** about nothing on the CPU. On an Intel Arc (1.1 million cells) ACC took 1.25 times as long,
  FV1 1.7, FV2 3.6 and DG2 3.7.
- An Apple GPU has no double precision: a double run goes to the CPU, and `DAMSAFETY_MF_BACKEND=metal` with
  double stops with a message.
- The log and the report name the precision used ("Boann ran on ..."). A run in another precision starts over
  instead of resuming.

## Run controls

- **CFL and THETA** are advanced run-tool numbers (`.par` keywords `cfl`, `theta`; also
  `initial_tstep`). Blank = engine default, so a default run is unchanged. Each solver clamps CFL to
  its own ceiling (DG2 1/3, FV 0.45). Time step: `dt = cfl·dx/√(g·h_max)` (ACC), on `|u|+√(gh)` for
  the FV family.
- **Automatic damped re-run:** a run with more than 1 % volume error (`STABILITY_RETRY_PCT`) is run
  once more at theta 0.7 / CFL 0.5 (`STABLE_THETA`, `STABLE_CFL`), and later runs of the dam keep
  those settings (`lisflood/stable_settings.json`). It covers every Boann engine (they write a
  `.mass` file); the log names the engine.
- **Manning n default is 0.05** (was 0.06 until Runner 3.27.0, all entry points). A spatially varying
  NLCD table is preferred when available.
- **BoannGrid below-water channel carve** (`carve_channels`, Runner 3.40.0) is research-gated and is
  NOT part of a default run.
- `physicalinflow` in the `.par`: the breach cell counts the step's inflow as available water (mass-
  conserving, differs from LISFLOOD-FP at the breach cell by up to 0.2 m). Default follows LF order.

## Known behaviours and traps

- **Valley ponds flat behind an open edge (sub-grid FV):** on Runner 3.42.0 and earlier, `gpu-subfv`
  padded the grid up to a multiple of r with high ground and read the east and south open-edge
  profiles from the padding, so those edges had **zero outflow** whenever the deck's rows or columns
  were not a multiple of r. Lake Delhi (1982×2314 cells) was walled at r=3, 4 and 8: lower valley
  +17 ft at the high-water marks, outflow 0.1 % of inflow. The fix is Runner 3.42.1 (DWR_Plugins PR
  #462, merged 2026-11-22): at r=4 the survey mean miss went from +16.99 ft to +0.84 ft. **Check
  first:** the outflow in the run's `.mass` file (Qout): near zero while the stored volume keeps rising
  means the open edges are walled. Then: is the deck's row or column count a multiple of r (the padding),
  and is the Runner older than 3.42.1? Upgrade, or pick an r that divides both, then re-run. Check outflow before roughness, conveyance or the
  boundary condition (three wrong diagnoses were written before anyone looked).
- An r-sweep on the unfixed code misleads: r=1 and r=2 can drain while r=3+ is walled, which looks
  like a resolution effect.
- **LISFLOOD-FP 8.3 SGC limit-cycles** on a steep prismatic channel (Qout oscillates, reads about
  7.6 cm below analytic Manning); Boann SGC is stable and within about 3 cm. A Boann-vs-LF in-channel
  gap of 5-9 cm there is LF reading low, not Boann high.
- **Breach inflow cell depth** follows LISFLOOD-FP's DryCheck order by default and so changes with
  CFL (3.32 m at 0.7, 2.65 m at 0.5 on DWR-2801); not an engine error.
- Arithmetic is float32 on a GPU unless double is chosen (an Apple GPU has no float64); beds are stored relative to the
  lowest cell so depths keep about 1e-5 m resolution; volumes are summed in float64 on the host.
- Boann's GPU path is Metal on a Mac and OpenCL elsewhere. LISFLOOD-FP's GPU path is
  CUDA only; ANUGA is CPU/MPI.

## Mesh decision

Boann stays on a structured square grid (GPU lockstep). Unstructured or triangle meshes are ANUGA's
job. Channel and breakline detail comes from SGC, sub-grid FV and BoannGrid conditioning, not from
the mesh. BoannGrid conditioning is not baked into terrain exported to HEC-RAS (RAS uses breaklines).
