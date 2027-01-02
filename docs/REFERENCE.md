# DamIT reference (full plugin, catalog and hand-off details)

The short introduction is the [README](../README.md). This page keeps the full detail.

DamIT: multi-jurisdiction dam hazard screening, breach modeling, and classification plugins for QGIS
(3.28 – 4.99, Qt5 and Qt6).

> **Suggestions, not determinations.** Every DamIT result is a *suggested* classification. The engineer of
> record and the regulating agency make the determination.

## Plugins in this repository

| Folder | Display name | Processing provider | Role |
|---|---|---|---|
| `damit_catalog/` | DamIT Catalog | none | Appendix A data catalog (JSON) + Python loader, evaluator and hand-off schema |
| `damit_screener/` | DamIT Screener | `damit_screen` | Preflight, scenario-driven screening chain with a 2D screening flood (built-in engine), preliminary suggestion, hand-off packages |
| `damit_runner/` | DamIT Runner | `damit_run` | Full breach engine: LISFLOOD-FP (built-in solver), ANUGA 2D, HEC-RAS 2D. 8 Processing algorithms: rundam, batch, sensitivity, cascade, hydrograph, estimate, check, finishanuga |
| [`damit_hazard/`](../damit_hazard/README.md) | DamIT Hazard | `damit` | Suggested hazard class from flood rasters and receptor layers, 19 jurisdiction presets or a custom method set (`damit:classify`) |
| [`damit_core/`](../damit_core/README.md) | DamIT Core | none | Shared library: suite settings, DamIT plugin list and version check, US state table, dam-record field helpers, catalog access, HTTP helper. Menu: About only |
| [`damit_setup/`](../damit_setup/README.md) | DamIT Setup | none | Start here: suite data folder, work folder, state / preset, suite check, settings fill, hand-off to `damit_screen:preflight` |
| [`damit_data/`](../damit_data/README.md) | DamIT Data | `damit_data` | 9 national data sources: NSI, Microsoft footprints, OSM, USA Structures, HPMS roads, FRA rail, Census TIGER counties, NBI bridges, HIFLD facilities (`damit_data:download`, `:status`; `get_data.py` runs the same download from a terminal with no QGIS) |
| [`damit_hazardlite/`](../damit_hazardlite/README.md) | DamIT Hazard Lite | `damit_lite` | One tool, `damit_lite:classify`: suggested class from depth / velocity rasters at structures, roads and rail with DamIT Catalog presets or custom methods |
| [`damit_pmp/`](../damit_pmp/README.md) | DamIT PMP | `damit_pmp` | NOAA Atlas 14 only: point / basin precipitation-frequency tables, Atlas 14 GIS grids fetched from NOAA for any return period and duration, alternating-block hyetograph, grid basin statistics, LISFLOOD-FP / ANUGA rain-on-grid files, an ANUGA rain-on-grid job on the runner's gmsh mesh (no PMP values; launches nothing unless asked) |
| [`damit_finder/`](../damit_finder/README.md) | DamIT Finder | `damit_find` | Structures not on the lists: fills across streams in the LiDAR (dams, dry dams, road fills), ponds and dugouts in a water-body layer, road / rail stream crossings (culverts); each listed / unsure / new against the NID and the other layers you give |
| [`damit_crest/`](../damit_crest/README.md) | DamIT Crest | none (desktop app) | Local desktop app (pywebview), adapted from Crest: draw a dam, size its breach, view results and flood maps, and hand one dam to the DamIT QGIS plugins through `qgis_process` |

**DamIT Hazard** (`damit_hazard/`, provider `damit`, algorithm `damit:classify`) classifies finished runs from
rasters and receptors. DamIT Screener and DamIT Runner do not use the `damit` provider id and do not classify
finished rasters.

**NID dams only.** The dam inventory for every DamIT plugin is the USACE National Inventory of Dams (NID).
A dam record needs an NID ID (two letters and digits, e.g. `ND00199`): `dam_id` should be the NID ID, or a
`nid_id` field carries it (a different `dam_id` with a valid `nid_id` passes with a warning). Refused, even
when `nid_id` is set or the record is new / a sample: a `nid_id` that is not an NID ID, a `dam_id` that is a
different NID ID than `nid_id`, and a state dam-safety / dugout / unknown-structure id (`DWR-2801`, `DUG-130`,
`UNK-…`). The only records allowed without an NID ID are a new / proposed dam (`is_new` true or
`new_or_existing` = new / proposed) and a desk sample (`is_sample` true); they pass with a warning / gap.
One rule, `handoff.nid_rule` in DamIT Catalog, used by DamIT Screener (a dam problem, FAIL), DamIT Runner (the
package is rejected) and DamIT Hazard (`damit:classify` fails on such a `DAM_JSON`). DamIT Crest hands off
`dam_id` = NID ID, `nid_id`, `is_new` and `is_sample` (and `NID_ID` / `IS_NEW` / `IS_SAMPLE` to
`damit_run:rundam`) and stops before `qgis_process` on a record the plugins would refuse. Presets (including
North Dakota REG_05.2026) are unchanged.


