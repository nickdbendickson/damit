# DamIT Hazard 0.10.0

A QGIS plugin (3.28 – 4.x, Qt5 and Qt6) that suggests a dam hazard class from existing flood
rasters and receptor layers. It uses the methods, modifiers and jurisdiction presets in
*US Dam Hazard Classification — Corrected Edition* (9 Nov 2026), Appendix A.

> Informational screening aid, not legal or engineering advice and not a regulatory
> determination. The output is a suggested classification; the engineer of record and the
> regulating agency make the determination. Items marked (unverified), (secondary) or (draft)
> should be confirmed before a preset is relied on.

**Requires the DamIT Catalog plugin** (`damit_catalog/`, declared as
`plugin_dependencies=DamIT Catalog`). Every preset, method, threshold, scenario, modifier and
class label comes from DamIT Catalog's Appendix A data files; DamIT Hazard ships no catalog of
its own (see *Where the thresholds come from*).

It does **not** run a breach or flood model. The rasters come from a run made elsewhere; the
scenario ID (S1–S7) records which run they are.

* Processing provider `damit`, algorithm **`damit:classify`** (shared with the other DamIT
  plugins: whichever loads first registers the provider, the others add their algorithms).
* Menu **DamIT ▸ DamIT Hazard…** opens the window.
* Based on DamSafety_Hazard (DWR_Plugins at `e12f35d`): the structure sampling
  (`sampling/fastsample.py`) and the TM-11 houses / mobile homes curves (`data/tm11_charts.json`,
  from DamSafety_Core `tm11_curves`) are copied, not re-digitized. The window widgets
  (`ui/`) are DamSafety_Core's GUI-grammar widgets.

## Modes

**Preset** – pick one of the DamIT Catalog presets (19 in catalog 2026.11.09.4: the 15 of Appendix A
plus 4 from the Nov 2026 In-Depth Summaries): FEMA 333 baseline, USBR (ACER TM-11), BIA (secondary),
NRCS (unverified), North Dakota, Nebraska, New York (draft), Virginia, Texas, Idaho, Colorado, Rhode
Island, Arizona, California, Alaska, Alabama, North Carolina, USACE (secondary), TVA. Alabama, North
Carolina, USACE and TVA have no jurisdiction-specific criteria in the sources: they run FEMA 333-style
M5 (High at 1+ life) and M13, and every run gets a `method_fallback_m13` warning. Class
labels are the jurisdiction's own. In `damit:classify` the `PRESET` list shows `ID: label`
(e.g. `ND: North Dakota (REG_05.2026)`), and `PRESET_ID` takes a preset ID or alias as text
(it wins over the list): `USBR` and `USBR_TM11` are the same preset.

**Custom** – tick methods, modifiers and scenarios by name. No jurisdiction appears in the
method list; labels are generic (Minimal, Low, Significant, High, Extremely High); each method's
source is still listed under *Citations* in the report.

In both modes the parameters (thresholds) of the chosen methods are editable JSON
(`OVERRIDES`); a key may use the classifier's name (`{"M2": {"threshold_ft": 2.5}}`) or the
catalog's (`{"M2": {"depth_ft": 2.5}}`).

## Where the thresholds come from

DamIT Catalog is the single source of truth. At run time DamIT Hazard imports `damit_catalog`
(the installed plugin, or the `damit_catalog/` folder beside `damit_hazard/` in a checkout),
which reads `DAMIT_CATALOG_DIR` if set, else its bundled `data/`. `engine/catalog.py`
translates the catalog to the classifier's configuration:

* `methods.json`, `modifiers.json`, `scenarios.json`, `labels.json`, `presets.json`: every
  threshold, count band, class label, scenario, modifier and preset bundle (parameter renames
  such as `depth_ft` → `threshold_ft` are listed in `engine/catalog.py` `RENAMES`; the M4b /
  M4c bands and the M3 / M8a / M8g class lists are read from the catalog rules).
