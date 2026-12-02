# Dam suite: install everything (Windows, Linux, macOS)

One package installs the whole suite on Windows 10/11 (x64), Linux (x86_64, tested for openSUSE)
and macOS (Apple Silicon or Intel, macOS 13+):

| What | Where it goes |
|---|---|
| **DamSafety plugins** (DWR_Plugins): Core, Setup, Data, Screening, Runner, Hazard, Hazard Lite, PMP, Finder | QGIS profile `damsafety` (Core first) |
| **DamIT plugins** (damit): Core, Catalog, Setup, Data, Screener, Runner, Hazard, Hazard Lite, PMP | QGIS profile `damit` (Core and Catalog first) |
| **QGIS 3.34** | conda env `ndqgis` |
| **ANUGA 4.1 + gmsh 4.15** (the Runners mesh with gmsh) | conda env `ndanuga` |
| **LISFLOOD-FP 8.3** with the Runner patch (`inittm_depth` + sub-grid channels) | `~/dam-suite/bin` (Windows/Linux: shipped binary; macOS: built at install, with the Metal GPU back end when Apple's Metal compiler is installed: `lisflood/build/README.txt`) |
| **Local AIs**: Heim (code triage) and Vor (literature), with Ollama, models and library | `~/local-ai`, `~/Vor` (damit_ai's own installers) |
| **DamIT Desk** (the `damit-desk` repository): the one desk, with a United States and a North Dakota profile, on the `ndqgis` env; it opens in the browser. It replaces DamIT Crest and the North Dakota Crest desk (Nick, 2026-11-22) | `~/dam-suite/damit_desk` |
| A launcher per QGIS profile, one per desk profile, `build-offline-pack.sh`, and the Absaraka Dam (DWR-2801) run folder | `~/dam-suite` |
| **DamIT Desk shortcuts**: "DamIT Desk" and "DamIT Desk (North Dakota)" | macOS `~/Applications`, Linux application menu, Windows Desktop and Start menu |
| `installed.json` (what was installed and where) and `kit/` (a copy of the locks, `VERSION` and, on Linux and Windows, the shipped LISFLOOD-FP) | `~/dam-suite` |

Everything installs for you only: **no sudo or admin, no pip, no system packages.** Your data
folders, offline packs and other QGIS profiles are not touched.

## Two ways to get the files

**1. Offline set (nothing downloaded on the target).** Unzip the package. Then unzip every
`offline-<platform>-partNNofMM.zip` for your platform *inside the package folder*. Each part is a
separate zip, so their order doesn't matter.

| Platform | Offline set |
|---|---|
| Windows | `offline-win-64-part*.zip` |
| Linux | `offline-linux-64-part*.zip` |
| Mac Apple Silicon | `offline-osx-arm64-part*.zip` |
| Mac Intel | `offline-osx-64-part*.zip` |

It holds every conda package, Miniforge, Ollama and the LISFLOOD-FP source for that platform. The
AI models are not in it, because they are large (about 25 GB). Get them with step 2, or let the
AI installer pull them over the network.

**2. Download-all (build your own offline set).** On any machine with internet:

```bash
bash download-all.sh                        # this machine's platform, with models + library
bash download-all.sh --platform all --pack  # all four platforms, each zipped as offline-<platform>.zip
```

On Windows, run `download-all-windows.cmd` (options such as `-NoModels` or `-Platform all -Pack`).
Then carry the folder, or the zip, to the target machine.

Every file is pinned in `locks/` by URL and sha256. The conda packages are solved once by
`tools/make_locks.py` and are the same on every machine. A download that doesn't match is
deleted, and nothing downloaded is piped into a shell.

## Install

| | |
|---|---|
| Linux | `bash install-all.sh` |
| macOS | `bash install-all.sh` (keep the folder in your home folder, not Downloads) |
| Windows | double-click `install-all-windows.cmd` |

Options: `--no-damsafety`, `--no-damit`, `--no-ai`, `--no-heim`, `--no-vor`,
`--skip-lisflood`, `--rebuild-lisflood` (build LISFLOOD-FP again, e.g. after installing the Metal toolchain),
`--lisflood-exe PATH` (use this LISFLOOD-FP 8.3 with the Runner patch as it is), `--skip-anuga` and `--only-anuga`
(ANUGA now or later, below), `--no-shortcuts` (no DamIT Desk app or menu entry outside the suite folder),
`--offline` (never download), `--check` (report what's installed).

**ANUGA now or later** (2026-12-01). The `ndanuga` env is a large part of the install (about 200-340 MB of
packages, about 1.7 GB on disk), and only the Runners' ANUGA tier needs it.

- `--skip-anuga` (Windows `-SkipAnuga`): the env is not built and its packages are not asked for in `offline/`.
  The ANUGA tier is off, the self-check does not count that as a failure, and `INSTALLED.txt` says
  `ANUGA python none (skipped)`. An `ndanuga` env that is already there is still used as it is (one that is there
  and does not import is a failed check, as without the switch). An ANUGA python that an earlier install wrote
  into the QGIS settings and that is no longer on disk is taken out of them. The switch skips the build, not
  always the download: it saves the 200-340 MB only when `offline/` is already filled or `--offline` is given.
  When Linux or Windows fetch other missing files, `download-all` (which cannot leave one env out) fetches the
  ANUGA packages with the rest.
- `--only-anuga` (Windows `-OnlyAnuga`): adds ANUGA to an install that is already there and changes nothing
  else. It builds (or reuses) `ndanuga` from `offline/conda`, checks `import anuga, gmsh`, then writes that
  python into what exists: the QGIS settings of each installed profile (`NDBREACH_ANUGA_PYTHON`, and
  `ndsuite/anuga_python` in the DamSafety profile), the `NDBREACH_ANUGA_PYTHON` value in each launcher,
  `INSTALLED.txt` and `installed.json`. Plugins, DamIT Desk, LISFLOOD-FP, the local AIs, every other setting,
  the Absaraka folder and the shortcuts are not touched. It needs the conda of that install and never installs
  Miniforge: with no conda it stops and says to run the full install first (a Miniforge placed with
  `DAMSUITE_MINIFORGE` or `DAMSUITE_CONDA` is found again from `installed.json`). It never downloads: when
  `ndanuga` packages are missing from `offline/conda/<platform>` it names them and stops. Give it the same
  `--prefix`, `--sandbox`, `--qgis-profiles-path`, `--root` and profile-name options as the install, so it finds
  the same install; the closing text of a `--skip-anuga` install prints the whole call. When the options point at
  no QGIS settings file of that install, or at the settings of another install (`installed.json` records where
  they are), it stops with exit code 1 and changes nothing. It cannot be combined with `--qgis-env` (no env is
  built there; use `--anuga-env`), `--skip-anuga` or `--check`. It exits 0 only when ANUGA imports and its python
  is in the QGIS settings of every installed profile it found (at least one). A launcher or `INSTALLED.txt` that
  cannot be written is left as it was, with a warning. On Windows a tool that reads the exit code calls
  `powershell -NoProfile -ExecutionPolicy Bypass -File install-all-windows.ps1 -OnlyAnuga`, because
  `install-all-windows.cmd` ends with `pause` and does not pass the code on.

If a plugin set has no zips, or a plugin is missing at the self-check, the installer stops with an **ERROR** and
exit code 1 (before 2026-11-21 it said "Done, with warnings" and exited 0 with nothing installed).

### Installing from a git checkout

This README describes the **built package** (`tools/make_package.sh` adds `plugins/`, `lisflood/` and
`VERSION`). A git checkout of damit has none of those:

- **DamIT plugins:** `install-all.sh` builds their zips from the checkout (`scripts/package_plugins.py`) into
  `<suite folder>/plugins-from-checkout/damit` and installs those. (On Windows build them first:
  `python scripts\package_plugins.py suite_install\plugins\damit`.)
- **DamSafety plugins:** they come only in a built package (from DWR_Plugins), so pass `--no-damsafety`
  (`-NoDamSafety`); without it the installer stops and says so.
- **LISFLOOD-FP:** a checkout has no LISFLOOD-FP binary. Without `--qgis-env` it is built from the offline set's
  source (`offline/lisflood-src/`) when that is there; with `--qgis-env` nothing is built. Either way, when there is
  no LISFLOOD-FP the installer prints a boxed **NO LISFLOOD-FP INSTALLED** warning with the reason, and
  `INSTALLED.txt` repeats it (`LISFLOOD-FP not installed`). The two Runners then differ: a DamSafety Runner run
  whose flood model is LISFLOOD-FP (the default) stops and asks for the executable (its Boann models and
  "Recommended (auto)" need no LISFLOOD-FP where Boann can run: a Mac GPU, the Boann CPU libraries shipped for
  Windows, or a C++ compiler; with none of those "Recommended (auto)" finds no flood engine either), and the
  DamIT Runner falls back to its slow built-in engine, with a warning. Pass `--lisflood-exe PATH` to use one you
  already have. A shipped binary that does not run on the computer is not left in `bin/`. With `--skip-lisflood`
  on an install that already has a usable one in `bin/`, that one stays and the record says so.

```bash
# from the damit checkout, into one throw-away folder, with a QGIS 3.34 env you already have
bash suite_install/install-all.sh --sandbox ~/damit-sb --qgis-env ~/miniforge3/envs/qgis334 --no-damsafety --no-ai
```
On Windows the options are `-NoDamSafety`, `-NoDamIT`, `-NoAI`, `-NoHeim`, `-NoVor`,
`-SkipLisflood`, `-SkipAnuga`, `-OnlyAnuga`, `-Offline`, `-Check` and `-NoShortcuts`.

**A test install beside your normal one.** `--root DIR` puts the suite folder in `DIR/dam-suite`, the QGIS
profiles in `DIR/qgis/profiles` (QGIS's own layout for `--profiles-path`; before 2026-11-19 they went to
`DIR/qgis/QGIS3/profiles`, which QGIS never read, so the launchers opened empty profiles) (the launchers open QGIS with `--profiles-path DIR/qgis`, so your usual
QGIS profiles are not touched) and, when Miniforge is not installed yet, Miniforge in `DIR/miniforge3`. The local
AIs always use your home folder, so `--root` leaves them out unless you add `--ai` after it. The DamIT Desk
shortcuts of a `--root` install are made in `DIR/dam-suite` only, so it never takes over the ones of your normal
install. The parts can also be
set one by one: `--prefix DIR`, `--qgis-profiles-path DIR`, `--damsafety-profile NAME`, `--damit-profile NAME`.
Windows: `-Root`, `-Prefix`, `-QgisProfilesPath`, `-DamSafetyProfile`, `-DamitProfile`, `-AI`. Use the same
options with `--check` to see that install.

**Everything in one folder: `--sandbox DIR`** (Windows: `-Sandbox DIR`). Nothing outside `DIR` is written, and
deleting `DIR` removes the install completely (stop its Ollama first: `kill $(cat DIR/local-ai/ollama-serve.pid)`).

| What | Where |
|---|---|
| launchers, LISFLOOD-FP (`bin/`), logs, DamIT Desk, Absaraka run, `INSTALLED.txt` | `DIR/` |
| QGIS profiles `damsafety` and `damit` | `DIR/qgis_profile/profiles/<name>` (launchers set `QGIS_CUSTOM_CONFIG_PATH=DIR/qgis_profile`) |
| `qgis_process` for one profile | `DIR/qgis-process-damsafety.sh`, `DIR/qgis-process-damit.sh` (`.cmd` on Windows) |
| Miniforge, conda envs, conda package cache | `DIR/miniforge3`, `DIR/conda-pkgs` (or the conda `DAMSUITE_CONDA` / `DAMSUITE_MINIFORGE` names) |
| local AIs: Ollama, models, Heim tools, `ndheim`/`ndvor` envs, Heim databases | `DIR/local-ai` |
| Vor's library and index | `DIR/Vor` |
| the commands (`heim`, `vor`, ...) and environment | `DIR/env.sh` (`. DIR/env.sh`); Windows `DIR\env.ps1` / `DIR\env.cmd` |

- No lines go into `~/.bashrc` / `~/.zshrc`, no PowerShell-profile edits, no Windows user environment variables,
  no Desktop shortcuts, no Start-menu or registry entries for Miniforge. The DamIT Desk shortcuts are made in `DIR`
  only (never in `~/Applications`, the application menu, the Desktop or the Start menu).
- The sandbox's Ollama runs on **port 11435** (`--ollama-port N` / `-OllamaPort N`), so it never meets your
  usual Ollama on 11434; its models are in `DIR/local-ai/models` and its key in `DIR/local-ai/.ollama`. If
  something else already answers on that port the AI installer stops and says so.
- conda and mamba run with their home inside the sandbox, so `~/.conda/environments.txt` and
  `~/.cache/conda` are not touched; your `~/.condarc` is still read.
- `--qgis-env PATH` (`-QgisEnv`) uses an existing QGIS 3.34 conda env as it is instead of building `ndqgis`:
  no conda package is needed and no env is built (ANUGA only with `--anuga-env PATH`; LISFLOOD-FP is not
  built: the shipped Linux binary is used when the package has one, else `--lisflood-exe PATH`, else there is no
  LISFLOOD-FP, with a loud warning that says what each Runner then does). Handy for a quick sandbox on a machine
  that already has the suite.
- macOS: the local AIs can't be sandboxed yet (their Mac installers always use `~/local-ai` and `~/.zshrc`),
  so `--sandbox` leaves them out there.
- `--prefix` and `DAMSUITE_PREFIX` keep their old meaning (the suite folder only, profiles stay in QGIS's
  usual folder). `--sandbox` can't be combined with `--prefix`, `--qgis-profiles-path` or `--root`.
- Still outside, by design: the offline files `download-all` fetches go into this package's `offline/`
  folder, and data folders you pick later in the plugins are wherever you pick them.

- **macOS never downloads from the installer**, the same as the earlier Mac packages. If the
  offline set is missing, it stops and asks for it, or for `download-all.sh` to be run first.
  Miniforge is checked against its sha256 before it runs. LISFLOOD-FP is built from the bundled
  source with conda's clang, which needs Apple's Command Line Tools (`xcode-select --install`).
- **Linux and Windows** fetch any missing files first, pinned and checked, unless you pass
  `--offline` / `-Offline`.
- The installer is safe to re-run. It keeps existing conda envs and data, and replaces the plugins.
- **Miniforge needs a folder without spaces.** Its installer refuses a folder with a space. On Windows it also
  refuses any of ``~ ' & # @ $ { } [ ] ; ` ^ % ! = , ( )``, so the short 8.3 name (with its `~`) does not help. On
  Windows the default is `%USERPROFILE%\miniforge3`, so a user folder like `C:\Users\First Last` or
  `C:\Users\O'Brien` cannot hold it. When Miniforge is to be installed, the installer checks its folder first,
  before downloading anything, and stops with what to do: set `DAMSUITE_MINIFORGE` to a folder without one
  (Windows: `set DAMSUITE_MINIFORGE=C:\dsuite\miniforge3` in a Command Prompt, then run `install-all-windows.cmd`
  from that window), or use `--sandbox` / `-Sandbox` (or `--root` / `-Root`) with such a folder, e.g.
  `install-all-windows.cmd -Sandbox C:\dsuite-sb`. If Miniforge still fails, the Windows installer shows its exit
  code and message. (Install test 2026-11-30 on a Windows PC whose user name has a space.)
- **Windows paths are limited to 260 characters** unless long paths are turned on (`LongPathsEnabled = 1`, set by
  an administrator). mamba unpacks a package given as a `file:///` URL into
  `<package cache>\file\<the offline folder's whole path>\...`, so a package folder under `C:\Users\<name>\Downloads`
  passed 260 and the env build stopped with only "Package cache error". When that route would pass 250 characters,
  the Windows installer now puts the packages in the cache under their own file names (a hard link, else a copy) and
  installs them by their conda-forge URLs, still offline, so mamba unpacks them into `<package cache>\<package>`. If
  even that is too long (a very long `-Sandbox` folder), it stops before building anything and says to use a shorter
  folder such as `-Sandbox C:\ds\s`. `DAMSUITE_PKG_ROUTE=file` or `cache` forces one route. A conda env that fails
  now stops the install (ndqgis) or turns its tier off (ndanuga), and its half-built folder is removed.
  (Install test 2026-11-30, runs 3 and 4: files reached 283 characters.)
- The envs always live in `<conda base>/envs` (e.g. `~/miniforge3/envs/ndqgis`), made by path, even
  when `MAMBA_ROOT_PREFIX` points elsewhere. Installs before 2026-11-16 could land them in
  `~/micromamba/envs` instead, which broke the launchers and the ANUGA setting.
- Before building an env the installer searches for one of that name elsewhere (`$MAMBA_ROOT_PREFIX`,
  `~/micromamba`, `~/miniforge3`, `~/miniconda3`, `~/anaconda3`, `~/.conda`, and the envs listed in
  `~/.conda/environments.txt`). One that has every package in the lock is used as it is, through a
  link `<conda base>/envs/<name>` → that env; one that differs is left alone and a fresh env is built.
  Nothing is moved or deleted. `DAMSUITE_REUSE_ENVS=0` always builds fresh. Never `conda env remove`
  a linked env (that empties the real one); undo a link with `rm <conda base>/envs/<name>`, no
  trailing slash.

Open QGIS with a launcher: `~/dam-suite/open-damsafety-qgis.sh` or `open-damit-qgis.sh` (on a
Mac, also the `.command` files). On Windows, use `open-damsafety-qgis.cmd` /
`open-damit-qgis.cmd` or the Desktop shortcuts. Keep the two sets in their own profiles.

DamIT Desk: `~/dam-suite/open-damit-desk.sh` opens it in the United States profile (the DamIT plugins) and
`open-damit-desk-nd.sh` in the North Dakota profile (DWR dam values, the DWR structures list, the DWR DamSafety
plugins); Windows: `.cmd`. It is one desk: *Settings > Dam inventory profile* switches between the two without a
restart. It prints its address when it starts (http://127.0.0.1:47241, or a random port if that one is busy).
The suite's `ndqgis` env has no pywebview, so the launcher opens the desk in your browser through a one-time
launch link (used once, valid 2 minutes; printed in the terminal if no browser starts). The printed address itself
has no API token: typed into a browser it shows the desk, but the buttons that call the local server are refused.
After closing the tab, stop the desk (Ctrl+C) and run the launcher again.
Its Report step calls `qgis_process` in the QGIS profile of the desk profile's plugins: `qgis_process` has no
profile option, so the installer writes `~/dam-suite/qgis-process-damit.sh` and `qgis-process-damsafety.sh`
(`.cmd` on Windows), each pointing `QGIS_CUSTOM_CONFIG_PATH` at `~/dam-suite/qgis-process/<profile>`, whose
`profiles/default` is a link to the real profile, and the desk calls the one for its profile.
An install from before 2026-11-22 had DamIT Crest (`damit_crest/`) and the North Dakota Crest desk (`nd_crest/`);
the installer removes their launchers and leaves the folders for you to delete.

**DamIT Desk shortcuts** (2026-12-01). The installer leaves a "DamIT Desk" and a "DamIT Desk (North Dakota)"
shortcut, each starting the suite's own desk launcher (the one that activates the conda env): on macOS two apps
in `~/Applications` (what the desk prints goes to `~/dam-suite/logs/damit-desk.log` and `damit-desk-nd.log`), on
Linux two entries in the application menu (`damit-desk.desktop`, `damit-desk-nd.desktop`; each opens a terminal,
and Ctrl+C there closes the desk), on Windows two shortcuts on the Desktop and in the Start menu. On macOS and
Linux a copy is always in `~/dam-suite` too, and `--no-shortcuts` makes none outside the suite folder; `--sandbox`
and `--root` never do. On Windows `-NoShortcuts` makes none at all, `-Sandbox` puts them in the sandbox folder
only and `-Root` in the suite folder only. The names are fixed, so the last install without those options owns
the shortcuts. The closing text and `INSTALLED.txt` name the ones that were made. A real package has no desk
icon file for macOS or Linux yet (`tools/make_package.sh` does not ship the desk's `share/` folder), so there
the app and the menu entry show a plain icon; Windows uses `app\desktop\damit_desk.ico`. On Linux a suite folder
with a `%` in its path gets no menu entry (the desktop cannot start one), with a warning.

**`installed.json` and `kit/`** (2026-12-01). A full install writes `~/dam-suite/installed.json`, one JSON object
(`"schema": 1`) for DamIT Desk and other tools: the installer's stamp and time, the platform, the suite folder,
the package folder it ran from (`package_dir`, where `offline/conda/<platform>` is), `kit_dir`, the conda and
mamba used, the QGIS env, the ANUGA python (empty when none) and whether it was skipped, the LISFLOOD-FP
executable (empty when none), whether it was skipped and why there is none, `lisflood_platform` (the folder name
under `lisflood/` in the package and the kit: `linux-x64`, `windows-x64`, `""` on macOS; it is not the same word
as `platform`, e.g. `linux-64`), the QGIS profiles folder, each profile's name, folder, settings file, QGIS
launcher and `qgis_process` launcher, the desk folder and its two launchers, the shortcuts, and the sandbox folder
(or `""`). `~/dam-suite/kit/` is a copy of `locks/` (which files, with their sha256), `VERSION` and, on Linux and
Windows, the shipped LISFLOOD-FP, which is enough to put LISFLOOD-FP back without the package folder. Adding ANUGA
still needs the package folder (the installer and `offline/conda`): the conda packages are not copied, and
`package_dir` says where they were. Both are written again by every full install, `--only-anuga` updates only the
two ANUGA keys, and `--check` says whether `installed.json` is there. A failure to write them is a warning, not
an error, and is named once more under the closing "Done" line.

The DamSafety offline pack from Terminal, without opening QGIS:
`~/dam-suite/build-offline-pack.sh` (default folder `~/ND_Suite_Data`; give another folder as the
first argument). A stopped build picks up where it left off. When it finishes, the folder becomes the
suite data folder.

## Package layout

```
install-all.sh, install-all-windows.ps1/.cmd   installers
download-all.sh, download-all-windows.ps1/.cmd builders of offline/
locks/<platform>/*.lock, locks/extra.lock      pinned files (url sha256 md5)
plugins/damsafety, plugins/damit               plugin zips (VERSIONS.md, SHA256SUMS)
damit_desk/                                    DamIT Desk (the damit-desk repository: app/desktop/, bin/, damit_catalog/; COMMIT)
lisflood/                                      LISFLOOD-FP binaries (GPL-3, see lisflood/README.txt) + macOS build kit (lisflood/build/, also in the macOS offline set)
damit_ai/                                      the local AIs and their installers
absaraka/                                      the DWR-2801 run folder
offline/ (from an offline set or download-all) conda/<platform>/, miniforge/, lisflood-src/
```

Maintainers: `tools/make_locks.py` re-solves the conda envs (py-rattler), and
`tools/make_package.sh --dwr <DWR_Plugins checkout> --out <dir> --zip`
builds the package. DamIT Desk comes from a `damit-desk` checkout next to this one (`../damit-desk`); `--desk <dir>`
uses another copy, `--desk none` leaves it out. `--crest` is retired (ignored).