DamIT Hazard, DamIT Screener and DamIT Runner all declare `plugin_dependencies=DamIT Catalog` and read their
presets, methods and thresholds from it, so install DamIT Catalog first (the QGIS Plugin Manager offers it). None of the DamIT plugins depend on the DamSafety / DWR plugins.

DamIT Setup, DamIT Data, DamIT Hazard Lite, DamIT PMP and DamIT Finder declare `plugin_dependencies=DamIT Core` (Setup and
Hazard Lite also DamIT Catalog). Install order: DamIT Core, DamIT Catalog, then the rest. Provider IDs are all
distinct: `damit` (Hazard), `damit_lite` (Hazard Lite), `damit_screen`, `damit_run`, `damit_data`, `damit_pmp`, `damit_find`;
no DamIT tool hands off to `nddam:*` or `ndbreach:*`. DamIT Hazard, Screener, Runner and Crest do not import
DamIT Core yet; they can switch to its settings / plugin registry later.

## The catalog: Appendix A as data

`damit_catalog/data/` holds Appendix A of *US Dam Hazard Classification — Corrected Edition* (Nov 9, 2026),
pages 18–30:

| File | Content |
|---|---|
| `catalog.json` | Manifest: catalog version, source, the two operating modes, combination logic, validation flags |
| `methods.json` | Methods M1–M13 (M4a–c, M8a–g, M9a–c, M10a–b, M11a–c, M12a–d): name, inputs, parameters, class returned, strength (rule / advisory), citation, verification status, and the rules in a small JSON condition language |
| `scenarios.json` | Scenarios S1–S7 (pool rule, dam fields each needs) and domain cutoffs D1, D2 |
| `modifiers.json` | Modifiers R1–R10 |
| `labels.json` | Class-label normalization (ordinal 0 Minimal … 4 Extremely High, local equivalents) |
| `hazard.json` | DamIT Hazard's engine profile: receptor-type vocabulary, TM-11 chart assignment, sampling defaults, per-preset notes. Repeats no threshold of the other files and holds no rule DamIT Screener would miss |
| `presets.json` | FEMA 333, USBR (ACER TM-11), BIA, NRCS, North Dakota (REG_05.2026), Nebraska, New York, Virginia, Texas, Idaho, Colorado, Rhode Island, Arizona, California, Alaska (Appendix A.6); Alabama, North Carolina, USACE, TVA (Nov 2026 Summaries); `no_preset` lists FERC, USFWS, MSHA and the other ~40 states with the reason |

Preset IDs may have aliases (`presets.json` `aliases`): `USBR_TM11` is accepted everywhere `USBR` is (Screener
`PRESET`, hand-off validation, `damit:classify` `PRESET_ID`) and a run records the stored ID `USBR`.

Every threshold, label map, method parameter, scenario and modifier lives in those files; the Python code only
validates ID formats and interprets the rule language. **Presets can be updated without a plugin release**:
edit a copy of `data/` and point `DAMIT_CATALOG_DIR` (or the Screener's `catalog_dir` setting) at it. Each run
records the catalog version and a SHA-256 of the data files.

Items the document marks *(unverified)* or *(secondary)* carry that status and raise a flag. Where the
document has a dash (no confirmed method) the preset falls back to M13 and engineering judgment; where it
confirms no scenario, the user must pick one and the run is flagged. M1's depth–velocity chart curves are not
digitized in the catalog: M1 reads a per-structure `m1_zone` (from DamIT Hazard or the engineer) and is
blocked, with a flag, on a 1D run when the preset requires 2D.

#### Catalog 2026.11.09.4: the two Nov 2026 source documents

The catalog follows two documents (both recorded in `catalog.json` `source`):

* *US Dam Hazard Classification — Corrected Edition* (Nov 9, 2026; re-issued 22:17 UTC). Its text, including
  Appendix A, is identical to the edition the catalog was built from; the presets were re-checked against
  Appendix A after the later PRs.
* *In-Depth Summaries: Dam & Pond Hazard Classification — Federal Agencies and the States* (compiled Nov 2026,
  printed Nov 9, 2026). Where it is more current or more precise, it corrects or enriches the presets:
  * New presets **AL**, **NC**, **USACE** (M5 secondary) and **TVA**: FEMA 333-style M5 (High at 1+ life) + M13,
    no confirmed scenario, flagged `method_fallback_m13` (the sources give no jurisdiction-specific criteria).
    Alabama notes: AEMA, effective Oct 1, 2026, voluntary for private owners, act number secondary.
    North Carolina's small-dam exemption is a jurisdiction rule and is not encoded.
  * **TX** adds M13 with 30 TAC § 299.14's economic-loss wording (isolated homes, secondary highways, minor
    railroads, utility interruption → Significant; excessive urban economic loss → High) beside M4c.
  * **AK** M13 uses the 11 AAC 93.157 Class II / III wording; the anadromous-fish criterion is the current
    one and the old "salmon spawning habitat" wording is named only as superseded.
  * **NY** adds M5 (High at 1+ life): TOGS 3.1.5 "where loss of a single human life is likely … Class C".
  * **USBR** S5 for borderline dams is no longer marked unverified (Summaries F-3).
  * Citations and notes updated (ND REG_05.2026 § 5.5 → "§ 5.1.3" error flagged, NE DWEE, CO Rule 4.13, RI,
    AZ, VA superseded size-based SDF note, NRCS NEM § 520.21).
  * FERC, USFWS, MSHA and the remaining ~40 states get no preset (`presets.json` `no_preset` says why).
