# damit_ai: local AI (Ollama) for the dam suite

Two local assistants that run on your computer (macOS, Linux or Windows) through
[Ollama](https://ollama.com). Nothing is sent off the machine. **New to them? Open the
`START-HERE-<platform>.txt` for your computer:** one page with the install, the first commands to
try, and what to do when something is not right. They are kept apart: separate Ollama models, separate databases, separate commands.

> **Renamed 2026-11-13.** The code-triage AI was `pierre` (and `lumo` before that) and is now
> **Heim**; the literature AI was `damresearch` and is now **Vor**. Re-running either installer
> carries an existing install over: `~/DamResearch` is moved to `~/Vor`, `research.db` becomes
> `vor.db`, and Heim's RAG collection is renamed in place so nothing is re-embedded. `damchain
> research ...` still works as an alias for `damchain vor ...`. The conda environments are the one
> thing that is rebuilt rather than renamed (`ndpierre` -> `ndheim`, `ndresearch` -> `ndvor`); the
> packages are bundled, so nothing is downloaded, and the old environments can be deleted.

| Folder | Assistant | What it does | Ollama model | Data |
|---|---|---|---|---|
| [`heim/`](heim/) | **Heim**, code triage | Audits plugin code (static pass + model pass), runs the plugin test suites, drives the plugin chain headless (`damchain`), explains failed runs | `heim` | `~/local-ai/knowledge.db` |
| [`vor/`](vor/) | **Vor**, literature | Answers questions from your library of dam-safety / dam-design / flood-hazard publications, citing document and page; deep-research briefs with every quote checked against its page | `vor` | `~/Vor/vor.db` |

> **Both are assistants, not engineers.** A local model misreads code and papers often enough that
> every Heim finding must be confirmed against the live code with a failing test, and
> every Vor statement checked against the cited page of the source, before anything is
> changed or relied on in a dam-safety decision.

They are command-line tools (Ollama, Python, and conda or a venv). The steps below are the Mac
ones (zsh); Linux and Windows have one installer each (next note). They are not QGIS plugins and
are not part of any plugin zip.

> **Linux and Windows:** one installer per platform sets up **both** assistants —
> [`install-local-ai-linux.sh`](install-local-ai-linux.sh) (openSUSE/Linux) and
> [`install-local-ai-windows.ps1`](install-local-ai-windows.ps1) (Windows 10/11). Same models,
> paths, personas and no-download-then-run policy as the Mac steps below. See
> [`INSTALL-cross-platform.md`](INSTALL-cross-platform.md).

## Install

1. **Heim (installs Ollama too):**
   ```zsh
   cd damit_ai/heim
   zsh setup-local-heim.sh                     # --small for a 16 GB Mac, --model TAG for any model
   source ~/.zshrc
   ```
   Commands: `heim-start` (Ollama server, in its own tab), `heim "question"`, `heim-chat` (a conversation; every
   question is looked up in the indexed documents first, `--bare` for the model on its own), `heim-add <file>`, `heim-doctor` (is Heim reading what you think it is; `heim doctor`, `heim add` and `heim chat` are the same three as words), `heim-index`, `heim-query`,
   `heim-audit`, `heim-digest`, `heim-watch`, `heim runs ...` (= `heim-runs`, run results, below), `damchain ...` (the watcher's small model: `--watch-model TAG`, default `qwen3:4b`).

   **Run results (`heim runs`):** Heim can answer questions about finished breach runs with the
   runs' own numbers. `heim runs add ~/DamSafety/Dams` (or one dam folder, or a run folder dragged
   into `heim-chat`, or `heim add <run folder>`) reads every run below it into
   `~/local-ai/runs.db`: the run report (peak breach flow, time to peak, breach width and formation
   time, starting WSE, storage, flooded acres, max depth / velocity, latest arrival, and every other
   number of the report), the breach hydrograph, the Runner's receptors, and Hazard's tables
   (habitable structures, roads, rail, facilities: depth, velocity and first arrival at each).
   Then `show` gives a dam's breach, flood and hazard numbers; `at` the depth, velocity and arrival
   at a structure, road or address (part of the name or address, or its id), or at a point
   (`lat,lon`, read from the result rasters with GDAL; the QGIS environment's Python is used when
   Heim's has no GDAL); `hydrograph` the peak and time to peak. A plain `heim` question that names
   a dam that has been read in, and asks for a result, goes to the tables too:
   ```zsh
   heim runs list
   heim runs show DWR-2801
   heim runs at 2801 "4512 Main St"
   heim runs at 2801 46.975,-97.38
   heim runs hydrograph 2801
   heim runs ask "how deep is the water at County Road 26 for 2801?"
   heim "what was the peak discharge for DWR-2801?"
   ```
   A question is not answered from passages: Heim writes one read-only SELECT, the code runs it and
   prints the rows (those are the answer), Heim phrases a sentence from the rows, and the code
   flags any number in that sentence that is not in the rows. `heim runs sql "SELECT ..."` runs your
   own query; `heim runs schema` lists the tables. Nothing is written into the run folders. Read a
   run again after re-running it or re-classifying (the newer read replaces the old one); `show`
   says when Hazard's outputs are older than the run.

   **Repo audit:** `damchain audit --repo ~/path/to/DWR_Plugins` writes one report to
   `~/local-ai/reports/audit_<repo>_<time>.md` (and `.json`). It checks:
   1. release and packaging: runs the repo's own `tools/ci_checks.py`, every plugin's metadata
      and its DamSafety Core dependency, release/install lists that leave a plugin out, and with
      `--zips FOLDER` the built zips (one top folder, versions match the checkout);
   2. security: built-in patterns (TLS checks off, curl into a shell, sudo, unpickling, eval,
      tar extract, plain FTP, hard-coded secrets) plus bandit and ruff when they are installed
      (never installed by the audit);
   3. network: every host the code names, written to `hosts_<repo>.txt` for IT; with
      `--allow-hosts FILE` any host not in the file is flagged;
   4. `--heim`: the local model reviews the diff against `origin/main`. Its findings are marked
      UNVERIFIED (triage only; confirm each with a failing test);
   5. golden runs: `damchain audit --golden-record --results ~/DamSafety/Dams --ids DWR-2801,DWR-4031`
      saves those dams' run_report.json numbers as a baseline, and after a plugin update rerun the
      dams and use `--golden` instead. Peak flow, flooded acres, depth, velocity, storage and arrival
      time must stay within tolerance, and LISFLOOD-FP volume error must stay at 1 % or under.
   Any HIGH finding gives exit code 1, so the audit can gate a merge. `--only release,security`
   runs a subset.

   **Upgrading from a Heim installed before 2026-11-22:** run `heim-index --compact` once. It converts
   the stored vectors to a compact format (a 124,000-passage index loads in about a second instead of
   half a minute) and builds the exact-word index, without re-embedding anything. `heim-doctor` says
   when it is needed.

   **One page:** `ai` opens a page in your browser, served from this Mac only (127.0.0.1, with a
   key in the address), with one ask box (run results, Heim or Vor's library; Vor's citations open the
   PDF at the cited page), the run results (show, compare, depth at a place, the hydrograph as a
   chart), adding a file or run folder, and `ai-doctor`. It runs the same commands as the terminal.

   **Scores over time:** `ai-score` runs Heim's answer test (26 questions) and Vor's (24, five of them
   read from tables), adds both scores to `~/local-ai/reports/score-history.jsonl`, and rewrites
   `SCORE-HISTORY.md` next to it: one table per assistant and model, and which questions started or
   stopped passing since the run before. `ai-score --history` shows it without running anything.

   **Vor reads tables (vor 1.4.0; 1.4.1 reads a report the question names first):** a PDF table is now also kept as one table passage (its caption
   and header row on every piece), so "what n for a cobble bed?" finds the row instead of a column of
   numbers torn from it. New documents get this when added. For a library added before, run
   `vor tables` once; `vor doctor` says when it is needed. It re-reads only the PDFs, not the text.

   **Short list:** `heim help` prints the commands most people use. `ai-doctor` runs Heim's and
   Vor's checks together and ends with one OK / WATCH / PROBLEM line for each. Ollama is started in
   the background when a command needs it and it is not running (`HEIM_NO_AUTOSTART=1` turns that
   off); `heim-start` still works. `heim runs compare 2801` puts a dam's runs side by side (engine
   against engine): a run written over the same report file no longer replaces the earlier one.

   Run the first command after the `source` line, not in the same paste: zsh reads a whole pasted
   block before running any of it, so a new command pasted along with `source ~/.zshrc` is
   `command not found` although the install is fine. A new Terminal tab does the same job.

2. **Vor (needs Ollama from step 1, or the Ollama app):**
   ```zsh
   cd damit_ai/vor
   zsh setup-vor.zsh                  # --ocr for scanned PDFs, --big / --small / --model TAG
   source ~/.zshrc
   ```
   Then drop PDFs in `~/Vor/library`, or fetch the public ASDSO / FEMA reference set
   (about 49 PDFs) with `python3 fetch_asdso.py` and the 183 catalog sources (hazard, design, breach, hydrology and more)
   with `python3 fetch_asdso.py --catalog`, and run `vor ingest`. After that:
   `vor search | ask | research | chat ...`, also available as `damchain vor ...`.
   **Just the library, no pipeline:** `zsh vor/download-library.zsh` downloads the catalog
   and ASDSO files only (no install, ingest, OCR or eval) and writes `library-urls.txt` — a
   plain-text list of every source and its web address; `python3 fetch_asdso.py --urls FILE`
   writes that list alone, offline, downloading nothing.
   **First run, in one command:** `zsh first-run.zsh` installs Vor if needed, downloads
   both reference sets, indexes them, scores two models on 16 questions with known answers
   (`eval_vor.py`), and packs the results into `~/Desktop/vor-first-run.zip`.
   Full guide, model and memory trade-offs: [`vor/INSTALL.md`](vor/INSTALL.md).
   Starter reading list: [`vor/READING-LIST.md`](vor/READING-LIST.md).

## Run watcher: Heim reviews a DamIT run

Heim can watch a DamIT Runner run, but the review does not depend on the model. Two parts:

1. **`run_digest.py`, deterministic, no AI.** After each Runner pass it reads what the Runner already wrote (the
   per-pass record in `run_report.json`, the per-pass results, the dam folder, the Hazard report) and checks: `.mass`
   volume balance and NaNs; per-pass edge outflow % and edge depths; sim-time progress and stalls; crest minus
   streambed against the inventory height; datum (NAVD88; 0-300 ft is a local datum); the toe inflow against
   H x (slope + 1) (3:1 default, 5 m minimum, 150 m cap); starting WSE = top of dam (= DWR max pool); no outlet or
   spillway flow; receptors on NoData or dry cells next to wet cells; unscored roads; Hazard drivers that need a person
   (e.g. BNSF KO = 15 trains/day). It prints a 20-40 line summary and machine flags (JSON), and **the code sets the
   verdict, OK / WATCH / PROBLEM, from the flags alone.**
2. **`heim_watch.py`, Heim explains.** A 500-1,000 token prompt (the digest and flag titles, plus a pinned system
   prompt of PierreD's rules and the real tool names) goes to a **small model** (default `qwen3:4b`; `phi4-mini` is the
   alternative; `HEIM_WATCH_MODEL` or `--model`), through Ollama `/api/chat` with `think:false`, `num_ctx` about 4k and
   `stream:true`. Every streamed piece is saved at once, so a slow box leaves partial text; there is no hard timeout that
   throws it away. Heim never changes or gates the verdict, and if it does not answer in a few seconds the review stands.
   The **complete flag list** (every flag, receptor ids capped at 10 plus a count) is written by code at the top of
   `heim_<event>.md`; Heim's one-line comments go below it, and a footer names any flag it skipped or any flag-like id it
   invented. Timing (`prompt_eval_duration`, `eval_duration`, tokens/s ...) and any `message.thinking` that arrived despite
   `think:false` are kept in the status JSON.
   **Heim does not compete with the Runner for the CPU.** `HEIM_WATCH_EXPLAIN=idle` (default) queues the explanation until the
   Runner's whole pipeline has finished (`run_progress.json` complete, `run_report.json`, or `run_setup.json` finished / failed)
   and no `lisflood` process runs; a pass hook only queues. (1.2.0 waited for a quiet gap between passes and started Heim 2 s
   after pass 6 of DWR-2824, which slowed pass 7 from 26 s to 71 s: the Runner works in Python between passes.) A Runner that
   died is treated as over after `HEIM_WATCH_STALE_S` (900 s) with nothing written to the run folder and no `lisflood` process.
   `end` is the same gate, `always` is the old behaviour, `never` writes the digest only.
   **Pass hooks are cheap (1.3.1).** The structure layer is read and reprojected once per `watch` process and sampled with numpy
   (one array lookup for all points); a `pass_end` hook samples receptors only on every Nth pass (`HEIM_WATCH_PASS_RECEPTOR_EVERY`,
   default 2; 1 = every pass; 0 = only at `run_end`) and `watch` runs at nice 19 (`HEIM_WATCH_PASS_NICE`). `run_end` always samples the
   final raster. `PASS_UNFINISHED` tolerates one `.mass` output interval (`massint`) when the log or the Runner agrees the pass ended. Ollama gets
   `num_thread` 2 (`HEIM_WATCH_NUM_THREAD`, 0 = Ollama's default) and the explain process is niced. A busy shared Ollama is
   waited for (`HEIM_WATCH_FIRST_TOKEN_S`, default 600; 0 = no limit): it ends as status `timeout`, not a partial reply.
   **1.3.2 (DWR-2645, DWR-2801).** Every `pass_end` digest carries receptors or `checks.receptors_skipped` with the reason (never a blank),
   and the hook waits for the Runner to write the finished pass into `run_progress.json` (its georeference; at most
   `HEIM_WATCH_RECORD_GRACE_S`, 120 s). A mid-run hook does not read a pass grid that would leave under `HEIM_WATCH_MIN_FREE_MB` (1024) of RAM free,
   late-pass grids are read leaner (float32 above 4 M cells, edges streamed, no full-size copies), and Ollama keeps the model
   `HEIM_WATCH_KEEP_ALIVE` (2m; it was 30m) after an explain. The dam line check reads the file: a MultiLineString counts, with its parts.
   **1.3.3 (DWR-2645).** A toe band the Runner widened (Runner 0.3.3 records the effective band and why) is judged by its effective
   band: an inflow inside it is the INFO note `TOE_BAND_WIDENED`, not a `TOE_INFLOW` problem. The Runner now warns when a run ends with a wet edge.
   Interactive Q&A (`heim`, `heim-chat`) stays on the larger model (30B on a 32 GB+ Mac); both are configurable.
   **1.3.4 (DWR-2659).** `DAM_POINT_OFF_LINE` (WATCH): the inventory / official dam point is farther from the dam line the model used than 100 m, or half the dam length if that is shorter (25 m floor). The model still uses the dam line; check that the point and the line are the same dam (on DWR-2659 the official DWR point sat on a different pool). Also: first `RECEPTOR_NODATA` neighbourhood-fill wording (Hazard 0.2.5) and `nodata_neighbourhood` in `HAZARD_REVIEW`. (This release note was missing from the README when 1.3.5 followed.)
   **1.3.5 (DWR-2659).** `RECEPTOR_NODATA` describes both Hazard 0.2.6 paths: neighbourhood fill only on a depth grid coarser than 20 m (`sampling=neighbourhood`, flag `nodata_neighbourhood`); at 20 m or finer Hazard still scores the NoData cell dry (`sampling=centre_nodata_dry`) and flags `nodata_dry_review`.
   **1.3.9 (Hazard 0.4.5, Runner 0.6.7).** The Runner plugin also ships a bundled `damit_runner/lib/true_hole.py`, so a Runner + Catalog install loads (the same 11 `damit_run` algorithms as pre-#111 main). When the digest helper is missing, NoData receptor IDs are still listed on `TRUE_HOLE_HELPER_MISSING` and `RECEPTOR_NODATA` (without the hole / oversize / flood-edge split). Classify help / ALGORITHM-HELP restore the #114 DV wording: `dv_ft2s` is the largest same-cell product; peak × peak is `dv_peak_ft2s`.

   **1.3.8 (Hazard 0.4.4, packaging).** The true-hole helper ships as `damit_core/lib/true_hole.py`, with copies in the Hazard plugin (`damit_hazard/lib/true_hole.py`) and next to the digest tools that `setup-local-heim.sh` copies (`tools/true_hole.py`). A parity test fails if the copies drift. A missing helper is flagged `TRUE_HOLE_HELPER_MISSING`, not `NO_RUN_FILES`. Oversize enclosed components still get the WSE-minus-ground test (flag `nodata_oversize_component` is kept for review). Hazard ground is the source DEM at the point (`ground_source=source_dem_point`); the Runner uses bilinear model-DEM ground (`ground_source=model_dem_bilinear`). Official 1.3.7 / Hazard 0.4.3 is left as shipped in damit #111.

   **1.3.7 (Hazard 0.4.3, DWR-2659 knoll).** On a grid coarser than 20 m, Hazard scores every NoData receptor with depth = max(0, neighbour water surface minus the receptor's own ground) (`sampling=neighbourhood_wse`). Raw neighbour depth is never used. No ground: dry, flag `nodata_no_ground_review`. An enclosed 4-connected component larger than `TRUE_HOLE_MAX_CELLS` (25) is not a hole and scores dry. The `RECEPTOR_NODATA` digest text counts true holes, oversize components and flood-edge cells and states this path. 4-connectivity is used on purpose (a corner-only path to the border does not connect a pocket to the exterior). The hole logic lives in one shared helper (`damit_core.lib.true_hole`). At 20 m or finer the 20 m rule is unchanged.

   **1.3.7 earlier draft (follow-up to #67, DWR-2659).** Neighbourhood fill on a coarse grid was restricted to a TRUE_HOLE (superseded for scoring by the final 1.3.7 / Hazard 0.4.3). A dry flood-edge cell was scored dry (`sampling=centre_nodata_edge`). The `RECEPTOR_NODATA` digest text no longer says "the results have a hole at the receptor" for every NoData-next-to-wet structure. At 20 m or finer the 20 m rule was unchanged. When peak depth and peak velocity come from different wet cells, Hazard flags `dv_cells_differ`; depth × velocity stays the largest same-cell product (DV thresholds unchanged) and peak depth × peak velocity is reported as `dv_peak_ft2s`.

   **1.3.6.** `check_datum` treats a units suffix on a NAVD88 tag as NAVD88 (`NAVD88 ft`, `feet`, `m`, `US survey ft` and similar). DamIT Crest writes `NAVD88 ft`; that no longer raises a false DATUM PROBLEM. A real mismatch (`NGVD29`, `NGVD29 ft`) is still flagged.

Hooks fire at the end of each pass, on a stall, before Hazard and at the run end, so even a 45 s run is reviewed:

```
heim-digest RUN_DIR                       # the digest, no AI (add --json for the machine flags)
heim-watch watch RUN_DIR                  # follow a run; one digest per hook, Heim explains the newest
heim-watch event run_end RUN_DIR          # one hook now (pass_end | stall | before_hazard | after_hazard | run_end)
```

Output goes to `~/local-ai/watch/<dam>_<run>/`, never into the run folder. Details, every flag id and the thresholds:
[`heim/knowledge/WATCHER-DIGEST.md`](heim/knowledge/WATCHER-DIGEST.md). The real algorithm ids and parameters Heim cites come
from [`heim/knowledge/ALGORITHM-HELP-DAMIT.md`](heim/knowledge/ALGORITHM-HELP-DAMIT.md), generated from the plugin code by
`heim/tools/dump_damit_algorithm_help.py` in an offscreen QGIS (CI checks it is current).

No `dam.json` in the dam folder? The digest says so (`DAM_RECORD_MISSING`, info), does not raise a datum alarm for elevations in
the NAVD88 range, takes the dam id from the run setup, the handoff or the folder name, and writes a flat
`dam_record_hazard.json` next to the digest for Hazard (never into the dam or run folder; DamIT Hazard 0.2.2 also reads the nested
`dam.json` itself and finds either file when `DAM_JSON` is empty, the watcher copy by dam id: `<dam id>_run_<timestamp>/`). If PROJ cannot open its database
(`NO_RUN_FILES` with a PROJ error), set `PROJ_DATA` (or `PROJ_LIB`) to the folder holding `proj.db`.

> **GPUs:** stock Ollama uses only NVIDIA, Apple or AMD ROCm GPUs. An Intel Arc or Intel iGPU box runs the model on the CPU
> (about 2.5-4 tokens/s for an 8B model in testing), which is why the watcher's explainer defaults to a 4B model and gets a
> short prompt. The digest is the review; the model is commentary.

## Offline folder (nothing downloaded by the installers)

The `damit_ai-offline` download adds `damit_ai/offline/` next to `heim/` and `vor/`:

- `offline/ollama/Ollama-darwin.zip` + `SHA256SUMS`: Ollama for Mac, checked against Ollama's
  published hash. Both installers use it, after checking the hash, instead of downloading Ollama.
- `offline/conda/osx-arm64/` and `offline/conda/osx-64/`: every conda-forge package for the
  `ndvor` env (Python 3.12, numpy, PyMuPDF, pypdf, ocrmypdf, tesseract, ghostscript), with
  `ndvor.txt` and `SHA256SUMS`. `setup-vor.zsh` builds the env from these files with
  `conda create --offline`, OCR included. It needs conda (the dam-suites package ships Miniforge).

Models still come from Ollama's registry (`ollama pull`, 17 to 24 GB each). They are too big to bundle. If `ollama pull` fails
(for example behind a proxy), the Linux, Mac and Windows installers fall back to the model's Hugging Face GGUF (sha256 checked;
on Linux and Mac it is fetched into a fresh private temporary folder that is removed afterwards) and `ollama create` it under the same tag. `HF_ENDPOINT` points at a mirror, `HEIM_GGUF_SPEC` overrides the table,
`HEIM_NO_HF_FALLBACK=1` turns the fallback off.

## Models by Mac

| Mac | Heim | Vor |
|---|---|---|
| Apple Silicon 48 GB+ | `qwen3:30b-a3b` | `qwen3.6:35b-a3b` (falls back to `qwen3:30b-a3b`) |
| Apple Silicon 32 GB | `qwen3:30b-a3b` | `qwen3:30b-a3b`, sharing Heim's download. `--model qwen3.6:27b` trades speed for quality |
| Apple Silicon 16-24 GB | `qwen3:14b` | `qwen3:14b` / `qwen3:8b` |
| Intel Mac (CPU only) | `qwen3:30b-a3b` at 32 GB+, else `qwen3:8b` | `qwen3.6:35b-a3b` at 48 GB+, `qwen3:30b-a3b` at 32 GB |

Embeddings: Heim uses `nomic-embed-text`; Vor uses `qwen3-embedding:0.6b`.

## Status

- `heim/knowledge/` is a knowledge pack to index into Heim's RAG beyond the source code (known behaviours /
  conventions, modeling findings, open-issues snapshot, and helpers to dump Processing-tool help and index
  it); see `heim/knowledge/README.md` and `index-knowledge.zsh`.
- `heim/` is setup-local-heim.sh v3.8 (bundled Ollama and packages, no web downloads) with rag_index 2.4, rag_query 2.2, audit_plugin 1.3,
  suite_check 1.0, dam_chain 1.5 and repo_audit 1.0 (written by the installer itself; v3.8 also copies the run watcher: run_digest 1.3.3 and heim_watch 1.3.3; `heim-chat` shows the
  DaMiT banner). dam_chain 1.5 adds DamSafety Core to the DWR set and no longer reports the hidden
  self-test / run-chain tools as MISSING (`qgis_process list` leaves them out). `suite_check.py` and `dam_chain.py` drive the ND and DamSafety plugin sets (QGIS
  profiles `nd` and `damsafety`). The DamIT plugins are not wired into them yet.
- `vor/` is vor 1.3.0, setup-vor 1.2 (bundled Ollama and packages), fetch_asdso 1.4 (download-library.zsh + --urls), eval_vor 1.2 and first-run.zsh 1.0.
  fetch_asdso was tested against damsafety.org on 2026-11-09 (48 of 49 files downloaded; the 49th
  is on damtoolbox.org, which the cloud workspace can't reach). The `--catalog` sources were only
  partly tested: the cloud workspace reaches 2 of their 31 sites, so most catalog URLs were checked
  against search listings, not downloaded. The cloud workspace could not download Ollama models, so
  everything was tested with a stand-in Ollama server and real PDFs. Answer quality with the real
  models has not been measured yet; `first-run.zsh` measures it.