* `hazard.json` (in DamIT Catalog): only what the Appendix A files do not express — the
  receptor-type vocabulary of Hazard's layers, which TM-11 chart applies to which receptor,
  sampling defaults (5 ft edge ring, 20 ft point disc, 10 ft line step), the M13 type →
  descriptor guesses, per-preset notes, and which catalog M3 rule sets each M3 row's datums. A
  test checks that it repeats no parameter the other files carry. The USBR M1 reading (M1 marks
  lives for M5 and returns no class itself: `class_zones: []`), New York's R2 floor presumption
  and R8 lowering-from-High, and the preset status marks are in `presets.json` /
  `modifiers.json`, so DamIT Screener applies them too (catalog 2026.11.09.3).
* `damit_hazard/data/tm11_charts.json` stays here: the digitized TM-11 curves.

Edit a copy of DamIT Catalog's `data/` and set `DAMIT_CATALOG_DIR` to change presets or
thresholds for Hazard, Screener and Runner at once; each report records the catalog version,
SHA-256 and folder. Neither the engine nor the translation contains a threshold number
(`tests/test_catalog.py` checks both).

`python3 -m damit_hazard.engine.catalog --export out.json` writes the catalog as Hazard reads
it (one JSON file), e.g. for DamIT Crest's jurisdiction index.

## How the class is formed

1. Rule results set the suggested class (the highest one wins). Advisory results are listed
   and count only when *Apply advisory results* is ticked.
2. Modifiers (R1–R10) filter receptors first (transient use, future development, domain and
   D1/D2 cutoffs, incremental masking) and adjust the result after (no evacuation credit, dams
   in series, proximity rule for new dams, re-review trigger).
3. The report names the driving receptors and the method IDs, per scenario.
4. A missing input is flagged as *not evaluated*; it never passes silently. When a layer the
   enabled methods need was not given, the suggested class is shown with `INCOMPLETE (...)` and
   the report says the class is a minimum. The USBR / ACER TM-11 list leaves railroads out.
   `damit:classify` keeps `CLASS` as the bare class word and writes `INCOMPLETE` /
   `TM11_INCOMPLETE` beside it.

## Inputs

Rasters (feet, ft/s and ft²/s, or tick *metres*): maximum depth (required), velocity, DV,
water-surface elevation, non-breach depth, arrival time. Layers: structures, roads, railroads,
critical facilities, lifelines, environmental / cultural features, routed domain. Optional
JSON: a dam record (`dam_id`, `nid_id`, `storage_acft`, `current_class`, `is_new`, `is_sample`, ...),
more runs (one per scenario), extra TM-11 charts.

**NID dams only.** The dam inventory is the USACE National Inventory of Dams (NID). A dam record
needs the dam's NID ID (two letters and digits, e.g. `ND00199`): `dam_id` should be the NID ID, or
`nid_id` carries it. damit:classify **fails** on a dam record whose `nid_id` is not an NID ID, whose
`dam_id` is a state dam-safety / dugout style id (`DWR-2801`, `DUG-130`, `UNK-…`) or a different NID
ID than its `nid_id`, or that has no NID ID at all (`SAMPLE-4031`, `DESK-014`, `NEW` are not NID IDs).
The exceptions are a new / proposed dam (`is_new` true, or `new_or_existing` = new / proposed) and a desk
sample (`is_sample` true): they run, with a warning (report flag `nid_exception`). The report lists the NID
ID under *Inputs*. Without a dam record the result is flagged `nid_none` (not tied to an NID dam). The rule
is DamIT Catalog's `handoff.nid_rule` (the same one DamIT Screener and Runner apply); `engine/core.py`
`nid_rule` only passes through to it.