* Kept as decided: USBR M1 marks lives and M5 sets the class; M3 institution datums; status marks. NRCS stays
  `unverified` although the Summaries report NEM § 520.21 verified verbatim (`status_review`): the owner decides.

#### Decisions recorded in catalog 2026.11.09.3

These were open questions in PR #5. They are catalog data, so DamIT Hazard and DamIT Screener (and Hazard
Lite, which uses the same evaluator) apply them the same way.

* **USBR M1.** M1 marks the lives in jeopardy (habitable structures in the high-danger zone) and M5 sets the
  class: 1–6 Significant, 7 or more High. In `presets.json`, the USBR preset gives M1 `class_zones: []`, so M1
  cannot return High by itself. Other presets keep the general M1 rule (high-danger zone → High).
* **M3 institutions.** The Significant / Low split uses depth above the foundation ground line, and the High
  test (2 ft, DV 15) uses depth above the lowest occupied floor. These are the catalog's existing M3 rules and
  values. DamIT Hazard now reads each M3 row's datums from those rules instead of using the floor for both.
  M10b uses the same datums.
* **Status marks.** A preset's document status is `presets.json` `status` (allowed values: `status_values`).
  NRCS is `unverified` because its hazard-definition wording is unverified, and New York is `draft` because
  TOGS 3.1.5 is marked DRAFT. `resolve_preset` returns the status and raises a `preset_status` flag, and
  DamIT Hazard shows it beside the preset name. Methods stay `as_documented`, so DamIT Hazard's older
  method-level draft marks (M4b, M8d, M8f, M9c, M10a, M11c, M12b, D1; M13 unverified) are not restored: they
  came from the NY and NRCS presets.
* **New York R2 / R8.** `modifiers.json` adds R2 `floor_presumption` (default false) and R8 `variant` (default
  `storage_limit`). New York's `modifier_overrides` set `floor_presumption: true` and `lowering_from_high`.
  Before, these were only in `hazard.json`, which DamIT Screener does not read.

### Preset mode and custom mode

* **Preset mode** — pick a state or agency; its scenarios, method IDs with parameter overrides, modifiers and
  class labels are loaded (e.g. North Dakota: S3 + S7; M1 two charts, 2D; M2 > 2 ft, 1D only; M6 advisory;
  M8a, M8b, M9a, M11a; R2, R3, R4 advisory, R5, R7, R8, R9; Low / Medium / High).
* **Custom mode** — tick method IDs; no state or agency names are shown, parameters stay editable, results use
  the generic labels. Source citations still go in the run report.

Combination logic (Appendix A): every enabled scenario runs and the most severe governs; the suggested class
is the highest *rule*-strength result across receptors; advisory results are reported beside it and applied
only if the user opts in; modifiers (R-codes) are applied; the driving receptors and method IDs are reported.

## DamIT Screener (`damit_screen`)

| Algorithm | What it does |
|---|---|
| `damit_screen:preflight` | Work folder, disk, catalog, preset/custom selection and its flags, dams layer and the fields each chosen scenario needs, terrain, receptor fields the enabled methods read. Missing inputs are WARN/FAIL, never passed. |
| `damit_screen:runchain` | Preflight (a FAIL refuses the run), then per dam: prepare → terrain → storage at each scenario pool → breach direction → hydrograph → triage (M13) → 2D screening flood (engine2d) → preliminary suggestion → hand-off. Writes a Markdown run report. |
| `damit_screen:prepare`, `:terrain`, `:storage`, `:breachdirection`, `:hydrograph`, `:triage`, `:engine2d`, `:suggest` | The individual steps. |
| `damit_screen:handoff` | Writes `<work>/handoff/<dam>/damit_handoff.json` for DamIT Runner. |
| `damit_screen:report` | Rewrites the run report from the chain summary. |

