# Changelog

## 2026-12-30 (license of the engine core)

- **The shared engine core is proprietary.** The files in `scripts/core-manifest.json` are no longer under the PolyForm
  Noncommercial License: `ENGINE_CORE_LICENSE.txt` holds their terms (all rights reserved), the same as DamIT Desk's. The
  rest of the app stays PolyForm. Copies published before this keep the terms they came with. No engine file changes.

## 2026-12-25 (engine 2026.12.25: bends in the routed flood, empty receptor lists)

- **The routed flood follows a valley round its bends (fix).** Distance down the traced channel was the farthest point
  reached along the dam's bearing, which stands still where the valley runs sideways or doubles back. No sections were
  cut there, almost no water was laid down, and the flood reached the ground below the bend early. It is now the length
  of the channel itself, with the terrain grid's stair-steps averaged out (`outline.ts` `channelDistances`). Section
  spacing, routing, arrival times and the footprint follow from it, and so do the channel length and pit distances the
  desk quotes.
- **What moves.** Dams on bending valleys: a longer channel, water in the sideways reaches, later arrival, a lower
  outflow peak, and more or other 911 points inside the footprint. ND00199 on its 30 m test terrain: channel 11.1 to
  14.6 km, 5,893 to 6,289 ac flooded, outflow 19,789 to 18,607 cfs. A straight valley stays within 0.2 ft and 0.05 hr.
  The bathtub outline's extent and depths do not change. A batch line is re-aimed 4 km down the channel itself.
- **An empty receptor list is no longer a clean Low (fix).** With no structure, road or railroad on the list the Screen
  step is held at "Review (no structures or roads listed)", also after a finished 911 lookup and for an imported run.
  The desk has no control to add a road by hand, so the Screen step stays open for such a dam; the QGIS classification
  looks roads and rail up itself.
- **Low and Medium say when roads were not checked.** A list with structures but no road or railroad keeps its class, and
  the reasons now say roads and railroads were not checked and could raise it.
- **A dam with an empty receptor list is no longer triaged "Clearly trivial".** The desk does not look up roads or railroads, so
  with no structure on the list nothing was screened: the triage reads "Uncertain: run it" and says so, also under an
  imported run. A dam with receptors that stay dry can still be trivial. Expect many more rural dams under Uncertain in
  the batch screen. A batch row whose 911 lookup failed gives that reason first. Tests: `triage.test.ts`, `batch.test.ts`.
- **Saved terrain layers ask to be rebuilt** (the engine version is part of their fingerprint). The accuracy envelope
  has not been re-scored for this change (`docs/accuracy-envelope.md`).

## 2026-12-13 (rail trains per day default)

- **Rail trains per day.** DamIT Hazard 0.9.0 ships a default lookup (BNSF KO subdivision = 15 trains a day, PierreD's
  ruling 2026-11-10), used when the dam has no `railTrainsLookup` and `DAMIT_RAIL_TRAINS_LOOKUP` is empty. A lookup you
  give replaces it. The desk's rail log line and `docs/HANDOFF.md` say so; nothing else in the desk changes.

## 2026-12-07 (CRS and units review)

- **NGVD29 to NAVD88 shift outside North Dakota (fix).** The desktop server's `/api/vertcon` asked pyproj to transform
  `EPSG:5102` to `EPSG:5103`, which are datum codes, not coordinate systems, so every call failed: a dam in North
  Dakota fell back to the bundled ND grid and a dam anywhere else got no shift. The server now reads NOAA's VERTCON
  grid for the lower 48 states (`damit_runner/compat/vertcon_conus.bin`, shipped with the app) without pyproj. North
  Dakota values do not change.
- **Results import: every lower-48 UTM zone.** The import knew UTM 13N, 14N and CONUS Albers only, and read a grid
  with no CRS of its own as UTM 14N. It now knows zones 10 to 19 (WGS 84 and NAD83) and reads such a grid in the UTM
  zone of the run's dam; with no dam record it is UTM 14N as before.

## 2026-11-30 (receptors needing review)

- **USA Structures footprints for Classify.** The desk looks up FEMA / ORNL USA Structures building footprints for the
  depth raster's area (the DamIT data folder's `usa_structures.geojson` or the state's File Geodatabase, else the public
  FeatureServer) and hands them to `damit:classify` as `USA_STRUCTURES`. They are advisory: a failed lookup never marks
  the class incomplete (`real_receptors.ADVISORY_LAYERS`).
- **Receptors needing review** (DamIT Hazard 0.7.0) come back with the class: structure points off their building
  footprint where the depth differs, wet address points with no footprint, wet mobile homes with no occupancy. The
  Report lists them under the class with the class the footprints would give, and the class badge counts them.