**Dam record shape and where it comes from (0.2.1, 0.2.2).** `DAM_JSON` may be a flat record (as above) or the dam
folder's own `dam.json`, which nests its values under `fields`; the nested `fields` are read as they are (over
any top-level values), no hand-flattening. With `DAM_JSON` empty, damit:classify looks for a record (`engine/dam_record.py`):
the `dam.json` in the depth raster's folder or up to four folders above it (the run folder's parent is the dam
folder), else the run watcher's flat copy `~/local-ai/watch/<dam id>_<run folder>/dam_record_hazard.json` (folder
overridable with `DAMIT_WATCH_DIR`), for the run folder the raster sits in. 0.2.2: the normal raster path is
`<Dams>/<dam id>/Depth (Max).tif`, with no run folder in it, so the search also matches the watcher's real folder name
`<dam id>_run_<timestamp>/` for a folder above the raster that is the dam id (the copy's own `dam_id` must agree,
case-insensitive; the newest copy wins). A record found this way must have a dam
id; one with no usable NID ID is left out with a warning (an explicitly given file still fails, as before). The
report's *Inputs* lists the file used, marked "found automatically". Nothing is written beside it. Give `DAM_JSON`
to override.

**Inputs line and empty layers (0.2.2).** The report's *Inputs* section says what the dam record was: the file used and its
values, or "none given or found (...); only the name was given: <DAM_NAME>" (it used to print the name as a bare `{"name": ...}`).
A method that needs a layer kind (M9a rail, M11a lifelines, M8a/M8b roads) reports `no_layer` (warning) only when no receptor of that kind
was supplied. When some were supplied and sampled but none is in the scored set (every one outside the routed domain, or
dropped by the scenario, development and cutoff filters), it reports `layer_none_scored` (info) with the counts instead.

**NoData receptors (0.2.6, 0.4.3, 0.4.4, 0.4.5).** When the cell under a structure (or every cell in its footprint) is NoData and a neighbour is wet, neighbourhood sampling applies only when the depth-grid cell (larger side, converted to metres from the raster CRS units) is strictly greater than `NODATA_NEIGHBOURHOOD_MIN_CELL_M` = 20 m. The sampled depth is physical: `max(0, the highest neighbouring water surface − the receptor's own ground)` (`sampling=neighbourhood_wse`). Water surface comes from the WSE raster, or from neighbour depth plus neighbour ground. Ground comes from the run's *source* DEM / terrain (the `TERRAIN` input, or `steps.json` / `run_setup` beside the depth raster), sampled at the receptor point (`ground_source=source_dem_point`). The Runner uses bilinear ground from its interpolated model-resolution DEM (`ground_source=model_dem_bilinear`); the two can disagree on the same house (DWR-2659 house 19616: 0.13 ft in Hazard vs about 0.9 ft, Docs & QA's 50 m cell-mean estimate, not a measured Runner bilinear sample). Raw neighbour depth is never used. When no ground is available the receptor is scored dry (`sampling=centre_nodata_no_ground`, flag `nodata_no_ground_review`). A **TRUE_HOLE** (`nodata_true_hole`) is a 4-connected non-wet component that does not touch the raster border and has at most `TRUE_HOLE_MAX_CELLS` = 25 cells. 4-connectivity is used on purpose: a corner-only (diagonal) path to the border does not connect a pocket to the exterior. A larger enclosed component is not a hole: it still gets the WSE-minus-ground test, like the rim of a border-touching dry area, and is flagged `nodata_oversize_component` for review. At 20 m or finer the NoData cell is still scored dry (`sampling=centre_nodata_dry`) and flagged for review (`nodata_dry_review`), hole or edge. The report *Inputs* line records the cell size, the threshold, the cap, the connectivity and which path this run uses, plus the receptor ground, the ground source, and the highest neighbouring water surface used. A dry (finite 0) cell stays dry (`RECEPTOR_DRY_NEXT_TO_WET`). A NoData cell with no wet neighbour is left dry and is not flagged. The hole / oversize mask is cached on the Raster object (not on a plain numpy array). The true-hole helper ships inside the plugin at `damit_hazard/lib/true_hole.py` (a copy of `damit_core/lib/true_hole.py`), so Hazard imports with only damit_hazard and damit_catalog installed. The Runner ships its own copy at `damit_runner/lib/true_hole.py` and loads with only damit_runner and damit_catalog installed.