0.2.0 `engine2d` is the DamSafety Screening tool-7 flood (`damit_runner/flood/screen.py`, the built-in
finite-volume engine, run in the QGIS process): the dam's hydrograph CSV, else a Froehlich (2008) piping breach,
sunny day from the top of dam with no outlet or spillway flow; inflow at the downstream toe (lowest ground 5 m to
H × (DS slope + 1) from the dam line, 3:1 when the slope is missing, never more than 150 m, side check); 20 m cell,
12 h clock grown × 1.5 to 96 h, 1,500 m clip and 600 m corridor grown to 12,000 m (`larger_clips` 0 / 1 / 2), and a
wall-clock limit of 0.8 × `DAMIT_SCREENING_TIMEOUT_S` (else 3600 s) after which the maxima so far are kept and
flagged partial. It writes `Screening Depth (Max).tif`, `Screening Velocity (Max).tif`, `Screening DV (Max).tif`
and `Screening Arrival Time.tif` into `<work>/dams/<id>/`, samples peak depth / velocity / DV over wet cells at the
receptors (and the TM-11 M1 chart zone, from DamIT Hazard's digitized charts when installed), and the suggestion
step gives the preliminary class. Settings JSON: `engine2d` (`builtin` | `off`), `grid_m`, `simh`, `simmax`,
`larger_clips`, `local_dem`, `timeout_s`, `z_units`. DamIT Screener never launches LISFLOOD-FP, ANUGA, HEC-RAS or
Wine; it needs DamIT Runner (plugin dependency) for the flood package.

0.3.0 (review-only follow-up to #16): `engine2d` = `lisflood` runs the screening flood on LISFLOOD-FP (ACC, the
same injection cells, under the same time limit; `lisflood_exe`, else an installed LISFLOOD-FP, else the built-in
engine with a warning); `builtin` stays the default. `larger_clips` 1 (the default) downloads each larger clip
fresh from the USGS 3DEP service into `<work>/dams/<id>/screen_inputs/terrain_3dep/r<radius>m/` (a new folder each
time; a failed download is noted and that clip uses the run's DEM). The step reports OK after a successful flood
(the terrain-edge case is in the detail) and names the engine used. `breach_direction` estimates the azimuth as
DamSafety Screening does (dam line + reservoir point + DEM; else reservoir → dam point; else the steepest DEM drop;
low-confidence cases say so) instead of a gap, and `terrain` checks coverage in the DEM's own CRS.

0.3.4 (2026-11-17): `larger_clips` defaults to the configured pack DEM. When the DamIT data folder, `DAMIT_DATA`,
`NDSUITE_DATA` / `NDSUITE_PACK` or `~/.ndsuite/config.json` holds a DEM in `<folder>/dem`, the larger clips are read
from it (`larger_clips` 2, `local_dem` = that DEM file) instead of a fresh 3DEP download. 3DEP is still used when there
is no pack DEM, when the settings JSON sets `larger_clips` itself, when `offline_pack_terrain` is false, or when the DEM
does not cover the dam (checked per dam from its prepared point). The source is logged; the pack is never written.

0.3.5 (2026-11-18): `damit_screen:runchain` ends as failed, not OK, when a dam's screening flood (`engine2d`) failed or
did not run; `engine2d` = `off` is still OK. The run report leads with the chain result and `chain_summary.json` lists
those dams in `flood_failed`.

## DamIT Runner (`damit_run`)

| Algorithm | What it does |
|---|---|
| `damit_run:rundam` | Accepts a hand-off package (or equivalent parameters), validates it against the catalog, creates a **new** run folder and runs the breach model there (DRY_RUN off, the default), then copies the final rasters and vectors into `<DAMS_FOLDER>/<dam id>/`. DRY_RUN on: `run_setup.json`, the package, `README_run.md` and the expected-output contract only. |
| `damit_run:checkhandoff` | Validates a package and lists what a run still needs. |
| `damit_run:hecrasexport` | Writes a HEC-RAS project from a finished run. It does not run HEC-RAS. |
| `damit_run:batch` | The ported DamSafety batch: a layer of dams, one breach run each, with a summary CSV. Since 0.6.0 `WORKERS` above 1 runs that many dams at the same time, each in its own `qgis_process` worker with a share of the cores. |
| `damit_run:sensitivity`, `damit_run:cascade` | The ported sensitivity runs for one dam, and the failure of dams in a chain. |
| `damit_run:hydrograph`, `damit_run:estimate`, `damit_run:check` | Breach hydrograph only; run-time estimate for one dam; check of the LISFLOOD-FP / ANUGA installation. |
| `damit_run:finishanuga`, `damit_run:delineate` | Finish an ANUGA run after QGIS closed; delineate the watershed of a dam (USGS StreamStats). |

The eight tools from `batch` down are the DamSafety Runner's own (`algorithms/engine.py`, `core/`), registered since
0.4.1. Until then they failed to import and were silently absent. They take DamSafety's parameters and write
DamSafety's dam-folder layout; `damit_run:rundam` stays the tool the Screener hand-off and DamIT Crest call.

**Two engine trees (intentional).** Keep both; do not collapse them in one pass:

| Tree | Role |
|---|---|
| `damit_runner/flood/` | Live path for `damit_run:rundam`, Screener `engine2d`, and provider LISFLOOD settings. Smaller, DamIT-shaped. |
| `damit_runner/core/` | Ported DamSafety Runner science used by `batch` / `sensitivity` / `cascade` / HEC export and the parity gate. |

Shared basenames (for example `lisflood.py`, `breach.py`) may diverge in size; `scripts/check_engine_parity.py` tracks `core/` (and `flood/breach.py`) against DamSafety. Modules that DamSafety wires only through unported `algorithms_*.py` files were removed from DamIT when they had zero callers here; the rest stay under `not_ported` / optional `_opt("algorithms_*")` imports until those algorithm modules are ported.

**Batch workers (0.6.0).** One dam gains little from more LISFLOOD-FP threads, so a long batch is shortened by running
dams side by side. Workers need `qgis_process` (set `NDBREACH_QGIS_PROCESS` to its full path if it is not found), layers
that are files, and DamIT Runner enabled for `qgis_process` in the profile. When they cannot be used the log says why
and the dams run one after another. Each worker's log and one-row summary are kept in `<Dams folder>/_batch_workers/`.
The rows are the same as one dam after another.

**ANUGA checkpoints are signed (0.6.0).** A checkpoint is a Python pickle, and loading one runs the code inside it, so a
dam folder from somewhere else could run anything when resumed. The worker signs each checkpoint it saves
(`<checkpoint>.pickle.sig`, HMAC-SHA256 under a key in your own settings folder, `DamIT/anuga_checkpoint.key`) and loads
only one that verifies. Unsigned, signed on another computer, or changed since: the run stops, says why and keeps the
checkpoints. `NDBREACH_ANUGA_RESUME_TRUST=1` loads your own older ones for one run; `NDBREACH_CKPT_KEY_FILE` names a key
file to share between your own computers.

**Engine parity with DamSafety.** `core/`, `algorithms/engine.py`, `flood/breach.py` and DamIT Finder are ports of
the DamSafety plugins ([DWR_Plugins](https://github.com/nickdbendickson/DWR_Plugins)). `scripts/check_engine_parity.py`
compares every ported file with its original: identical, differing exactly as recorded in `damit_runner/PARITY.json`
(DamIT's names, imports and wording), or drifted, which fails. CI runs it on pull requests against the recorded
DamSafety commit and daily against DamSafety's `main`. After porting a DamSafety change run
`python3 scripts/check_engine_parity.py --dwr <DWR_Plugins checkout> --update` and commit `PARITY.json` with it.

0.2.0 runs the model like the DamSafety Runner's `rundam` (`ndbreach:rundam`, DWR_Plugins main), with its parameter
names and defaults: `METHOD` (Froehlich 2008 piping by default; TR-60, MacDonald, Von Thun & Gillette, Froehlich
1995, your CSV), `TIER` (LISFLOOD-FP only / then ANUGA; HEC-RAS 2D refused), `FORCE_ANUGA`, `CELL` 10 m,
`GRID_REFINE` on, `GRID_CHECK_CELL` 0, `MANNING` 0.06, `ARRIVAL_FT` 0.1, `EDGE_TOL_FT` 1, `LENGTH_MI` 4,
`HALF_WIDTH_MI` 1, `STEP_MI` 3, `MAX_EXTENT_MI` 20, `MAX_RUNS` 6, `LISFLOOD_MAX_WALL_S` 0 (24 h),
`LISFLOOD_MAX_TOTAL_WALL_S` 0, `DURATION_HR` 0 (automatic), `DURATION_MAX_HR` 96, `ANUGA_FINE` 100 m²,
`ANUGA_COARSE` 1000 m², `ANUGA_NEAR_MI` 1, `ANUGA_BUFFER` 500 m, `THREADS` 0, `LISFLOOD_EXE` (empty = `lisflood` on
PATH; `builtin` = the built-in numpy engine, never chosen by itself), `ANUGA_PYTHON`, `KEEP_FILES`, `PRODUCTS`,
`CONTOURS_HR` "0.25, 0.5, 1, 2, 4, 8", `PIPE_FRACTION` 0.5, `PIPE_DIA_FT` 0.5, `DEM_Z`. The preset is a sunny day:
no outlet or spillway flow, the reservoir starts at the top of dam, a piping breach (`PMF_FT` is recorded only).
Since 0.5.0 the scenario can be changed: `START_POOL` (top of dam / normal pool, `NORMAL_POOL_FT` or dam.json /
a stated elevation, `START_WSE_FT`) moves the sunny-day pool, held as its depth below the top of dam, and the breach
equations then use the storage at that pool; `SCENARIO` = flood routes a PMP/PMF inflow hydrograph (`INFLOW_CSV`,
hours and cfs) through the reservoir, the spillway rating (`SPILLWAY_CSV`), an auxiliary spillway weir
(`AUX_CREST_FT`, `AUX_LENGTH_FT`, `AUX_C` 2.6) and over the crest, and breaches the dam at the highest pool, at a
time or at a pool elevation (`TRIGGER`, `TRIGGER_VALUE`; arrival times count from breach initiation); `SCENARIO` =
flood with no breach models that routed outflow with the dam standing, and `run_report.json` then says
`breach_occurs: false`. The flood run with a breach models the with-breach outflow only; `damit_run:batch` and the
other ported tools run the baseline and the incremental rasters too. The inflow is the toe band rule
above. Outputs (US units) in `<run>/outputs/` and the dam folder: `Depth (Max).tif`, `Velocity (Max).tif`,
`WSE (Max).tif`, `Arrival Time.tif`, `hmax_ft.tif` (+ `vmax_fps`, `arr_hr`, `wsemax_ft`), `Flood Polygons (Max
Depth).geojson`, `Flood Extent.geojson`, `Arrival Zones.geojson`, `breach_hydrograph.csv`. It never starts HEC-RAS,
Wine, `ndbreach:rundam` or `ndbreach:batch`; only `damit_runner/flood/lisflood.py` starts a process (LISFLOOD-FP or
the ANUGA worker). Runner attaches catalog metadata and citations; classification is DamIT Hazard's job
(`damit:classify`).

0.3.0 (review-only follow-up to #16): an empty `LISFLOOD_EXE` searches the provider settings
(`DAMIT_RUN_LISFLOOD_EXE`, `DAMIT_RUN_USE_BUILTIN`, then the ND Breach Runner's `NDBREACH_LISFLOOD_EXE`),
`NDBREACH_LISFLOOD`, PATH and the usual install places, and runs the built-in engine **with a warning** when none is
found, as the old ND Breach Runner did; a named path that does not exist is still an error. The engine used is in
`run_report.json` / `run_setup.json` (`engine_selection`) and the outputs `ENGINE_USED`, `ENGINE_FALLBACK`,
`ENGINE_NOTE`. `OUTFLOW_EXTEND_PCT` (5) works as in the DamSafety Runner: once that share of the breach volume has
left through the model edges (LISFLOOD-FP `.mass`), every edge carrying at least 10% of the outflow and wet past the
arrival depth also moves out, even under `EDGE_TOL_FT`; a clock extension is not counted as a run. The ANUGA tier
uses the DamSafety Runner's default mesh (flood mask + buffer, refined near field, inlet at least 3 cells, a wider
second pass when the flood reaches the mesh edge; needs scipy).

0.6.5 (2026-11-18): an empty `LISFLOOD_EXE` with no provider setting also finds the LISFLOOD-FP the dam-suite
`install-all` package builds in `<DAMSUITE_PREFIX or ~/dam-suite>/bin` (`lisflood`, `lisflood.exe` on Windows), before
the other install places. Before, a Runner without the provider setting (headless, another profile) fell back to the
built-in engine although the installer had built LISFLOOD-FP. No model-number changes.

0.6.6 (2026-11-18): LISFLOOD-FP `.bdy` times strictly increase at the printed 4 decimals (damit #126). The Screener's
2D screening on LISFLOOD-FP (`flood/screen.py`) wrote 0.55 h and the 30 s grid's 1980 s both as `1980.0000`, and
LISFLOOD-FP stopped with "Time Series invalid time values" (DWR-2801); `Hydrograph.resampled` (`flood/breach.py`,
`core/breach.py`) takes DamSafety Runner 3.20.14's fix (DWR_Plugins #397) for records of 5,000 or more breakpoints.
Only times within 0.002 s of another are dropped; no other model-number change.

0.6.8 (2026-11-18): with `LISFLOOD_EXE` and the provider settings empty, the dam-suite installer's
`<DAMSUITE_PREFIX or ~/dam-suite>/bin` LISFLOOD-FP comes before PATH, so an older LISFLOOD-FP on PATH (an 8.2 wrapper on
the test box) no longer wins over the installer's 8.3. Order: `LISFLOOD_EXE`, provider setting, `NDBREACH_LISFLOOD`,
installer bin, PATH, the usual install places, then the built-in engine with its warning. The same order in
`data_conventions.lisflood_candidates` and DamIT PMP 0.4.6's `runner_shared` copy. No model-number changes.

North Dakota M1 (catalog plugin 0.1.1): a structure in the TM-11 judgment zone gives **Medium** (still flagged for
engineer review; R7 can take it higher). Other presets keep `judgment_class` null (flag only).

### Boann in DamIT Runner (0.48.0)

DamIT Runner 0.48.0 includes **Boann 18.0.3**, updated from 18.0.0. The folder `damit_runner/boann/`
is an exact copy of `DamSafety_Core/boann/` in
[DWR_Plugins](https://github.com/nickdbendickson/DWR_Plugins).

**No flood moves from 18.0.0 to 18.0.3 (Runner 0.47.0 to 0.48.0):** Boann on the CPU is faster, with the same result
files. The notes below are for runs made with Boann 17.1.4 or older (Runner 0.46.0 or older).

**Run again: Boann ACC and quadtree ACC floods with water over 10 m (33 ft) deep.** ACC used to move such
water as if it were 10 m deep. The old flood was too deep near the dam, and late and too shallow further
down. LISFLOOD-FP (the default engine) and the built-in engine still have that limit, so they no longer
agree with Boann ACC in deeper water. Their floods do not move, and neither do NIT, ANUGA or other Boann
floods under 10 m deep, but for the two points marked below.

**Steep valleys and sudden failures: check with Boann FV1.** Where the valley falls about 1 in 100 or more,
or a dam lets go at once, ACC and NIT can read a fast front several times too deep, and ACC is now further
off there than before: a 30 m dam on a made-up 2 % valley gave 87 ft 4 km down on ACC (57 ft before) and
39 ft on FV1. The Runner's report and log, and the notes of the Screener's `engine2d` step, now say so when
the water is over 10 m deep. A sensitivity or probabilistic report repeats it from its base run.

A dam run or Monte Carlo study begun under an older Boann starts over once, because saved checkpoints
and run keys include Boann's version.

Runs last made before Runner 0.44.0 (Boann 17.0.5 or older) have a longer list: see 0.44.0, 0.42.0
and 0.41.0 in the `changelog` of [`damit_runner/metadata.txt`](../damit_runner/metadata.txt).

**Other changes since 17.1.4**

- **Culvert guesses (can move a flood):** a road that meets the same channel more than once gets a guess at
  each crossing, named `(crossing 2)` and so on. An inventory culvert goes to the nearest one, so a culvert
  can appear or move. Look at `culvert_candidates.csv`.
- **Sub-grid FV (moves in one case):** it no longer sloshes where a narrow channel runs along the line
  between two coarse cells. The old flood there was too deep (about 0.1 m at r 4, up to 0.8 m at r 6 to 8)
  and several times too fast at r 6 to 8: run it again. Runs at r 6 to 8 can take up to about 2.5 times the
  steps.
- **Faster on the CPU (17.1.5, 17.1.6):** ACC, FV1, FV2, fv2h and DG2 keep one team of threads for a batch
  of steps, and Windows builds no longer put the friction's 4/3 power through a slow `powf`. Results are the
  same byte for byte.
- **Faster on the CPU (18.0.1 to 18.0.3):** NIT, sub-grid FV and the quadtree solvers keep one team of threads
  too, every solver's loops read less from memory, and NIT leaves dry faces out. On a Windows PC those four took
  from a fifth to two thirds of the time on two made-up floods; the others gained little or nothing. Results are
  the same byte for byte.
- **Storm files:** a `.rain` or `.melt` file with more rows than its count stops the run and names the line.
- **DamIT defaults:** unchanged. LISFLOOD-FP is still the default engine, the starting cell is 10 m,
  `DAM_POINT_CHECK` stays `warn`, `CULVERT_PACK_CROSSINGS` and `STORM_SOILS` stay hidden. `fv2h` and
  `autocrest` (17.1.0) are still only on Boann's command line.

**Pinned version.** [`damit_runner/BOANN.lock`](../damit_runner/BOANN.lock) records the Boann version,
the DWR_Plugins commit it was copied from (`70991638`), and the SHA-256 of every copied file. These files
match Boann commit `228c3759`. Do not edit the copied folder or the lock file by hand. Make an
engine change in DWR_Plugins, merge it there, then copy it into DamIT in a sync pull request:

```bash
python3 scripts/boann_sync.py --check                               # copied files match the lock
python3 scripts/boann_sync.py --check --dwr /path/to/DWR_Plugins    # also match that DWR_Plugins checkout
python3 scripts/boann_sync.py --dwr /path/to/DWR_Plugins            # copy and rewrite the lock
```

**License.** Boann is **proprietary** and is not covered by the GPL that applies to DamIT's own plugin
code. The notice is [`damit_runner/BOANN_LICENSE.txt`](../damit_runner/BOANN_LICENSE.txt); the DamIT
Runner zip carries it with the engine. See also [LICENSING.md](../LICENSING.md) and
[THIRD-PARTY.md](THIRD-PARTY.md). The version history is the `changelog` field of
[`damit_runner/metadata.txt`](../damit_runner/metadata.txt).

## Hand-off schema (`damit.handoff` v1)


Written by `damit_screen:handoff` / `:runchain`, read by `damit_run:rundam`, and readable by DamIT Hazard next
to a finished run. Defined in `damit_catalog/handoff.py`. Key fields:

* `mode`, `preset_id` / `preset_label` or the custom method list, `scenarios` (S-codes with pool / analyses),
  `conditional_scenarios`, `domain_cutoffs`, `methods` (resolved params + strength), `modifiers`, `label_map`,
  `apply_advisories`;
* `dam`: `dam_id` (the NID ID), `nid_id`, `is_new`, `is_sample`, name, x / y / crs, height, top of dam, normal pool, spillway, PMF peak, existing class,
  storage at top of dam, `scenario_pools` (pool elevation and storage per S-code), breach azimuth, peak outflow;
* `inputs`: `terrain`, `hydrograph_csv`, `storage_curve_csv`, `receptors_json` (paths, never copied);
* `screening`: preliminary suggestion (when receptor hydraulics exist) with driving receptors, advisories,
  flags and citations, or `not_computed`; plus the M13 triage;
* `gaps`: every step that could not complete; `catalog`: version + SHA-256;
* `target`: `damit_run:rundam` and `damit:classify`.

## Tests

```
DAMIT_QGIS_PYTHON="conda run --no-capture-output -n qgis334 python" tests/run_tests.sh
```

Pure-Python suites (catalog content against Appendix A, combination logic, preflight, chain, hand-off round
trip, engine refusal, packaging; DamIT Core settings / suite check / states / dam fields, Setup scan and hand-off,
Data sources and staged updates with a fake HTTP client, Hazard Lite records and catalog classes, PMP Atlas 14
parsing / cache / hyetograph from recorded PFDS answers) plus real-QGIS integration tests run offscreen with a
throw-away profile, `nice -n 19`, single-threaded. No test starts a model (subprocess launches are patched to
fail) and no test touches the network.

## Installation

### From packaged zips

```bash
python3 scripts/package_plugins.py dist/
```

This builds installable `.zip` files for all 9 plugins in `dist/`. Install in QGIS:
Plugins → Manage and Install Plugins → Install from ZIP. Install order: DamIT Core,
DamIT Catalog, then the rest.

### From the repository (development)

Add the repository root to your `QGIS_PLUGINPATH`:

```bash
export QGIS_PLUGINPATH=/path/to/damit
```

## Quick start: dam-to-classification walkthrough

1. **Pick a dam** — use the NID dam picker in DamIT Crest, or pass an NID ID directly.
   The state code (first two letters of the NID ID) auto-selects the jurisdiction preset.

2. **Screen** — `damit_screen:runchain` runs preflight checks (storage, height, location)
   and generates a hand-off package with the breach hydrograph and preset configuration.

3. **Run the breach model** — `damit_run:rundam` takes the hand-off package, prepares the
   run folder, and (with ENGINE=1) runs the LISFLOOD-FP solver to produce depth, velocity,
   and arrival-time rasters.

4. **Classify** — `damit:classify` reads the rasters and receptor layers (NSI structures,
   HPMS roads, FRA rail, HIFLD facilities), applies the preset's methods (M1–M13), and
   produces a suggested hazard class with a run report (Markdown, HTML, JSON) and a
   GeoPackage of receptors styled by class.

5. **Review** — the report names the driving method and receptors. The engineer of record
   and the regulating agency make the determination.

## National data sources

DamIT Data (`damit_data:download`) provides 9 per-state sources:

| Source | Data | Default |
|--------|------|---------|
| NSI | USACE National Structure Inventory (~120M structures) | Yes |
| Microsoft | US Building Footprints (outlines) | Yes |
| OSM | OpenStreetMap (Geofabrik GeoPackage) | Yes |
| USA Structures | FEMA/ORNL building outlines with occupancy | No |
| HPMS | FHWA roads (AADT, functional class, speed limit) | Yes |
| FRA Rail | FRA National Rail Network (active lines, class) | Yes |
| TIGER Counties | US Census county boundaries | No |
| NBI | FHWA National Bridge Inventory (bridges + culverts) | No |
| HIFLD | Critical facilities (hospitals, schools, fire, EMS) | No |

Additional: USGS 3DEP terrain (1m/10m DEM), NLCD land cover (Manning's n),
VERTCON vertical datum conversion (NGVD29→NAVD88), and USGS StreamStats
for ungauged basin delineation and flood frequency.