## 2026-11-23 (0.1.6: refresh from DamIT Desk)

- **This folder is refreshed from [DamIT Desk 0.1.6](https://github.com/nickdbendickson/damit-desk) (`a0e588b`).**
  Packaging for the damit monorepo is unchanged: `desktop/damit_crest.ico`, `desktop/damit_crest.spec` (the packaged
  app is still named DamIT Crest), `desktop/build_mac.sh` and the `python3 run.py` install path. The live desktop app
  remains damit-desk; this is a kept-in-place snapshot.
- **US and North Dakota profiles** (Desk 0.1.4 / #12), including ND inventory, values and hand-off, and the ND
  profile reading `ndhazard:classify` receptor layers (Desk #14).
- **Absaraka desk-test fixes** (Desk #8 / #9): local-DEM terrain labels on the Flood panel, legend, map credit and
  inspector (`outline.ts`: `terrainInfo`, `stampTerrain`, `layerLabel`); real classify receptors; hand-off auto-fill;
  a needs-ruling flag; map attribution follows a re-stamped terrain layer.
- **Classify sends real structures, roads and rail** in the flood area (data folder, else NSI / HPMS / national rail).
  An unchecked layer makes the class incomplete. Rail is High only with a trains-per-day CSV.
- **Other Desk 0.1.5–0.1.6 work included:** height-multiple width is not handed off as NRCS TR-60 (Desk #11);
  cancel and time limits on plugin jobs; browser file I/O for Linux; per-profile launchers stay in the damit-desk
  repo (their tests are skipped here); desk lint cleanup (Desk #15).
- **Engine sync:** `outline.ts` now matches Desk, so it is temporarily listed as `pending` in
  `scripts/engine-sync-allow.json` until the paired DWR_Plugins `dwr_crest/outline.ts` update is on main. The other
  engine files still match `dwr_crest` (allow-listed `engine.ts` / `warnings.ts` wording aside).
- The committed desktop web bundle is rebuilt from this tree (`npm run build:desktop`).

## 2026-11-22 (desk TR-60 is not handed off as NRCS TR-60)

- **The desk's "TR-60 width" is now "Height-multiple width (2H piping, 3H overtopping; screening)", and the flood-model
  hand-off refuses it.** It was always a screening opening from the dam height; the Runner's TR-60 is the NRCS
  1,100·Br^1.35 peak, so a hand-off ran a different breach without saying so (Absaraka audit: at 110 ft and 5,000 ac-ft,
  388,588 cfs against the desk's 91,317). The run button now stops with a message naming the difference; choose
  Froehlich 2008 or MacDonald for the model run. A shared default of NRCS TR-60 starts new records on Froehlich (2008)
  with a note, instead of on the desk's width. Desk results are unchanged.

## 2026-11-22 (0.1.3: NSI structures for dams outside North Dakota)

- **A dam picked from the NID outside North Dakota now gets its structures from the USACE National Structure
  Inventory (NSI), the way ND dams get their 911 address points.** Before, the NID picker already marked those dams
  `receptorSource: "nsi"`, but nothing read it, so the desk ranked no structures outside ND unless you added your own.
  New `src/lib/crest/nsi.ts`: one on-request query of the public NSI API (`nsi.sec.usace.army.mil/nsiapi/structures`)
  for the strip's padded box, saved with the dam (the same cache as the 911 points, so the list, map, "Add for
  review", the pads and the exports work unchanged and offline afterwards). Each structure is listed as its occupancy,
  building type, stories and the NSI's day / night population ("about 2 people at night, 2 by day"), with its NSI id.
  The NSI holds no address or name. The 911 panel takes NSI wording for an NSI dam; ND dams are unchanged. The
  connect-src of the Content-Security-Policy names the NSI host; the desktop bundle is rebuilt. Tests: `nsi.test.ts`.
  Screen numbers are unchanged until structures are added for review, as with the 911 points.

## 2026-11-21 (default Manning's n 0.05)

- **Default floodplain Manning's n is 0.05 (was 0.06). This changes results for records without their own n.**
  damit_crest follows the suite: DamIT Core 0.3.3 (#160) moved the shared `manning_n` to 0.05, and DamIT Desk
  (damit-desk #8) and ND Crest (DWR_Plugins #460) moved with it. `SUITE_VALUES.manning_n` (the copy of the shared
  defaults file) and the built-in floodplain n (`DEFAULT_ROUGHNESS.nFloodplain`, `routing.ts`) are now 0.05.
  A record that sets its own n is unchanged. A record left on the default gets a different routed flood and needs
  its terrain layer built again. The LISFLOOD export writes `fpfric 0.0500`. The channel n stays 0.035.
  The engine files match ND Crest's again, so `scripts/engine-sync-allow.json` needs no entry for it.