**Peak depth, peak velocity and depth × velocity (0.4.3).** Classification uses peak depth and peak velocity over the structure's wet cells, even when those peaks come from different cells (PierreD's option C, 1 Nov 2026). When they do, the receptor is flagged `dv_cells_differ`. Depth × velocity (`dv_ft2s`, `dv_source=cells`, also `dv_same_cell_ft2s`) is still the largest product of one wet cell, as merged in #111 / #114, so the DV thresholds (M3, M10b) score the same; the product of the two peaks is reported as `dv_peak_ft2s`. A DV raster, when supplied, is still used as `dv_source=raster`.


Attribute names are matched case-insensitively; the first of these per field is used
(`engine/receptors.py` has the full list):

| Field | Also read as |
|---|---|
| `type` | struct_type, bldg_type, occ_type, facility_type, lifeline_type, site_type |
| `occtype` (0.4.0) | the NSI occupancy type (RES1-1SWB, COM4, AGR1 ...); kept in the output, only suggests a type |
| `habitable`, `is_911` (0.4.0; official schema 0.4.2) | Crest's habitable flag; `is_911` / `nd911` / `address_point_911`, `source` = nd911 or official `SOURCE` such as `SARGENT COUNTY 911` / NDGISHUB, `placed` / `Placement` = 911 address point or official `Structure`, or a `nguid` / `Site_NGUID` mark an ND 911 address point |
| `bid`, `fd_id`, `usastrucid`, `Site_NGUID` / `nguid`, `crest_id`, `source_ref`, `structure_id` (0.4.0 / 0.4.2) | the first one found is the structure's key (`struct_key`) for the review |
| `occupants` | people, persons, par, pop, population |
| `floor_elev` / `floor_height_ft` | ffe, first_floor_elev / ffh, found_ht |
| `ground_elev`, `foundation_elev` | lag, grade_elev / found_elev |
| `future`, `nights_per_year`, `descriptor` | proposed / nights / m13 |
| `road_class`, `aadt`, `lanes`, `func_class` | rd_class / adt, traffic / num_lanes / fclass |
| `sole_access`, `isolates_homes`, `crossings_failed`, `washout` | |
| `active`, `trains_per_day`, `passenger`, `freight_class`, `line_category`, `main_line`, `hazmat_yard`, `strategic` | |
| `impact`, `units_served`, `outage_days`, `major_population`, `ww_class`, `own_supply` | |
| `mitigation`, `substantial`, `anadromous`, `agency_identified`, `unique`, `permanent` | |

### Trains per day when the rail layer has none (0.9.0)

NARN and similar rail layers have no trains-per-day field, so M9a's High test (10+ freight trains a day, or a
passenger line) cannot be confirmed from the layer alone. DamIT Hazard ships one default lookup row,
`damit_hazard/data/rail_trains_lookup.csv`:

```
field,value,trains_per_day,source,ruling
RROWNER1&SUBDIV,BNSF&KO,15,"DamSafety value, PierreD ruling 2026-11-10",2026-11-10
```

NARN names the line by `RROWNER1` (owner) and `SUBDIV` (subdivision), the fields DamSafety Hazard Lite reads; both
must match. On DWR-2801 this gives the BNSF KO line 15 trains a day and M9a High, as DamSafety scored it. The row
carries a ruling, so it is reported as INFO `trains_lookup_ruled`, not as needing a ruling.

Give your own CSV with `RAIL_TRAINS_LOOKUP` (columns `field, value, trains_per_day, source`, optional `ruling`;
`field` / `value` may join several conditions with `&`). An explicit lookup **replaces** the default. A rail line
whose own `trains_per_day` is empty takes the first matching row. Rows without a ruling are flagged `trains_lookup`
("needs PierreD's ruling"); lines no row matches keep the `trains_unknown` warning and stay Medium. DamIT Crest passes
the file from the dam's `railTrainsLookup` or the `DAMIT_RAIL_TRAINS_LOOKUP` environment variable.

## Outputs

In the output folder: `damit_hazard_report.md`, `.html`, `.json` (suggested class, driving
receptors and methods, advisory results, per-scenario results, flags, inputs with dates and
sizes, citations, incomplete-layer lists, judgment notes, comparison with the last run),
`QA/damit_hazard_last_run.json` (bare class word plus the incomplete lists) and
`damit_hazard_receptors.gpkg` (one layer per input layer; fields `rid`,
`src_fid`, `kind`, `type`, `class`, `label`, `adv_class`, `methods`, `depth_ft`, `vel_fps`,
`dv_ft2s`, `rise_ft`, `flags`, `sampling`; 0.4.0 adds `occtype`, `suggested_type`, `struct_key`, `is_911`, `reviewed_habitable`, `habitable_status`, `habitable_basis` and the `usa_*` check fields), styled by class.

A second classify into the same output folder compares the last-run snapshot: a changed
"not evaluated" list is DIFFERENT even when the class words match. Older snapshots without
the list are not compared on layers. DamIT Hazard has no ensemble tool;
`engine/history.reference_compare` is the same check a reference run uses.

### Evaluation cache (0.5.0)

`damit:classify` also writes `QA/_evaluation_cache.bin` in the output folder: the sampled receptors
from this run, so the next QGIS session can skip raster sampling when the rasters, receptor layers
and sampling settings and this plugin version still match and the file is under 7 days old.
Habitability reviews, the habitable rule, the USA Structures check and the rail-trains lookup are
applied again after a cache hit. Dates in the state are stored as ISO text. A miss or a cache that
cannot be kept (an unsupported object, a state over 1 GiB unpacked) never fails the run; classify
just samples again. There is no `offline_pack` setting.

### Depth-velocity chart of the habitable structures (0.3.0, rule changed in 0.4.0)

Every classify run also writes `damit_hazard_dv_habitable.png` and `damit_hazard_dv_habitable.csv` (the
plotted points) and `damit_hazard_dv_habitable_unverified.csv` (the worklist, below) in the output folder; the
Markdown report links the chart and the HTML report embeds it.
(`EXTRA_RUNS`: one set per run, `damit_hazard_dv_habitable_run<N>_<scenario>`.)

* **What is plotted:** one point per wet *habitable* structure (structures only, not facilities): its peak depth
  against its peak velocity over its wet cells (the two peaks are read independently), on the ND REG_05.2026
  Fig. 5.1 house chart, with a 0-4 ft/s, 0-3.5 ft zoom panel, and on the Fig. 5.2 mobile-home chart only when
  there is a mobile home. The ID is written beside each point in the high and judgment zones. The title gives the
  dam ID and name, the source, the run date, the counts in high, MEDIUM (the judgment zone) and low, and how many
  points are 911 address points and how many were reviewed. With no wet habitable structure the chart is still
  written, with an empty-state note.
* **Which structures (0.4.0):** only an **ND 911 address point** (blue circle), or a structure an **engineer
  reviewed habitable** in Hazard (orange diamond). A 911 point is left out only if the layer marks it
  `habitable` = false (Crest's flag can only remove a point) or gives a type that is not habitable (`farm_unoccupied`,
  `storage` ...), or the engineer reviewed it not habitable. **Every other wet structure is "unverified" (counted, not
  plotted):** a type, an occupancy, an NSI `occtype`, a USA Structures footprint and Crest's `habitable` flag never make
  a non-911 structure habitable on their own. A note on the chart gives the count of wet unverified structures, and the CSV
  `damit_hazard_dv_habitable_unverified.csv` lists each one (key, occtype, the type NSI suggests, the USA Structures
  check, zone, depth, velocity) for review. (0.3.0 charted every structure with a habitable type or no type at all;
  that rule is gone from the chart. It is still the rule M6 and the class use by default, see *Habitability*.)
* **Source in the title:** *Runner* for a model run's `Depth (Max).tif`, *Screener* for a `Screening Depth (Max).tif`,
  otherwise *Imported raster: <the depth raster's file name>* (a DSS-WISE or other raster given as `DEPTH` and
  `VELOCITY`, with `METRES` for SI rasters). `SOURCE_LABEL` sets the name (e.g. `DSS-WISE`). The chart needs the
  velocity raster; without one it is skipped with a warning.
* matplotlib (Agg backend) draws the PNG. If it is missing, the PNG is skipped with a warning and the CSV is still
  written; a chart problem never fails the classification.
* DamIT Screener writes the same chart for its screening flood into the dam folder (`damit_screener_dv_habitable.*`),
  from its point sample at each structure, with the same rule (Crest hands over `source` = nd911 for its 911 points).

### Official ND E911 address points (0.4.2)

`damit:classify` has an optional `ADDRESS_POINTS` input for the official ND GIS Hub / NENA site-address layer (`NDGISHUB_address_points`, field `Site_NGUID`). When that input is empty, the official layer is read from the **configured offline pack** (`ND_DAM_HAZARD_OFFLINE_PACK`, `NDSUITE_PACK` / `NDSUITE_DATA`, the QGIS `ndsuite/pack_path` setting, or `~/.ndsuite`). The log names the source used. No path is hard-coded; a missing pack does not fail the run; the pack is never written.

Those points count as ND 911 address points under the same rule as DWR `ndhazard:classify` 2.25.6 (official `SOURCE` values such as `SARGENT COUNTY 911`, `Placement` `Structure`, and `Site_NGUID`). **The habitability rule used for M6 and the class is unchanged:** the 911 / reviewed rule stays opt-in (`HABITABLE_RULE`).

**An E911 point at a structure already in another layer tags it (0.4.2 review fix, damit #113).** An official address point that falls on a building another structure layer already holds is not counted as a second (presumed-home) structure: it marks that structure as its 911 point. It is matched within 30 ft when `Placement` is `Structure`, and within 100 ft when the point is placed at the driveway, parcel or property access (`ADDRESS_MERGE_FT` / `ADDRESS_SNAP_FT` in `algorithms/classify.py`, the same values as DWR Hazard's `STRUCTURE_MERGE_DIST_FT` / `ADDRESS_SNAP_FT`). Only the points that match no structure become structures of their own; the log says how many of each. A `SOURCE` that only ends in the digits 911 (a street number, "PO BOX 1911") is not a 911 source; it has to end in the word 911 ("SARGENT COUNTY 911").

### Address points anywhere in the US (0.6.0)

Outside North Dakota (no `NDGISHUB_address_points` layer in the pack) and with `ADDRESS_POINTS` empty, `damit:classify` looks address points up online for the depth raster's extent (`engine/address_points.py`, parameter `ONLINE_ADDRESS_POINTS`, on by default; `DAMIT_OFFLINE=1` or `DAMIT_ADDRESS_POINTS_OFFLINE=1` turns it off):

1. a layer you set for the dam's state: DamIT setting `address_points_by_state` (Suite settings > Layers), e.g. `{"PA": "https://.../FeatureServer/0"}` or `{"MN": "/data/mn_address_points.gpkg"}`;
2. a built-in state layer where the dam's county is not in the NAD (today only the Nebraska PSC NG911 layer);
3. the USDOT **National Address Database** (NAD) ArcGIS layer (~97 million points, compiled 2026-09-30).

The NAD **County Participation Status** layer is read for the dam's county and written to the report (`address_points` in the JSON). Where the NAD has no data for the county, an empty answer is flagged `address_points_no_coverage`: missing data, not "no homes". NAD points count like ND E911 points; `Addr_Type` fills `type` when it says Residential / Commercial / Industrial / Educational / Government, and unit / suite addresses on one spot are one structure (`address_units`). Which states the NAD covers and each state's own layer: [docs/ADDRESS_POINTS_BY_STATE.md](../docs/ADDRESS_POINTS_BY_STATE.md).

### Receptors needing review (0.7.0)

When USA Structures footprints are given (`USA_STRUCTURES`; DamIT Desk fetches them for the depth raster's area), `damit:classify` lists the structures whose answer rests on something an engineer should look at (`engine/review_needed.py`):

| Code | When |
|---|---|
| `footprint_offset` | The structure point is not on a building footprint, a footprint lies within 30 m, and the depth sampled on that footprint differs from the point's (wet on one and dry on the other, or by 1 ft or more). DWR-8278: a 14.7 m offset between the point and the building flipped the dam from Low to High. |
| `footprint_offset_class` | The same, and scoring those structures on their footprints instead changes the class (`footprint_class` in the report). |
| `address_no_footprint` | A wet official address point (911 / NAD) with no building footprint within the USA Structures tolerance: a vacated lot, a pad or a mailbox (Absaraka, 519 and 535 8th St N). |
| `occupancy_unrecorded` | A wet mobile home / campground with no occupancy recorded: a vacated pad or a seasonal site may not count. |

The list is the report section *Receptors needing review* (JSON `needs_review`, `needs_review_summary`, `footprint_class`), the warning flag `receptors_need_review`, and the receptors GeoPackage fields `needs_review`, `footprint_offset_m`, `footprint_depth_ft`, `occupancy` and `vintage`. It is advisory: the class does not change. The engineer rules with `damit:reviewhabitable`: habitable yes / no, and now also **occupancy** (overnight, regular, daytime, regular_daytime, occasional, unoccupied, vacant) and **vintage** (year built or era). An occupancy alone decides the ruling (occasional / unoccupied / vacant: not habitable, under the legacy rule too); a ruled structure leaves the list on the next run.

### Habitability: 911 address points, NSI, USA Structures and the engineer's review (0.4.0)

* **The engineer's review.** `damit:reviewhabitable` (Processing Toolbox, *DamIT Hazard*) saves `reviewed_habitable`
  = true / false for structure keys (type them, or give the worklist CSV edited to the rows you reviewed; the key is the
  `struct_key` column), with the reviewer's name and a note. It writes `habitable_review.json` (schema
  `damit-habitable-review-v1`, with a history of changes) in the dam folder. classify finds that file beside the depth
  raster or up to two folders above it (or `HABITABLE_REVIEW` names it) and only reads it; the chart, the Screener and
  classify never create or change it. A review wins over everything, also over a 911 point. There is no review
  window yet: the worklist CSV plus this tool is the whole mechanism. Names follow DamSafety Hazard's: `reviewed_habitable`,
  and the status words yes / unverified / no (`habitable_status`, with `habitable_basis` = `911_address`,
  `reviewed_habitable`, `reviewed_not_habitable`, `911_not_habitable`, `unreviewed_not_911`). I could not find the
  parallel DWR_Plugins change to compare against, so these names come from the request, not from that code.
* **NSI `occtype`** is read and recorded (`occtype`) and only **suggests** a type (`suggested_type`, never `type`):
  RES1, RES3x = home; RES2 = mobile_home; RES4 = commercial; RES5 = institution; RES6 = nursing_home; COM1-5, 7-9 =
  commercial; COM6 = hospital; COM10 = storage (not habitable); IND* = industrial; AGR* = farm_unoccupied (not
  habitable); REL*, GOV* = institution; EDU1 = school, EDU2 = institution. Suffixes (`RES1-1SWB`) and case are
  ignored; EDU3, RES7 and anything else are unmapped (counted in the report). The suggestion tells the engineer what NSI
  thinks and which chart panel a reviewed structure will use (an NSI RES2 goes to the mobile-home panel once reviewed).
* **USA Structures check** (optional input `USA_STRUCTURES`, a polygon layer of the FEMA / ORNL building footprints, e.g.
  the `usa_structures` folder DamIT Data downloads from a pasted link; `USA_TOLERANCE_M`, default 12 m): each structure is
  `inside` a footprint, `near` one (the point is within the tolerance), or `none`. The footprint's `OCC_CLS` and `PRIM_OCC`
  are recorded and `OCC_CLS` is compared with the NSI class (RES expects residential or commercial, COM commercial or
  assembly, IND industrial, AGR agriculture, REL assembly or religion, GOV government or assembly, EDU education or assembly;
  "Unclassified" is not compared): `usa_occ_check` = agree / differs / no_class. An NSI structure with no footprint is a
  possible phantom. All of it is advisory, in the receptor layer, the worklist and the report; nothing makes a structure
  habitable but a 911 point or the review. No layer given = no check, said in the report. (Those expected classes are
  a lenient reading of the USA Structures schema, not an official crosswalk.)
* **Classification is not changed by default.** M6 and the suggested class keep the 0.3.0 rule (a type in
  `habitable_types` or a habitable occupancy; no type = presumed a home, flagged `type_unknown`). The input
  `HABITABLE_RULE` ("Only ND 911 address points and structures an engineer reviewed habitable") applies the 911 / review
  rule to M6 and the class instead. Whichever is chosen, the report has a *Habitability* section: the wet structures
  counted under both rules, how many they disagree on, and when they disagree, what M6 and the class would be under the
  other rule (flag `habitable_rule_differs`, a warning). It is the engineer's / PierreD's call which rule the class of record
  follows; this version only reports the difference.

File-path inputs through `processing.run` or the Processing Toolbox leave nothing beside the
input rasters. Classify checks its parameters and runs with GDAL PAM off
(`GDAL_PAM_ENABLED=NO`, the previous value restored afterwards), so that path does not write
`<raster>.aux.xml` next to the files. Limits remain:

* The DamIT Hazard window always passes layers already loaded in the project, and the Toolbox
  does the same when inputs are picked from the project-layer dropdown. QGIS writes the same
  `.tif.aux.xml` files just from loading and removing those layers, with no classify at all;
  this plugin cannot stop that.
* A bare `qgis_process run damit:classify` still writes the sidecars, because `qgis_process` opens
  the rasters outside the algorithm's own steps. Set `GDAL_PAM_ENABLED=NO` in its environment.
  DamIT Crest already does this on its classify call (`qgis_run.classify_env`).

## Only partly evaluable

* **M1 TM-11 charts:** houses and mobile homes are digitized; passenger vehicles, adults and
  children (Figs 4–6) are not. Receptors of those types are flagged; supply curves with
  *Extra TM-11 charts*. Judgment-zone hits are flagged; R7 promotes them only if configured.
* **M12d** (intangible losses identified by a resource agency): flag only, no class.
* **M11c** "several weeks" outage has no number in the source (`high_outage_days` is null):
  flagged.
* **M13** descriptors: an explicit `descriptor` attribute is a rule result; a descriptor
  guessed from the receptor type is advisory and flagged.
* **M6** Colorado / Idaho variants need floor or foundation attributes; without them the
  receptor is flagged.
* **M8f** isolation needs `isolates_homes` / `crossings_failed` attributes; no network
  analysis is done.
* Draft, secondary or unverified items follow DamIT Catalog's fields: preset `status` in
  `presets.json` (NRCS unverified, New York draft) and per-method marks (BIA M5 secondary). Those
  presets are marked beside their names. Methods are as documented, with no method-level draft marks.
* **M3 institutions:** Significant / Low is split at the foundation ground line, and High
  (2 ft or DV 15) is tested at the lowest occupied floor. The datums come from DamIT Catalog's M3
  rules. M10b uses the same datums.

## Tests

    python3 damit_hazard/tests/run_tests.py            # engine, DamIT Catalog bridge, TM-11, incomplete / judgment (no QGIS)
    QT_QPA_PLATFORM=offscreen <QGIS python> damit_hazard/tests/run_tests.py
                                                        # + sampling (GDAL) and damit:classify

Set `DWR_PLUGINS_ROOT` to a DWR_Plugins checkout to also check the TM-11 curves and the
sampling code against DamSafety_Core / DamSafety_Hazard. The runner works with or without
pytest.
