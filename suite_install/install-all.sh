#!/bin/bash
# =============================================================================
# install-all.sh  -  the whole dam suite on Linux or macOS, in one go
# =============================================================================
#
# Installs, under your home folder (no sudo, no pip, no system packages):
#   * DamSafety plugins (DWR_Plugins: Core FIRST, then Setup, Data, Screening, Runner,
#     Hazard, Hazard Lite, PMP, Finder)                 -> QGIS profile "damsafety"
#   * DamIT plugins (damit: Core, Catalog, Setup, Data, Screener, Runner, Hazard,
#     Hazard Lite, PMP)                                 -> QGIS profile "damit"
#     (each set has its own profile, so their settings never mix)
#   * QGIS 3.34 (conda env ndqgis), ANUGA 4.1 + gmsh 4.15 (env ndanuga)
#   * LISFLOOD-FP 8.3 with the Runner patch: shipped binary on Linux; built from the
#     official source with conda's clang on macOS (needs Apple's Command Line Tools)
#   * the local AIs from damit_ai: Heim (code triage) and vor (literature),
#     with Ollama, their conda env, the models and the reference library
#   * DamIT Desk (damit_desk, from the damit-desk repository), the one desk with a United States and a
#     North Dakota profile (it replaces DamIT Crest and the North Dakota Crest desk); it runs on the ndqgis
#     env, opens in the browser, and has one launcher per profile
#   * one launcher per profile, build-offline-pack.sh (the DamSafety offline pack from
#     Terminal), and the Absaraka Dam (DWR-2801) run folder
#   * a DamIT Desk app (macOS: "DamIT Desk" and "DamIT Desk (North Dakota)" in ~/Applications) or menu entry
#     (Linux), each starting the suite's own desk launcher
#   * installed.json (what was installed and where, for DamIT Desk and other tools) and kit/ (a copy of the
#     locks, VERSION and, on Linux, the shipped LISFLOOD-FP)
#
# OFFLINE: if offline/ is filled (an offline set unzipped here, or download-all.sh run on
# any networked machine), NOTHING is downloaded. On Linux, missing files are otherwise
# fetched first by download-all.sh, each checked against the sha256 pinned in locks/.
# On macOS the installer NEVER downloads: it stops and asks for the offline set (or for
# download-all.sh to be run first), like the earlier Mac packages. No sudo, no pip.
#
#   bash install-all.sh                  # everything
#   bash install-all.sh --offline        # refuse to download anything
#   bash install-all.sh --check          # report what is installed
#   bash install-all.sh --only-anuga     # add ANUGA to an install that is already there; nothing else changes
#   options: --no-damsafety --no-damit --no-crest (no desk) --no-ai --no-heim --no-vor --skip-lisflood --rebuild-lisflood
#            --skip-anuga --no-shortcuts
#
#   ANUGA now or later (2026-12-01):
#     --skip-anuga              do not build the ndanuga env (about 1.7 GB on disk) and do not ask for its
#                               packages in offline/: the ANUGA tier is off, and that is not a failed check.
#                               An ndanuga env that is already there is still used as it is. It skips the
#                               build, not always the download: when Linux fetches other missing files,
#                               download-all.sh (which has no such option) fetches the ANUGA packages too.
#     --only-anuga              add ANUGA to an install that is already there and change NOTHING else: it
#                               builds (or reuses) the ndanuga env from offline/conda, checks "import anuga,
#                               gmsh", then writes that python into the QGIS settings and the launchers that
#                               exist, INSTALLED.txt and installed.json. Plugins, DamIT Desk, LISFLOOD-FP, the
#                               local AIs, the other settings and the shortcuts are not touched. It needs the
#                               conda of that install (it never installs Miniforge: with none it stops and says
#                               to run the full install first) and the ndanuga packages in offline/ (it never
#                               downloads: missing ones are named and it stops). Give it the same --prefix /
#                               --sandbox / --qgis-profiles-path / --root / profile-name options as the
#                               install: with no QGIS settings file of that install where the options point,
#                               or with the profiles of another install there, it stops and changes nothing.
#                               A conda placed with DAMSUITE_MINIFORGE / DAMSUITE_CONDA is found again from
#                               installed.json. It cannot be combined with --qgis-env, --skip-anuga or --check.
#                               Exit 0 only when ANUGA imports and its python is in the QGIS settings.
#     --no-shortcuts            make no DamIT Desk app or menu entry outside the suite folder (the ones inside
#                               it are always made; --sandbox and --root never make one outside their folder)
#
#   Somewhere other than your normal QGIS profiles and home folder (for a test install):
#     --prefix DIR              the suite folder (launchers, LISFLOOD-FP, desks); default ~/dam-suite
#                               (env DAMSUITE_PREFIX)
#     --qgis-profiles-path DIR  QGIS profiles under DIR/profiles instead of QGIS's usual folder
#                               (QGIS's own layout for --profiles-path DIR); the launchers open
#                               QGIS with --profiles-path DIR (env DAMSUITE_QGIS_PROFILES_PATH)
#     --damsafety-profile NAME  --damit-profile NAME   profile names (default damsafety / damit)
#     --root DIR                all of the above under DIR: DIR/dam-suite, DIR/qgis and Miniforge in
#                               DIR/miniforge3 when it is not installed yet. The local AIs (Heim, Vor,
#                               Ollama) always use your home folder, so --root also turns them off
#                               unless --ai is given after it. The DamIT Desk app or menu entry is made in
#                               DIR/dam-suite only, so a test install never takes over the one of your
#                               normal install.
#
#   EVERYTHING in one folder (a sandbox: nothing outside DIR is written; remove it by deleting DIR):
#     --sandbox DIR             launchers, LISFLOOD-FP, logs, desks, the Absaraka run and env.sh in DIR;
#                               QGIS profiles in DIR/qgis_profile/profiles/<damsafety|damit> (the
#                               launchers set QGIS_CUSTOM_CONFIG_PATH=DIR/qgis_profile and pass
#                               --profiles-path); Miniforge and the conda envs in DIR/miniforge3 (or
#                               DAMSUITE_MINIFORGE / DAMSUITE_CONDA if set); on Linux the local AIs in
#                               DIR/local-ai (Ollama, models, Heim tools) and DIR/Vor, with their own
#                               Ollama on port 11435 and NO lines added to ~/.bashrc or ~/.zshrc.
#                               Use it with:  . DIR/env.sh   or the launchers in DIR.
#                               qgis_process for one profile: DIR/qgis-process-damsafety.sh / -damit.sh
#                               It cannot be combined with --prefix, --qgis-profiles-path or --root.
#                               On macOS the local AIs are not sandboxed yet, so they are off.
#     --ollama-port N           the sandbox Ollama's port (default 11435, so it never meets your
#                               usual Ollama on 11434; env DAMSUITE_OLLAMA_PORT)
#     --qgis-env DIR            use this existing QGIS 3.34 conda env (by path) as it is, instead of
#                               building ndqgis: NO conda env is built and no conda package is needed
#                               (ANUGA is off unless --anuga-env is given; LISFLOOD-FP is never built).
#                               With --sandbox, the env is only read, never changed.
#     --anuga-env DIR           with --qgis-env: the ANUGA env (by path) to use as it is
#     --lisflood-exe PATH       use this LISFLOOD-FP (8.3 with the Runner patch) as it is, instead of the
#                               shipped or built one; the way to get LISFLOOD-FP with --qgis-env or from a
#                               git checkout, which has no shipped binary (tools/make_package.sh adds it)
#
#   FROM A GIT CHECKOUT (not a built package): plugins/ and lisflood/ are not there. The DamIT plugin
#   zips are built from the checkout (scripts/package_plugins.py) into PREFIX/plugins-from-checkout;
#   the DamSafety zips come only in a built package, so pass --no-damsafety. A plugin that cannot be
#   installed stops the install with an error (exit 1) instead of "Done, with warnings".
#   DAMSUITE_PREFIX / --prefix keep their meaning (the suite folder only); only --sandbox moves
#   everything.
#
# It never touches your data folders (~/ND_Suite_Data, DamIT data), offline packs, or
# any QGIS profile other than "damsafety" and "damit".
# =============================================================================
set -eo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
STAMP="dam-suite install-all $(cat "$HERE/VERSION" 2>/dev/null || echo dev)"
PREFIX="${DAMSUITE_PREFIX:-$HOME/dam-suite}"
MINIFORGE_DIR="${DAMSUITE_MINIFORGE:-$HOME/miniforge3}"
DS_PROFILE="${DAMSAFETY_PROFILE:-damsafety}"
DI_PROFILE="${DAMIT_PROFILE:-damit}"
QGIS_PROFILES_PATH="${DAMSUITE_QGIS_PROFILES_PATH:-}"
SANDBOX=""; QGIS_ENV=""; ANUGA_ENV=""; OLLAMA_PORT="${DAMSUITE_OLLAMA_PORT:-}"; PLACED=""; LF_EXE_ARG=""
DS_PLUGINS="DamSafety_Core DamSafety_Setup DamSafety_Data DamSafety_Screening DamSafety_Runner DamSafety_Hazard DamSafety_HazardLite DamSafety_PMP DamSafety_Finder"
DI_PLUGINS="damit_core damit_catalog damit_setup damit_data damit_screener damit_runner damit_hazard damit_hazardlite damit_pmp damit_finder"

LF_SGC_MARK="nd-breach-runner: SGC arrival depth"   # printed by the Runner patch's SGC edit
REBUILD_LF=0
DO_DS=1; DO_DI=1; DO_HEIM=1; DO_VOR=1; DO_CREST=1; SKIP_LISFLOOD=0; OFFLINE_ONLY=0; MODE=install
SKIP_ANUGA=0; ONLY_ANUGA=0; NO_SHORTCUTS=0
while [ $# -gt 0 ]; do
  case "$1" in
    --no-damsafety) DO_DS=0 ;;  --no-damit) DO_DI=0 ;;  --no-crest) DO_CREST=0 ;;
    --no-ai) DO_HEIM=0; DO_VOR=0 ;;  --no-heim) DO_HEIM=0 ;;  --no-vor) DO_VOR=0 ;;
    --skip-lisflood) SKIP_LISFLOOD=1 ;;  --rebuild-lisflood) REBUILD_LF=1 ;;  --offline) OFFLINE_ONLY=1 ;;  --check) MODE=check ;;
    --ai) DO_HEIM=1; DO_VOR=1 ;;
    --skip-anuga) SKIP_ANUGA=1 ;;  --only-anuga) ONLY_ANUGA=1 ;;  --no-shortcuts) NO_SHORTCUTS=1 ;;
    --prefix|--qgis-profiles-path|--damsafety-profile|--damit-profile|--root|--sandbox|--qgis-env|--anuga-env|--ollama-port|--lisflood-exe)
      [ $# -gt 1 ] && [ -n "$2" ] || { echo "$1 needs a value" >&2; exit 2; }
      case "$1" in --prefix|--qgis-profiles-path|--root) PLACED="$PLACED $1" ;; esac
      case "$1" in
        --sandbox) SANDBOX="$2" ;;  --qgis-env) QGIS_ENV="$2" ;;  --anuga-env) ANUGA_ENV="$2" ;;
        --ollama-port) OLLAMA_PORT="$2" ;;  --lisflood-exe) LF_EXE_ARG="$2" ;;
        --prefix) PREFIX="$2" ;;  --qgis-profiles-path) QGIS_PROFILES_PATH="$2" ;;
        --damsafety-profile) DS_PROFILE="$2" ;;  --damit-profile) DI_PROFILE="$2" ;;
        --root) PREFIX="$2/dam-suite"; QGIS_PROFILES_PATH="$2/qgis"
                [ -x "$MINIFORGE_DIR/bin/conda" ] || MINIFORGE_DIR="$2/miniforge3"
                # 2026-12-01: the DamIT Desk app / menu entry has one fixed name per user, so a --root test
                # install made in ~/Applications or the application menu would replace the normal install's
                DO_HEIM=0; DO_VOR=0; NO_SHORTCUTS=1 ;;
      esac; shift ;;
    -h|--help) sed -n '2,/^# It never touches/p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac; shift
done
# --only-anuga (2026-12-01) adds ANUGA to an install that is already there: with --qgis-env no conda env is
# built, --skip-anuga asks for the opposite, and --check changes nothing
if [ "$ONLY_ANUGA" = 1 ]; then
  [ -z "$QGIS_ENV" ] || { echo "--only-anuga cannot be combined with --qgis-env (no conda env is built with --qgis-env; give that install its ANUGA with --anuga-env)" >&2; exit 2; }
  [ "$SKIP_ANUGA" = 0 ] || { echo "--only-anuga cannot be combined with --skip-anuga (one adds ANUGA, the other leaves it out)" >&2; exit 2; }
  [ "$MODE" != check ] || { echo "--only-anuga cannot be combined with --check (--check only reports)" >&2; exit 2; }
fi
# abs_path <path>: ~/ and relative paths made absolute (the folder need not exist yet)
abs_path() { case "$1" in "~") echo "$HOME" ;; "~"/*) echo "$HOME/${1#"~/"}" ;; /*) echo "$1" ;; *) echo "$PWD/$1" ;; esac; }
if [ -n "$SANDBOX" ]; then
  # --sandbox: one folder for everything. It decides the suite folder, the QGIS profiles and the
  # Miniforge folder itself, so the options that place those one by one would contradict it.
  [ -z "$PLACED" ] || { echo "--sandbox puts everything in its folder; it cannot be combined with:$PLACED" >&2; exit 2; }
  SANDBOX="$(abs_path "$SANDBOX")"; SANDBOX="${SANDBOX%/}"
  case "$SANDBOX" in ""|"$HOME") echo "--sandbox needs its own folder (not / or your home folder)" >&2; exit 2 ;; esac
  PREFIX="$SANDBOX"; QGIS_PROFILES_PATH="$SANDBOX/qgis_profile"
  [ -n "${DAMSUITE_MINIFORGE:-}" ] || MINIFORGE_DIR="$SANDBOX/miniforge3"
  OLLAMA_PORT="${OLLAMA_PORT:-11435}"
  # conda's package cache and env registry would otherwise land in the conda base / ~/.conda
  export CONDA_PKGS_DIRS="$SANDBOX/conda-pkgs" CONDA_REGISTER_ENVS=false PIP_NO_CACHE_DIR=1
fi
# SBX_ENV: run conda/mamba/Miniforge with a home inside the sandbox. Even with CONDA_REGISTER_ENVS=false
# they rewrite ~/.conda/environments.txt and make ~/.cache/conda (install test 2026-11-19); your
# ~/.condarc is still read (CONDARC). Empty outside a sandbox, so those commands run as before.
SBX_ENV=()
if [ -n "$SANDBOX" ]; then
  SBX_ENV=(env HOME="$SANDBOX/.home" XDG_CACHE_HOME="$SANDBOX/.home/.cache")
  if [ -z "${CONDARC:-}" ] && [ -f "$HOME/.condarc" ]; then SBX_ENV+=(CONDARC="$HOME/.condarc"); fi
fi
case "$OLLAMA_PORT" in ""|[0-9]|[0-9][0-9]|[0-9][0-9][0-9]|[0-9][0-9][0-9][0-9]|[0-9][0-9][0-9][0-9][0-9]) ;;
  *) echo "--ollama-port needs a port number (got '$OLLAMA_PORT')" >&2; exit 2 ;; esac
[ -z "$ANUGA_ENV" ] || [ -n "$QGIS_ENV" ] || { echo "--anuga-env is only used with --qgis-env" >&2; exit 2; }
if [ -n "$QGIS_ENV" ]; then QGIS_ENV="$(abs_path "$QGIS_ENV")"; QGIS_ENV="${QGIS_ENV%/}"
  [ -d "$QGIS_ENV/conda-meta" ] || { echo "--qgis-env: $QGIS_ENV is not a conda env (no conda-meta)" >&2; exit 2; }; fi
if [ -n "$ANUGA_ENV" ]; then ANUGA_ENV="$(abs_path "$ANUGA_ENV")"; ANUGA_ENV="${ANUGA_ENV%/}"
  [ -d "$ANUGA_ENV/conda-meta" ] || { echo "--anuga-env: $ANUGA_ENV is not a conda env (no conda-meta)" >&2; exit 2; }; fi

say()  { printf '\n\033[1;34m==>\033[0m %s\n' "$*"; }
ok()   { printf '  OK  %s\n' "$*"; }
warn() { printf '\033[1;33mWARNING:\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31mERROR:\033[0m %s\n' "$*" >&2; exit 1; }
sha()  { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | awk '{print $1}'; else shasum -a 256 "$1" | awk '{print $1}'; fi; }
ver_of() { sed -n 's/^version=//p' "$1/metadata.txt" 2>/dev/null | tr -d '\r' | head -1; }

# ---------------------------------------------------------------------------
# 0. platform
# ---------------------------------------------------------------------------
OS="$(uname -s)"; ARCH="$(uname -m)"
case "$OS-$ARCH" in
  Linux-x86_64)  P=linux-64;  MF="Linux-x86_64";  LFBIN=linux-x64 ;;
  Darwin-arm64)  P=osx-arm64; MF="MacOSX-arm64";  LFBIN="" ;;
  Darwin-x86_64) P=osx-64;    MF="MacOSX-x86_64"; LFBIN="" ;;
  *) die "Unsupported system $OS $ARCH (supported: Linux x86_64, macOS Apple Silicon or Intel; Windows: install-all-windows.cmd)." ;;
esac
[ "$(id -u)" != 0 ] || [ "${DAMSUITE_ALLOW_ROOT:-0}" = 1 ] || die "Do not run this with sudo; run it as yourself."
# the macOS AI installers (heim/setup-local-heim.sh, vor/setup-vor.zsh) always use ~/local-ai, ~/Vor
# and ~/.zshrc, so a sandbox on a Mac leaves the local AIs out rather than write outside it
if [ -n "$SANDBOX" ] && [ "$OS" = Darwin ] && [ $((DO_HEIM + DO_VOR)) -gt 0 ]; then
  # --only-anuga (2026-12-01) installs no AI anywhere, so it does not say this
  [ "$ONLY_ANUGA" = 1 ] || warn "--sandbox on macOS: the local AIs (Heim, Vor) cannot be put in the sandbox yet, so they are not installed"
  DO_HEIM=0; DO_VOR=0
fi
# QGIS's own settings file inside a profile. Qt names the folder after the organisation DOMAIN on
# macOS (qgis.org) and after the organisation NAME elsewhere (QGIS). Up to 2026-11-16 this wrote
# QGIS/QGIS3.ini on a Mac too, which QGIS there never reads: the LISFLOOD-FP and ANUGA paths, the
# threads and the enabled plugins written here were ignored, and older values in qgis.org/QGIS3.ini
# (an earlier install's) stayed in force. Seen on Nick's MacBook: the Runner used ~/nd-dam-suite.
QINI="QGIS/QGIS3.ini"
if [ "$OS" = Darwin ]; then
  QINI="qgis.org/QGIS3.ini"
  PROFILES="$HOME/Library/Application Support/QGIS/QGIS3/profiles"
  NCPU="$(sysctl -n hw.perflevel0.physicalcpu 2>/dev/null || sysctl -n hw.ncpu)"
  case "$HERE" in "$HOME/Downloads"*|"$HOME/Desktop"*|"$HOME/Documents"*)
    warn "macOS may stop scripts in Downloads/Desktop/Documents from reading their own folder; if files seem missing, move this folder to your home folder." ;; esac
else
  PROFILES="$HOME/.local/share/QGIS/QGIS3/profiles"; NCPU="$(nproc)"
fi
# --qgis-profiles-path / --root / --sandbox: QGIS's own --profiles-path layout. QGIS 3.34 keeps the
# profiles in <path>/profiles for both --profiles-path <path> and QGIS_CUSTOM_CONFIG_PATH=<path>
# (main.cpp -> QgsUserProfileManager::resolveProfilesFolder: basePath + "/profiles"). Up to
# 2026-11-19 this wrote <path>/QGIS3/profiles, which QGIS opened from the launchers never read: it
# made empty profiles in <path>/profiles instead. The launchers pass it, so QGIS opened from them
# uses these profiles and never the usual ones.
PROFILES_ARG=()
if [ -n "$QGIS_PROFILES_PATH" ]; then
  case "$QGIS_PROFILES_PATH" in "~"/*) QGIS_PROFILES_PATH="$HOME/${QGIS_PROFILES_PATH#"~/"}" ;; /*) ;;
    *) QGIS_PROFILES_PATH="$PWD/$QGIS_PROFILES_PATH" ;; esac
  PROFILES="$QGIS_PROFILES_PATH/profiles"; PROFILES_ARG=(--profiles-path "$QGIS_PROFILES_PATH")
fi
case "$PREFIX" in "~"/*) PREFIX="$HOME/${PREFIX#"~/"}" ;; /*) ;; *) PREFIX="$PWD/$PREFIX" ;; esac
for _n in "$DS_PROFILE" "$DI_PROFILE"; do
  case "$_n" in ""|*/*|.|..) die "profile name '$_n' is not a plain folder name" ;; esac
done
[ "$DS_PROFILE" != "$DI_PROFILE" ] || die "the DamSafety and DamIT sets need different profiles (both are '$DS_PROFILE'): their Processing ids clash"
THREADS="${DAMSUITE_THREADS:-$NCPU}"
DS_DIR="$PROFILES/$DS_PROFILE"; DI_DIR="$PROFILES/$DI_PROFILE"
CONDA_PKGS="$HERE/offline/conda/$P"

locate_conda() {
  CONDA_EXE=""
  # --sandbox builds its envs in its own Miniforge (DIR/miniforge3, or the one DAMSUITE_CONDA /
  # DAMSUITE_MINIFORGE names), never in the conda you already have. With --qgis-env no env is built,
  # so any conda will do: it only runs the given env.
  if [ -n "$SANDBOX" ] && [ -z "$QGIS_ENV" ]; then
    for c in "${DAMSUITE_CONDA:-}" "$MINIFORGE_DIR/bin/conda"; do
      if [ -n "$c" ] && [ -x "$c" ]; then CONDA_EXE="$c"; return; fi
    done
    return 0
  fi
  for c in "${DAMSUITE_CONDA:-}" "$MINIFORGE_DIR/bin/conda" "$(command -v conda 2>/dev/null || true)" \
           "$HOME/miniforge3/bin/conda" "$HOME/miniconda3/bin/conda"; do
    if [ -n "$c" ] && [ -x "$c" ]; then CONDA_EXE="$c"; return; fi
  done
}
locate_conda
# Every env is made and used BY PATH (-p), in <conda base>/envs. Made by name (-n), mamba 2 puts it
# under $MAMBA_ROOT_PREFIX (or a .mambarc root) when one is set - e.g. ~/micromamba/envs on a Mac
# that once had micromamba - while the launchers, the QGIS settings (ANUGA python), `conda
# activate`, --check and the local AIs all look in <conda base>/envs, so none of them found it.
env_prefix() {
  # --sandbox: the local AIs' envs live with the AIs, in DIR/local-ai/envs (the AI installer looks there)
  if [ -n "$SANDBOX" ]; then case "$1" in ndvor|ndheim) echo "$SANDBOX/local-ai/envs/$1"; return ;; esac; fi
  echo "$CONDA_BASE/envs/$1"; }
# env_candidates <name>: other places an env of that name may already be (an older install, a
# mamba root, Miniconda/Anaconda), one per line: $MAMBA_ROOT_PREFIX, the usual roots, then the envs
# conda/mamba registered in ~/.conda/environments.txt. <conda base>/envs/<name> itself is not listed.
env_candidates() {
  local n="$1" r
  for r in "${MAMBA_ROOT_PREFIX:-}" "$HOME/micromamba" "$HOME/.local/share/mamba" "$HOME/miniforge3" \
           "$HOME/mambaforge" "$HOME/miniconda3" "$HOME/anaconda3" "$HOME/opt/anaconda3" "$HOME/.conda"; do
    [ -n "$r" ] && echo "$r/envs/$n"
  done
  if [ -f "$HOME/.conda/environments.txt" ]; then
    grep -E "/$n/?\$" "$HOME/.conda/environments.txt" 2>/dev/null || true
  fi
}
# lock_match <prefix> <lock file>: "<have> <want>": how many of the locked packages are installed
# in that env (conda-meta/<package file name without .conda/.tar.bz2>.json)
lock_match() {
  local pre="$1" url f have=0 want=0
  while read -r url _; do case "$url" in ''|\#*) continue ;; esac
    want=$((want + 1)); f="${url##*/}"; f="${f%.conda}"; f="${f%.tar.bz2}"
    if [ -f "$pre/conda-meta/$f.json" ]; then have=$((have + 1)); fi
  done < "$2"
  echo "$have $want"
}
# env_works <prefix> <lock role>: the role's own check, run in that env (an env whose locked
# packages are all recorded can still have had files replaced, e.g. by pip)
env_works() {
  case "$2" in
    ndqgis)  env PYTHONPATH="$1/share/qgis/python:$1/share/qgis/python/plugins" QT_PLUGIN_PATH="$1/plugins" \
               QGIS_PREFIX_PATH="$1" QT_QPA_PLATFORM=offscreen "$MAMBA" run -p "$1" python -c "import qgis.core" ;;
    ndanuga) "$MAMBA" run -p "$1" python -c "import anuga, gmsh" ;;
    ndbuild) "$MAMBA" run -p "$1" cmake --version ;;
    *)       "$MAMBA" run -p "$1" python -c "import sys" ;;
  esac >/dev/null 2>&1
}
# found_elsewhere <name>: each candidate env that exists and is not <conda base>/envs/<name>
found_elsewhere() {
  local c seen=""
  while IFS= read -r c; do
    [ -n "$c" ] && [ -d "$c/conda-meta" ] || continue
    c="$(cd "$c" && pwd -P)" || continue
    if ! [ "$c" -ef "$(env_prefix "$1")" ]; then
      case "$seen" in *"|$c|"*) continue ;; esac
      seen="$seen|$c|"; echo "$c"
    fi
  done <<EOF_C
$(env_candidates "$1")
EOF_C
}

# ---------------------------------------------------------------------------
if [ "$MODE" = check ]; then
  say "dam suite on $P"
  if [ -n "$CONDA_EXE" ]; then CONDA_BASE="$("$CONDA_EXE" info --base)"; echo "  conda: $CONDA_EXE"
    for e in ndqgis ndanuga ndvor ndheim ndbuild; do
      if [ -L "$CONDA_BASE/envs/$e" ] && [ -d "$CONDA_BASE/envs/$e/conda-meta" ]; then st="present (link to $(readlink "$CONDA_BASE/envs/$e"))"
      elif [ -d "$CONDA_BASE/envs/$e/conda-meta" ]; then st=present; else st=missing; fi
      echo "    env $e: $st"
      found_elsewhere "$e" | while IFS= read -r o; do echo "      another $e at $o"; done
    done
  else echo "  conda: not found"; fi
  echo "  QGIS profiles: $PROFILES$( [ -n "$QGIS_PROFILES_PATH" ] && echo " (QGIS opened with --profiles-path $QGIS_PROFILES_PATH)")"
  L="$PREFIX/bin/lisflood"
  echo "  LISFLOOD-FP: $L $( [ -x "$L" ] && { if ! grep -aq inittm_depth "$L"; then echo UNPATCHED
    elif ! grep -aq "$LF_SGC_MARK" "$L"; then echo 'OLD PATCH (no sub-grid channels: run install-all again to rebuild it)'
    else echo "OK (Runner patch with sub-grid channels$( [ -f "$(dirname "$L")/metal_fv1_kernels.metallib" ] && echo ', Metal GPU back end'))"; fi; } || echo missing)"
  echo "  DamSafety profile ($DS_PROFILE):"; for p in $DS_PLUGINS; do echo "    $p $( [ -d "$DS_DIR/python/plugins/$p" ] && ver_of "$DS_DIR/python/plugins/$p" || echo missing)"; done
  echo "  DamIT profile ($DI_PROFILE):";     for p in $DI_PLUGINS; do echo "    $p $( [ -d "$DI_DIR/python/plugins/$p" ] && ver_of "$DI_DIR/python/plugins/$p" || echo missing)"; done
  if [ -n "$SANDBOX" ]; then
    echo "  sandbox: $SANDBOX (QGIS_CUSTOM_CONFIG_PATH=$QGIS_PROFILES_PATH; . $SANDBOX/env.sh)"
    echo "  Ollama: $(ls "$SANDBOX/local-ai/ollama/bin/ollama" 2>/dev/null || command -v ollama 2>/dev/null || echo 'not installed') (sandbox port $OLLAMA_PORT)"
  else
  echo "  Ollama: $(command -v ollama 2>/dev/null || ls "$HOME/local-ai/ollama/bin/ollama" 2>/dev/null || echo 'not on PATH')"
  fi
  # 2026-12-01: installed.json is what DamIT Desk and other tools read to find this install
  echo "  installed.json: $( [ -f "$PREFIX/installed.json" ] && echo "$PREFIX/installed.json" || echo "not there (a full install writes it)")"
  [ -f "$PREFIX/INSTALLED.txt" ] && { echo; cat "$PREFIX/INSTALLED.txt"; }
  exit 0
fi

# ---------------------------------------------------------------------------
# --only-anuga (2026-12-01): add ANUGA to an install that is already there, and change nothing else.
# Checked here, before anything is written (not even the log): it needs that install, its conda (it never
# installs Miniforge) and its QGIS env, whose python writes the settings. The mode then passes through
# steps 0b, 1 and 2 with every other part turned off, and does its work in step 2b.
# ---------------------------------------------------------------------------
# json_str <installed.json> <key>: the text of one top-level key, read with the shell alone because no python
# is known yet. The file is as write_installed_json makes it (json.dump, indent 2: one "key": "value" per line).
# Empty when the file or the key is not there, or when the value holds a JSON escape (a quote, a backslash, a
# letter outside ASCII), which the shell cannot undo.
json_str() {
  local line v q='"' key
  key="  $q$2$q: $q"
  [ -f "$1" ] || return 0
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in "$key"*)
      v="${line#"$key"}"; v="${v%,}"; v="${v%"$q"}"
      case "$v" in *\\*|*"$q"*) v="" ;; esac
      printf '%s' "$v"; return 0 ;;
    esac
  done < "$1"
}
if [ "$ONLY_ANUGA" = 1 ]; then
  FULL_FIRST="Run the full install first ( bash install-all.sh , with the same --prefix / --sandbox / --root options if you use any), then this again."
  # The conda that install recorded. An install whose Miniforge was placed with DAMSUITE_MINIFORGE or
  # DAMSUITE_CONDA is not found by a call that has neither (a new terminal, DamIT Desk's Install ANUGA button),
  # and a conda on PATH that is not that install's (no ndqgis env in it) may be found instead.
  OA_CONDA="$(json_str "$PREFIX/installed.json" conda_exe)"
  if [ -n "$OA_CONDA" ] && [ -x "$OA_CONDA" ] && [ "$OA_CONDA" != "$CONDA_EXE" ]; then
    if [ -z "$CONDA_EXE" ] || [ ! -d "$("$CONDA_EXE" info --base 2>/dev/null || true)/envs/ndqgis/conda-meta" ]; then
      CONDA_EXE="$OA_CONDA"
    fi
  fi
  [ -n "$CONDA_EXE" ] || die "--only-anuga needs the conda (Miniforge) of the install it adds ANUGA to, and none was found$( [ -n "$SANDBOX" ] && echo " in $MINIFORGE_DIR (or DAMSUITE_CONDA)" || true). It never installs Miniforge. If that install's Miniforge was placed with DAMSUITE_MINIFORGE or DAMSUITE_CONDA, set it again as it was. Otherwise: $FULL_FIRST"
  # `|| true`: a conda that fails here would otherwise end the script with nothing on screen (errexit)
  CONDA_BASE="$("$CONDA_EXE" info --base 2>/dev/null || true)"
  # as step 2: a conda without mamba next to it (Miniconda, Anaconda) means the install used Miniforge in MINIFORGE_DIR
  if [ ! -x "$CONDA_BASE/bin/mamba" ] && [ -x "$MINIFORGE_DIR/bin/conda" ]; then
    CONDA_BASE="$("$MINIFORGE_DIR/bin/conda" info --base 2>/dev/null || true)"
  fi
  if [ -z "$CONDA_BASE" ] || [ ! -x "$CONDA_BASE/bin/mamba" ]; then
    die "--only-anuga: $CONDA_EXE has no mamba next to it and there is no Miniforge in $MINIFORGE_DIR, so no conda env can be built. It never installs Miniforge. $FULL_FIRST"
  fi
  [ -f "$PREFIX/INSTALLED.txt" ] || die "--only-anuga: there is no dam suite install in $PREFIX (no INSTALLED.txt). $FULL_FIRST"
  [ -d "$(env_prefix ndqgis)/conda-meta" ] || die "--only-anuga: the QGIS env of that install is not at $(env_prefix ndqgis) (its python writes the QGIS settings). An install made with --qgis-env gets ANUGA from a full install with --anuga-env DIR; otherwise: $FULL_FIRST"
  # The Runners read the ANUGA python from the QGIS settings. With no settings file where the options point
  # (a forgotten --qgis-profiles-path, --root or profile name) the launchers and the record would be changed
  # and the settings not, and that would still end as a success: stop here, before anything is written.
  if [ ! -f "$DS_DIR/$QINI" ] && [ ! -f "$DI_DIR/$QINI" ]; then
    OA_SAYS="$(json_str "$PREFIX/installed.json" qgis_profiles)"
    if [ -n "$OA_SAYS" ] && [ "$OA_SAYS" != "$PROFILES" ]; then OA_SAYS=" $PREFIX/installed.json says that install's profiles are in $OA_SAYS."; else OA_SAYS=""; fi
    die "--only-anuga: no QGIS settings file of that install is in $PROFILES (looked for $DS_PROFILE/$QINI and $DI_PROFILE/$QINI), so the ANUGA python cannot be written where the Runners read it. Nothing was changed.$OA_SAYS Give the same --qgis-profiles-path / --root / --sandbox and profile-name options as the install."
  fi
  # nothing of these is installed in this mode; off, so steps 0b and 1 ask for no plugin zip and no other file
  DO_DS=0; DO_DI=0; DO_CREST=0; DO_HEIM=0; DO_VOR=0
fi

mkdir -p "$PREFIX/logs"
LOG="$PREFIX/logs/install_$(date +%Y%m%d_%H%M%S).log"
# Mirror everything to the log. Process substitution needs /dev/fd, which a few minimal
# containers do not mount; there the redirect itself kills the shell ("/dev/fd/63: No such
# file or directory"), so probe first and keep going without the log rather than dying for it.
if [ -d /dev/fd ]; then
  exec > >(tee -a "$LOG") 2>&1
else
  LOG="(not written: this system has no /dev/fd)"
  warn "no /dev/fd here, so the install log cannot be written; the output below is all on screen"
fi
say "$STAMP on $P ($OS $ARCH).  Log: $LOG"

# ---------------------------------------------------------------------------
# 0b. plugin zips: a built package has them in plugins/; a git checkout of damit has none
# ---------------------------------------------------------------------------
# Install test 2026-11-21: run from a checkout, every plugin was "no zip for ..." and the install still ended
# "Done, with warnings" (exit 0) with an empty profile. Now the DamIT zips are built from the checkout, and a set
# with no zips stops here, before anything is installed.
DS_ZIPS="$HERE/plugins/damsafety"; DI_ZIPS="$HERE/plugins/damit"
has_zips() { ls "$1"/*_[0-9]*.zip >/dev/null 2>&1; }
CHECKOUT=""; [ -f "$HERE/../scripts/package_plugins.py" ] && [ -d "$HERE/../damit_core" ] && CHECKOUT="$(cd "$HERE/.." && pwd)"
if [ "$DO_DS" = 1 ] && ! has_zips "$DS_ZIPS"; then
  die "no DamSafety plugin zips in $DS_ZIPS. They come only in a package made by tools/make_package.sh (from DWR_Plugins)$( [ -n "$CHECKOUT" ] && echo '; this is a git checkout of damit'). To install the DamIT plugins only, add  --no-damsafety"
fi
if [ "$DO_DI" = 1 ] && ! has_zips "$DI_ZIPS" && [ -n "$CHECKOUT" ]; then
  PYPACK=""
  for c in python3 ${QGIS_ENV:+"$QGIS_ENV/bin/python"} "$MINIFORGE_DIR/bin/python"; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import zipfile' >/dev/null 2>&1; then PYPACK="$c"; break; fi
  done
  [ -n "$PYPACK" ] || die "this is a git checkout of damit with no DamIT plugin zips, and no Python was found to build them. Run:  python3 scripts/package_plugins.py suite_install/plugins/damit  (or install from a package made by tools/make_package.sh)"
  DI_ZIPS="$PREFIX/plugins-from-checkout/damit"
  rm -rf "$DI_ZIPS"; mkdir -p "$DI_ZIPS"
  say "No plugins/damit in this folder (a git checkout): building the DamIT plugin zips from $CHECKOUT"
  "$PYPACK" "$CHECKOUT/scripts/package_plugins.py" "$DI_ZIPS" > "$PREFIX/plugins-from-checkout/package_plugins.log" 2>&1 \
    || die "building the DamIT plugin zips failed: see $PREFIX/plugins-from-checkout/package_plugins.log"
  sed -n 's/^  \(damit_[a-z]*\) v\([^:]*\):.*/    \1 \2/p' "$PREFIX/plugins-from-checkout/package_plugins.log"
fi
if [ "$DO_DI" = 1 ] && ! has_zips "$DI_ZIPS"; then
  die "no DamIT plugin zips in $DI_ZIPS, so nothing would be installed. Use a package made by tools/make_package.sh, or from a git checkout of damit run:  python3 scripts/package_plugins.py suite_install/plugins/damit"
fi

# Install test 2026-11-30: Miniforge's installer refuses a folder with a space ("Cannot install into directories
# with spaces"; the Windows one also refuses ~ and other special characters), e.g. --sandbox "/Volumes/Extreme SSD/sb".
# Checked here, before anything is downloaded or installed, whenever step 2 will install Miniforge: no conda found, or
# one without mamba next to it (Miniconda, Anaconda) and no Miniforge in MINIFORGE_DIR yet (step 2 then installs it).
MF_NEW=0
if [ -z "$CONDA_EXE" ]; then [ -n "$QGIS_ENV" ] || MF_NEW=1
elif [ ! -x "$("$CONDA_EXE" info --base)/bin/mamba" ] && [ ! -x "$MINIFORGE_DIR/bin/conda" ]; then MF_NEW=1; fi
if [ "$MF_NEW" = 1 ]; then
  case "$MINIFORGE_DIR" in
    *" "*)
      EXD="$HOME"; case "$HOME" in *" "*) EXD="/Users/Shared"; [ "$OS" = Darwin ] || EXD="/var/tmp" ;; esac
      HOW="set DAMSUITE_MINIFORGE to a folder that has none (e.g.  DAMSUITE_MINIFORGE=$EXD/dsuite/miniforge3 bash install-all.sh ...)"
      if [ -n "$SANDBOX" ] && [ -z "${DAMSUITE_MINIFORGE:-}" ]; then HOW="run it again with a --sandbox folder that has none (e.g. --sandbox $EXD/dsuite-sb)"; fi
      case "$PLACED" in *--root*) HOW="run it again with a --root folder that has none (e.g. --root $EXD/dsuite-root)" ;; esac
      die "Miniforge (conda) cannot be installed to '$MINIFORGE_DIR': its installer refuses a folder with a space. Nothing has been downloaded or installed. To go on, $HOW." ;;
  esac
fi

# ---------------------------------------------------------------------------
# 1. offline files: use them, or fetch what is missing (pinned + sha256-checked)
# ---------------------------------------------------------------------------
ROLES="ndqgis ndanuga"
# 2026-12-01: --skip-anuga does not ask for the ndanuga packages; --only-anuga asks for nothing else
[ "$SKIP_ANUGA" = 1 ] && ROLES="ndqgis"
[ "$ONLY_ANUGA" = 1 ] && ROLES="ndanuga"
[ $((DO_HEIM + DO_VOR)) -gt 0 ] && ROLES="$ROLES ndvor"
# a locked package's local copy: offline/conda/<P>/<channel subdir>/<file> (noarch kept apart,
# so conda reads each package's own subdir from the file:// URL)
pkg_path() { local u="${1%/*}"; echo "$CONDA_PKGS/${u##*/}/${1##*/}"; }
missing_files() {   # prints each locked file for this platform that is absent, one per line,
  local url name    # as a path relative to this folder
  for r in $ROLES ndbuild; do
    [ -z "$QGIS_ENV" ] || continue     # --qgis-env: no conda env is built, so no package is needed
    # --only-anuga: only the ndanuga packages (not ndbuild), and none when that env is already there
    if [ "${ONLY_ANUGA:-0}" = 1 ]; then
      if [ "$r" != ndanuga ] || [ -d "$(env_prefix ndanuga)/conda-meta" ]; then continue; fi
    fi
    [ -f "$HERE/locks/$P/$r.lock" ] || continue
    while read -r url _ _; do case "$url" in ''|\#*) continue ;; esac
      name="$(pkg_path "$url")"
      if [ ! -f "$name" ]; then echo "${name#"$HERE/"}"; fi
    done < "$HERE/locks/$P/$r.lock"
  done
  # --only-anuga: Miniforge, Ollama and the LISFLOOD-FP source are not needed to add ANUGA
  if [ "${ONLY_ANUGA:-0}" = 1 ]; then return 0; fi
  while read -r pl kind path _; do case "$pl" in ''|\#*) continue ;; esac
    if [ -n "$QGIS_ENV" ]; then case "$kind" in miniforge|lisflood-src) continue ;; ollama) [ $((DO_HEIM + DO_VOR)) -gt 0 ] || continue ;; esac; fi
    if [ "$pl" = "$P" ] && [ "$kind" != ollama-pull ] && [ ! -f "$HERE/$path" ]; then echo "$path"; fi
  done < "$HERE/locks/extra.lock"
}
MISSING="$(missing_files)"
MISS=0; [ -z "$MISSING" ] || MISS="$(printf '%s\n' "$MISSING" | wc -l | tr -d ' ')"
if [ "$MISS" -gt 0 ]; then
  # 2026-11-18: name the files, not only count them. Not every offline file is under offline/:
  # the local AIs' Ollama installer is in damit_ai/offline/, so a copy of offline/ alone from an
  # older package folder leaves it behind.
  say "Missing ($MISS):"
  printf '%s\n' "$MISSING" | sed -n '1,20s/^/  /p'
  if [ "$MISS" -gt 20 ]; then printf '  ... and %s more\n' "$((MISS - 20))"; fi
  # macOS: never download from the installer (as the earlier Mac packages: nothing fetched and run
  # on the Mac by the installer). Fill offline/ with the offline set or download-all.sh first.
  [ "$OS" = Darwin ] && OFFLINE_ONLY=1
  # --only-anuga never fetches (2026-12-01): download-all.sh would get every missing file of every part
  if [ "${ONLY_ANUGA:-0}" = 1 ]; then
    die "$MISS ANUGA package(s) are missing from offline/conda/$P (listed above), so the ndanuga env cannot be built. Nothing was changed. Put them there (unzip offline-$P.zip in this folder, copy offline/conda/$P from the package folder the suite was installed from, or run  bash download-all.sh --platform $P --no-models --no-library  on this or any networked machine: it fetches every installer file and conda package of $P that is missing, the ANUGA packages among them), then run this again."
  fi
  if [ "$OFFLINE_ONLY" = 1 ]; then
    die "$MISS file(s) are missing (listed above). Unzip offline-$P.zip in this folder, copy them (offline/ AND damit_ai/offline/) from an older package folder, or run  bash download-all.sh --platform $P  first (on this or any networked machine; it fetches only what is missing), then run this again."
  fi
  say "$MISS file(s) not in offline/ yet: fetching them (pinned, sha256-checked)."
  # 2026-12-01: download-all.sh takes every lock of the platform and has no option to leave one out
  [ "$SKIP_ANUGA" != 1 ] || echo "  (--skip-anuga skips the build of the ndanuga env; download-all.sh still fetches its packages with the rest)"
  LIBFLAG=""; [ "$DO_VOR" = 1 ] || LIBFLAG="--no-library"
  # models are pulled later by the AI installer itself if offline/models is empty
  bash "$HERE/download-all.sh" --platform "$P" --no-models $LIBFLAG || warn "download-all reported problems (continuing; checked below)"
elif [ "$ONLY_ANUGA" = 1 ]; then
  ok "every ANUGA package that is needed is in offline/ (nothing will be downloaded)"
else
  ok "every installer file is in offline/ (nothing will be downloaded)"
fi

# ---------------------------------------------------------------------------
# 2. conda (Miniforge 26.9.4-2 from offline/miniforge, sha256-checked)
# ---------------------------------------------------------------------------
# envs are built with mamba (in every Miniforge): it installs the locked file:// packages offline,
# which conda 26 itself refuses. A conda without mamba next to it -> use (or install) Miniforge.
if [ -n "$QGIS_ENV" ] && [ -z "$CONDA_EXE" ]; then
  die "--qgis-env needs a conda (Miniforge) to run that env, and none was found (set DAMSUITE_CONDA to its conda)"
fi
if [ -n "$CONDA_EXE" ] && [ ! -x "$("$CONDA_EXE" info --base)/bin/mamba" ]; then
  warn "$CONDA_EXE has no mamba next to it; using Miniforge in $MINIFORGE_DIR instead"
  CONDA_EXE=""; [ -x "$MINIFORGE_DIR/bin/conda" ] && CONDA_EXE="$MINIFORGE_DIR/bin/conda"
fi
if [ -z "$CONDA_EXE" ]; then
  # --only-anuga never installs Miniforge (checked before the log as well; kept here so nothing can let it through)
  [ "$ONLY_ANUGA" = 0 ] || die "--only-anuga: no conda with mamba was found, and it never installs Miniforge. Run the full install first."
  [ -e "$MINIFORGE_DIR" ] && die "$MINIFORGE_DIR exists but has no conda/mamba; move it aside or set DAMSUITE_MINIFORGE to a new folder."
  MFS="$(awk -v p="$P" '!/^#/ && $1==p && $2=="miniforge" {print $3, $5}' "$HERE/locks/extra.lock")"
  MFF="$HERE/${MFS%% *}"; MFH="${MFS##* }"
  [ -f "$MFF" ] || die "No conda found and no Miniforge installer at $MFF."
  [ "$(sha "$MFF")" = "$MFH" ] || die "Miniforge installer failed its sha256 check: $MFF"
  say "Installing Miniforge (checked) to $MINIFORGE_DIR"
  "${SBX_ENV[@]}" bash "$MFF" -b -p "$MINIFORGE_DIR"
  CONDA_EXE="$MINIFORGE_DIR/bin/conda"
else ok "conda: $CONDA_EXE"; fi
CONDA_BASE="$("$CONDA_EXE" info --base)"
MAMBA="$CONDA_BASE/bin/mamba"
[ -x "$MAMBA" ] || die "no mamba in $CONDA_BASE"

# make_env <env name> <lock role>: build the env from the locked packages in offline/conda/<P>
make_env() {
  local name="$1" role="$2" lock="$HERE/locks/$P/$2.lock" spec url want md5 f enc
  if [ -d "$(env_prefix "$name")/conda-meta" ]; then ok "conda env $name already exists (kept)"; return 0; fi
  if [ -n "$QGIS_ENV" ]; then warn "--qgis-env: conda env $name is not built (no env is built with --qgis-env)"; return 1; fi
  if [ -L "$(env_prefix "$name")" ]; then warn "removing the broken link $(env_prefix "$name")"; rm -f "$(env_prefix "$name")"; fi
  [ -f "$lock" ] || { warn "no lock for $role on $P"; return 1; }
  # search first: an env of this name elsewhere that has every locked package is used as it is,
  # through a link <conda base>/envs/<name> -> that env (nothing is moved, copied or deleted).
  # One that differs from the lock is left alone and a fresh one is built. DAMSUITE_REUSE_ENVS=0: never reuse.
  if [ -e "$(env_prefix "$name")" ]; then
    warn "$(env_prefix "$name") exists but is not a conda env (an interrupted build?): move it aside, then run this again"
    return 1
  fi
  if [ "${DAMSUITE_REUSE_ENVS:-1}" != 0 ]; then
    local other m
    while IFS= read -r other; do
      [ -n "$other" ] || continue
      m="$(lock_match "$other" "$lock")"
      if [ "${m% *}" = "${m#* }" ] && ! env_works "$other" "$role"; then
        warn "found an env $name at $other with every locked package, but its check fails (files changed since?): left as it is, not used"
      elif [ "${m% *}" = "${m#* }" ]; then
        mkdir -p "$CONDA_BASE/envs"
        ln -s "$other" "$(env_prefix "$name")" || { warn "could not link $(env_prefix "$name") -> $other"; continue; }
        ok "conda env $name: using the one at $other (all ${m#* } locked packages; linked from $(env_prefix "$name"))"
        return 0
      else
        warn "found an env $name at $other, but it is not the locked build (${m% *} of ${m#* } packages): left as it is, not used"
      fi
    done <<EOF_O
$(found_elsewhere "$name")
EOF_O
  fi
  spec="$(mktemp)"; echo "@EXPLICIT" > "$spec"
  while read -r url want md5; do case "$url" in ''|\#*) continue ;; esac
    f="$(pkg_path "$url")"
    [ -f "$f" ] && [ "$(sha "$f")" = "$want" ] || { warn "package missing or bad sha256: ${url##*/}"; rm -f "$spec"; return 1; }
    enc="$(printf '%s' "$f" | sed 's/%/%25/g; s/ /%20/g; s/#/%23/g')"
    echo "file://$enc#$md5" >> "$spec"
  done < "$lock"
  say "Creating conda env $name from $(($(wc -l < "$spec") - 1)) local packages (no download)"
  "${SBX_ENV[@]}" "$MAMBA" create -y --offline -p "$(env_prefix "$name")" --file "$spec" || { rm -f "$spec"; return 1; }
  rm -f "$spec"
}

say "Conda environments"
ANUGA_SKIPPED=0
if [ "$ONLY_ANUGA" = 1 ]; then
  # --only-anuga: ndqgis is only used, never built here; ndanuga is built below, once QGIS's python (which
  # writes the settings) is known to work
  QP="$(env_prefix ndqgis)"; ANUGA_PREFIX=""
elif [ -n "$QGIS_ENV" ]; then
  QP="$QGIS_ENV"; ok "QGIS env: $QP (--qgis-env: used as it is, nothing built)"
  ANUGA_PREFIX="$ANUGA_ENV"
else
make_env ndqgis ndqgis || die "the QGIS env could not be built"
QP="$(env_prefix ndqgis)"
ANUGA_PREFIX="$(env_prefix ndanuga)"
# 2026-12-01 --skip-anuga: the ndanuga env is not built; one that is already there is still used as it is
# (ANUGA_SKIPPED, set below, is 1 only when there is no env at all: one that is there and does not import is a
# failed check, not a skipped one)
if [ "$SKIP_ANUGA" = 1 ] && [ ! -d "$ANUGA_PREFIX/conda-meta" ]; then ANUGA_PREFIX=""
else make_env ndanuga ndanuga || warn "the ANUGA env could not be built: the ANUGA tier will be off"; fi
fi
qpy() { env PYTHONPATH="$QP/share/qgis/python:$QP/share/qgis/python/plugins" QT_PLUGIN_PATH="$QP/plugins" \
            QGIS_PREFIX_PATH="$QP" PROJ_DATA="$QP/share/proj" GDAL_DATA="$QP/share/gdal" QT_QPA_PLATFORM=offscreen \
            "$MAMBA" run -p "$QP" python "$@"; }
# `mamba run` activates the env. Calling $QP/bin/python directly works on Linux (RPATH $ORIGIN)
# but fails on macOS, where dyld only resolves the QGIS dylibs with the env activated.
qpy -c "import qgis.core" >/dev/null 2>&1 || die "QGIS does not import in env ndqgis$( [ -L "$QP" ] && echo " (a link to $(readlink "$QP")); remove the link with: rm \"$QP\" and run this again to build a fresh one") (see $LOG)"
# oa_same_install <installed.json>: is the install in PREFIX the one whose QGIS settings the options point at?
# Prints the settings files that install recorded and that are not the ones the options give, and returns 3
# then. Anything else (a file that is not what write_installed_json writes) returns 0: nothing to compare.
oa_same_install() {
  qpy - "$1" "$DS_DIR/$QINI" "$DI_DIR/$QINI" <<'PY'
import json, os, sys
path, want = sys.argv[1], sys.argv[2:4]
try:
    with open(path, encoding="utf-8") as fh:
        rec = json.load(fh)
    have = [str(rec["profiles"][key]["settings"]) for key in ("damsafety", "damit")]
except Exception:
    sys.exit(0)
def same(a, b):
    return os.path.normpath(a) == os.path.normpath(b) or os.path.realpath(a) == os.path.realpath(b)
other = [h for h, w in zip(have, want) if h and not same(h, w)]
if other:
    print("\n".join(other))
    sys.exit(3)
PY
}
if [ "$ONLY_ANUGA" = 1 ]; then
  # Two installs on one computer (a normal one and one made with --prefix): the same call without the second
  # one's --qgis-profiles-path or profile names would put its ANUGA python into the first one's QGIS settings.
  # installed.json records where this install's settings are, so that is checked before anything is built.
  if [ -f "$PREFIX/installed.json" ]; then
    OA_RC=0; OA_OTHER="$(oa_same_install "$PREFIX/installed.json" 2>/dev/null)" || OA_RC=$?
    if [ "$OA_RC" = 3 ]; then
      die "--only-anuga: the options point at the QGIS settings $DS_DIR/$QINI and $DI_DIR/$QINI, but $PREFIX/installed.json says this install's are: $(printf '%s' "$OA_OTHER" | tr '\n' ' '). Nothing was changed. Give the same --qgis-profiles-path / --root / --sandbox and profile-name options as the install."
    fi
  fi
  make_env ndanuga ndanuga || die "the ANUGA env could not be built (the reason is above). Nothing else was changed."
  ANUGA_PREFIX="$(env_prefix ndanuga)"
fi
if [ -n "$ANUGA_PREFIX" ]; then
ANUGA_PY="$ANUGA_PREFIX/bin/python"
"$MAMBA" run -p "$ANUGA_PREFIX" python -c "import anuga, gmsh" >/dev/null 2>&1 || { warn "anuga/gmsh do not import in $ANUGA_PREFIX: ANUGA tier off (if that env is left from a build that was stopped, remove the folder and run this again)"; ANUGA_PY=""; }
elif [ "$SKIP_ANUGA" = 1 ]; then ANUGA_PY=""; ANUGA_SKIPPED=1; warn "ANUGA skipped (--skip-anuga): the ANUGA tier is off"
else ANUGA_PY=""; warn "--qgis-env without --anuga-env: ANUGA tier off"; fi

# ---------------------------------------------------------------------------
# 2b. --only-anuga (2026-12-01): the ANUGA python into what is already there, then stop
# ---------------------------------------------------------------------------
# A full install would also replace the plugins (install_set removes each plugin folder), remove and copy
# DamIT Desk again, rewrite every setting (ndsuite/dams_folder among them), copy or build LISFLOOD-FP and run
# the local-AI installers. Adding one engine must do none of that, so this mode writes only: the ANUGA python
# in each QGIS settings file that exists, the NDBREACH_ANUGA_PYTHON value in each launcher that exists, and
# the ANUGA part of INSTALLED.txt and installed.json.

# put_text <file> <text>: <text> becomes the whole content of <file>, which must exist. The text goes first
# into a new file beside it, which proves there is room (a full disk is the likely failure right after a
# 1.7 GB env was built; up to 2026-12-01 the file was emptied first, and a write that then failed left an
# empty launcher). Then it is put into <file> through its own name, so the mode stays and a symlink stays a
# symlink; if that fails the old text is put back. Returns 1 with the file as it was, 2 when even that failed.
put_text() {
  local f="$1" tmp="$1.new.$$" old
  old="$(cat "$f" && printf x)" || return 1
  old="${old%x}"
  if ! printf '%s' "$2" > "$tmp"; then rm -f "$tmp"; return 1; fi
  if cat "$tmp" > "$f"; then rm -f "$tmp"; return 0; fi
  rm -f "$tmp"
  printf '%s' "$old" > "$f" || return 2
  return 1
}
# set_launcher_var <file> <NAME> <value>: give NAME a new value in a launcher this installer wrote, and leave
# everything else as it is. The value was written with printf %q, so it is one shell word: a space inside it
# is backslash-escaped (/a/my\ dir/python), an empty one is '', and it ends at the first space that is neither
# escaped nor quoted. Only that word is replaced. The path is never put into a sed expression (a path may hold
# & | and backslashes). The file is written with put_text. Returns 1, with the file untouched, when it has no
# such variable or cannot be written (2: see put_text).
set_launcher_var() {
  local f="$1" name="$2" new line pad rest out="" hit=0 c q i n nl=$'\n'
  new="$(printf '%q' "$3")"
  [ -f "$f" ] || return 1
  while IFS= read -r line || [ -n "$line" ]; do
    pad=" $line"                         # so NAME= at the start of a line is found like one after a space
    case "$line" in \#*) ;; *)
      case "$pad" in *" $name="*)
        rest="${pad#*" $name="}"; i=0; n=${#rest}; q=""
        while [ "$i" -lt "$n" ]; do
          c="${rest:$i:1}"
          case "$q" in
            "") case "$c" in
                  " "|$'\t') break ;;
                  "\\") i=$((i + 1)) ;;
                  "'") q=s ;;
                  '"') q=d ;;
                  '$') if [ "${rest:$((i + 1)):1}" = "'" ]; then q=a; i=$((i + 1)); fi ;;
                esac ;;
            s) if [ "$c" = "'" ]; then q=""; fi ;;
            d) case "$c" in "\\") i=$((i + 1)) ;; '"') q="" ;; esac ;;
            a) case "$c" in "\\") i=$((i + 1)) ;; "'") q="" ;; esac ;;
          esac
          i=$((i + 1))
        done
        if [ "$i" -gt "$n" ]; then i=$n; fi
        pad="${pad%%" $name="*} $name=$new${rest:$i}"; line="${pad# }"; hit=1 ;;
      esac ;;
    esac
    out="$out$line$nl"
  done < "$f"
  [ "$hit" = 1 ] || return 1
  put_text "$f" "$out"
}
# write_anuga_setting <ini> <set: damsafety|damit>: the ANUGA python in a settings file that exists, and no
# other key (write_settings, the full install's, also sets the plugins, the threads, LISFLOOD-FP and the dams folder)
write_anuga_setting() {
  qpy - "$1" "$2" "$ANUGA_PY" <<'PY'
import sys
from qgis.PyQt.QtCore import QSettings
ini, which, anuga = sys.argv[1:4]
s = QSettings(ini, QSettings.IniFormat)
s.setValue("Processing/Configuration/NDBREACH_ANUGA_PYTHON", anuga)
if which == "damsafety":
    s.setValue("ndsuite/anuga_python", anuga)
s.sync()
if s.status() != QSettings.NoError:
    sys.exit("could not write " + ini)
print("  wrote the ANUGA python in", ini)
PY
}
# set_installed_anuga <INSTALLED.txt> <value>: the "ANUGA python ..." part of its platform line, nothing else
set_installed_anuga() {
  local f="$1" line out="" hit=0 nl=$'\n'
  [ -f "$f" ] || return 1
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in *" | ANUGA python "*" | LISFLOOD-FP "*)
      line="${line%%" | ANUGA python "*} | ANUGA python $2 | LISFLOOD-FP ${line#*" | LISFLOOD-FP "}"; hit=1 ;;
    esac
    out="$out$line$nl"
  done < "$f"
  [ "$hit" = 1 ] || out="$out  ANUGA python $2$nl"
  put_text "$f" "$out"
}
# json_set_anuga <installed.json>: anuga_python and anuga_skipped; every other key stays as it is
json_set_anuga() {
  qpy - "$1" "$ANUGA_PY" <<'PY'
import json, os, sys
path, anuga = sys.argv[1:3]
with open(path, encoding="utf-8") as fh:
    rec = json.load(fh)
if not isinstance(rec, dict):
    sys.exit(path + " does not hold a JSON object")
rec["anuga_python"] = anuga
rec["anuga_skipped"] = False
tmp = path + ".tmp"
try:
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path)
except OSError as e:
    if os.path.isfile(tmp):
        os.remove(tmp)                # no stray installed.json.tmp; the file itself is as it was
    sys.exit("could not write {}: {}".format(path, e))
print("  wrote the ANUGA python in", path)
PY
}
if [ "$ONLY_ANUGA" = 1 ]; then
  [ -n "$ANUGA_PY" ] || die "anuga and gmsh do not import in $ANUGA_PREFIX, so ANUGA was not added and nothing else was changed. If that env is left from a build that was stopped, remove the folder and run this again to build it fresh."
  ok "ANUGA $("$ANUGA_PY" -c 'import anuga,gmsh;print(anuga.__version__,"| gmsh",gmsh.__version__)' 2>/dev/null | tail -n 1 || true) ($ANUGA_PY)"
  say "ANUGA python -> the QGIS settings and launchers that are already there"
  OA_WARN=0; OA_FAIL=""; OA_SET=0
  # the settings first: when none can be written nothing else is touched (the gate before the log already
  # stopped a call that found no settings file at all)
  for OA in "damsafety|$DS_DIR/$QINI" "damit|$DI_DIR/$QINI"; do
    if [ -f "${OA#*|}" ]; then
      if write_anuga_setting "${OA#*|}" "${OA%%|*}"; then OA_SET=$((OA_SET + 1))
      else warn "could not write the ANUGA python in ${OA#*|}"; OA_FAIL="$OA_FAIL ${OA%%|*}"; fi
    else echo "  (no settings file ${OA#*|}: that profile is not installed here, nothing written for it)"; fi
  done
  [ "$OA_SET" -gt 0 ] || die "ANUGA is built and imports ($ANUGA_PY), but that python was written into no QGIS settings file in $PROFILES (see above and $LOG), so the Runners would not find it. The launchers and the record were not changed. Run this again with the same --qgis-profiles-path / --root / --sandbox and profile-name options as the install, or set it in QGIS: Settings > Options > Processing > Providers."
  for OA in "$PREFIX"/open-*-qgis.sh "$PREFIX"/open-*-qgis.command "$PREFIX"/qgis-process-*.sh; do
    [ -f "$OA" ] || continue
    if set_launcher_var "$OA" NDBREACH_ANUGA_PYTHON "$ANUGA_PY"; then ok "$OA"
    else
      # 2026-12-01: a write that fails leaves the file as it was (put_text); only when that failed too (2) may it be damaged
      if [ $? = 2 ]; then warn "$OA could not be written and its old text could not be put back: run the full install to write it again"
      else warn "$OA was not changed (it sets no NDBREACH_ANUGA_PYTHON, or it cannot be written)"; fi
      OA_WARN=1
    fi
  done
  set_installed_anuga "$PREFIX/INSTALLED.txt" "$ANUGA_PY" || { warn "could not write the ANUGA python in $PREFIX/INSTALLED.txt"; OA_WARN=1; }
  if [ -f "$PREFIX/installed.json" ]; then json_set_anuga "$PREFIX/installed.json" || { warn "could not write the ANUGA python in $PREFIX/installed.json"; OA_WARN=1; }
  else warn "no $PREFIX/installed.json (the install is from before 2026-12-01): not written; the next full install writes it"; fi
  # the Runners read the ANUGA python from the QGIS settings: one that could not be written there is an error
  [ -z "$OA_FAIL" ] || die "ANUGA is built and imports ($ANUGA_PY), but that python could not be written into the QGIS settings of:$OA_FAIL (see above and $LOG). Run this again, or set it in QGIS: Settings > Options > Processing > Providers."
  say "ANUGA is installed$( [ "$OA_WARN" = 0 ] || echo ', with warnings (see above)'): $ANUGA_PY"
  echo "  Nothing else was changed. Close QGIS and DamIT Desk if they are open, and open them again with their launchers."
  exit 0
fi

# ---------------------------------------------------------------------------
# 3. plugins (zips in plugins/; Core first so every dependency is in place)
# ---------------------------------------------------------------------------
install_set() {  # install_set <profile dir> <zip folder> <plugin names in order>
  local dest="$1/python/plugins" zdir="$2" p z; shift 2
  mkdir -p "$dest"
  for p in "$@"; do
    # Without `|| true` a missing zip exits `ls` non-zero, pipefail carries that to the
    # assignment, and errexit kills install_set — and, because the function's death
    # propagates to its caller, the whole installer. The plugin list would just stop
    # partway through with no error, and the warning below would never print.
    z="$(ls "$zdir/${p}_"[0-9]*.zip 2>/dev/null | head -1 || true)"
    [ -n "$z" ] || { warn "no zip for $p in $zdir"; continue; }
    rm -rf "${dest:?}/$p"; unzip -q -o "$z" -d "$dest"
    printf '    %-22s %s\n' "$p" "$(ver_of "$dest/$p")"
  done
}
if [ "$DO_DS" = 1 ]; then say "DamSafety plugins -> profile '$DS_PROFILE' (DamSafety Core first)"
  # shellcheck disable=SC2086
  install_set "$DS_DIR" "$DS_ZIPS" $DS_PLUGINS; fi
if [ "$DO_DI" = 1 ]; then say "DamIT plugins -> profile '$DI_PROFILE' (DamIT Core and Catalog first)"
  # shellcheck disable=SC2086
  install_set "$DI_DIR" "$DI_ZIPS" $DI_PLUGINS; fi

# ---------------------------------------------------------------------------
# 4. LISFLOOD-FP 8.3 + Runner patch (shared by both sets)
# ---------------------------------------------------------------------------
LISFLOOD_EXE=""; mkdir -p "$PREFIX/bin"
# a LISFLOOD-FP from before the Runners' sub-grid channels (DamSafety Runner 3.26.0, DamIT Runner
# 0.7.0) has inittm_depth but not the SGC edit; it is rebuilt (or the shipped one copied) rather than
# kept, since the Runners refuse it for a sub-grid-channel run
lf_ok() { [ -x "$1" ] && "$1" -version 2>&1 | grep -qi lisflood && grep -aq inittm_depth "$1" && grep -aq "$LF_SGC_MARK" "$1"; }
# Why there is no LISFLOOD-FP, for the loud warning below (install test 2026-11-21: with --qgis-env from a git
# checkout it blamed a failed check of the shipped binary, but a checkout ships none: lisflood/ is made by
# tools/make_package.sh, and --qgis-env builds no ndbuild env to compile one).
LF_WHY=""
# What each Runner really does with no LISFLOOD-FP (2026-12-01). Up to then the installer said that both
# then run on a built-in engine. That is true of the DamIT Runner only: the DamSafety Runner stops a
# LISFLOOD-FP run (LISFLOOD-FP is its default flood model) with "Set the LISFLOOD-FP executable ... none was
# found on this computer" (its numpy engine is opt-in). Only its Boann models (Boann comes inside DamSafety
# Core) and "Recommended (auto)" run without it, and only where Boann itself can run: on a Mac's GPU, with
# the Boann CPU libraries (a package ships them for Windows only, and only when it was built with MinGW), or
# with a C++ compiler on the computer. With none of those "Recommended (auto)" finds no flood engine.
LF_NONE='a DamSafety Runner run whose flood model is LISFLOOD-FP (the default) stops and asks for the executable (its Boann models and "Recommended (auto)" need no LISFLOOD-FP where Boann can run: a Mac GPU, the Boann CPU libraries shipped for Windows, or a C++ compiler); the DamIT Runner falls back to its slow built-in engine, with a warning'
lf_banner() {  # lf_banner <why>: a warning that is hard to miss, repeated in the summary at the end
  LF_WHY="$1"
  warn "================================================================================"
  warn "NO LISFLOOD-FP INSTALLED: $1"
  warn "DamSafety Runner: a run whose flood model is LISFLOOD-FP (the default) stops and"
  warn "  asks for the executable. Its Boann models and \"Recommended (auto)\" need no"
  warn "  LISFLOOD-FP where Boann can run: a Mac GPU, the Boann CPU libraries shipped"
  warn "  for Windows, or a C++ compiler."
  warn "DamIT Runner: falls back to its slow built-in engine, with a warning."
  warn "To get LISFLOOD-FP: install from a package made by tools/make_package.sh, or pass"
  warn "  --lisflood-exe /path/to/lisflood   (LISFLOOD-FP 8.3 with the Runner patch),"
  warn "or set the LISFLOOD-FP path in the Runner later."
  warn "================================================================================"
}
# LF_KEPT (2026-12-01): with --skip-lisflood, a usable LISFLOOD-FP an earlier install left in PREFIX/bin. Both
# Runners look in <DAMSUITE_PREFIX or ~/dam-suite>/bin when no path is set, so there is one then, and the record
# must not say "not installed".
LF_KEPT=""
if [ "$SKIP_LISFLOOD" = 1 ] && lf_ok "$PREFIX/bin/lisflood"; then
  LF_KEPT="$PREFIX/bin/lisflood"
  warn "LISFLOOD-FP skipped (--skip-lisflood): nothing was copied or built, and no path is written into the settings. The one an earlier install left at $LF_KEPT is still there, and the Runners find it when this is their suite folder (~/dam-suite or DAMSUITE_PREFIX)"
elif [ "$SKIP_LISFLOOD" = 1 ]; then warn "LISFLOOD-FP skipped (--skip-lisflood): $LF_NONE"
else
  if [ -n "$LF_EXE_ARG" ]; then
    LF_EXE_ARG="$(abs_path "$LF_EXE_ARG")"
    if lf_ok "$LF_EXE_ARG"; then LISFLOOD_EXE="$LF_EXE_ARG"; ok "LISFLOOD-FP from --lisflood-exe: $LF_EXE_ARG (used as it is)"
    else warn "--lisflood-exe $LF_EXE_ARG is not a LISFLOOD-FP 8.3 with the Runner patch (it must run with -version and carry inittm_depth and the sub-grid-channel edit); not used"; fi
  fi
  if [ -z "$LISFLOOD_EXE" ] && [ -n "$LFBIN" ] && [ -f "$HERE/lisflood/$LFBIN/lisflood" ]; then
    cp "$HERE/lisflood/$LFBIN/lisflood" "$PREFIX/bin/lisflood"; chmod +x "$PREFIX/bin/lisflood"
    lf_ok "$PREFIX/bin/lisflood" && LISFLOOD_EXE="$PREFIX/bin/lisflood" \
      || { LF_SHIPPED_BAD=1; warn "the shipped LISFLOOD-FP does not run here (it needs glibc 2.38+); building it instead"; }
  fi
  if [ -z "$LISFLOOD_EXE" ] && [ "$REBUILD_LF" = 0 ] && lf_ok "$PREFIX/bin/lisflood"; then LISFLOOD_EXE="$PREFIX/bin/lisflood"; fi
  if [ -z "$LISFLOOD_EXE" ] && [ -x "$PREFIX/bin/lisflood" ] && ! grep -aq "$LF_SGC_MARK" "$PREFIX/bin/lisflood"; then
    say "the LISFLOOD-FP in $PREFIX/bin predates the Runners' sub-grid channels: building it again"; fi
  if [ -z "$LISFLOOD_EXE" ]; then
    SRCZIP="$HERE/offline/lisflood-src/LISFLOOD-FP-8.3.zip"
    PATCHER="$DS_DIR/python/plugins/DamSafety_Runner/scripts/patch_lisflood.py"
    [ -f "$PATCHER" ] || PATCHER="$HERE/lisflood/build/patch_lisflood.py"
    if [ -f "$SRCZIP" ] && make_env ndbuild ndbuild; then
      say "Building LISFLOOD-FP 8.3 with the Runner patch (conda compilers)"
      # An array, not a string: on macOS the patcher sits under
      # "~/Library/Application Support/QGIS/...", and a string split that path at the space
      # ("build_lisflood.sh: unknown option Support/QGIS/..."), so the build never started.
      BARGS=(--conda "$CONDA_EXE" --env ndbuild --out "$PREFIX" --zip "$SRCZIP" --python "$QP/bin/python" --patcher "$PATCHER")
      BUILT="$("${SBX_ENV[@]}" bash "$HERE/lisflood/build/build_lisflood.sh" "${BARGS[@]}" | tail -n 1)" || BUILT=""
      if [ -z "$BUILT" ] && [ "$OS" = Darwin ]; then
        warn "conda clang failed; retrying with Apple's clang (Command Line Tools)"
        BUILT="$("${SBX_ENV[@]}" bash "$HERE/lisflood/build/build_lisflood.sh" "${BARGS[@]}" --apple-clang | tail -n 1)" || BUILT=""
      fi
      if [ -n "$BUILT" ] && [ -x "$BUILT" ]; then
        cp "$BUILT" "$PREFIX/bin/lisflood"; chmod +x "$PREFIX/bin/lisflood"
        # the Metal kernels (built only when Apple's Metal compiler works) are loaded from the
        # folder of the executable
        # (a stale one from an earlier Metal build is removed so the two always match)
        rm -f "$PREFIX/bin/metal_fv1_kernels.metallib"
        if [ -f "$(dirname "$BUILT")/metal_fv1_kernels.metallib" ]; then cp "$(dirname "$BUILT")/metal_fv1_kernels.metallib" "$PREFIX/bin/"
        elif [ "$OS" = Darwin ]; then
          warn "LISFLOOD-FP was built WITHOUT its Metal (GPU) back end: Apple's Metal compiler is missing. With Xcode installed run  xcodebuild -downloadComponent MetalToolchain  then  bash install-all.sh --rebuild-lisflood  (lisflood/build/README.txt)"
        fi
        lf_ok "$PREFIX/bin/lisflood" && LISFLOOD_EXE="$PREFIX/bin/lisflood"
      fi
    fi
    if [ -z "$LISFLOOD_EXE" ] && [ -n "$QGIS_ENV" ]; then
      if [ -n "$LFBIN" ] && [ ! -f "$HERE/lisflood/$LFBIN/lisflood" ]; then
        lf_banner "this folder ships no LISFLOOD-FP ($HERE/lisflood/$LFBIN/lisflood is missing$( [ -n "$CHECKOUT" ] && echo ': a git checkout has none')), and --qgis-env builds no conda env to compile one."
      elif [ "${LF_SHIPPED_BAD:-0}" = 1 ]; then
        lf_banner "the shipped LISFLOOD-FP does not run on this system (it needs glibc 2.38+), and --qgis-env builds no conda env to compile one."
      else
        lf_banner "--qgis-env builds no conda env, so LISFLOOD-FP is not built on $P."
      fi
    elif [ -z "$LISFLOOD_EXE" ]; then
      lf_banner "it could not be built (the build's own messages are above; macOS needs Apple's Command Line Tools:  xcode-select --install )."
    fi
    # 2026-12-01: the shipped binary that does not run here was copied to PREFIX/bin above and stayed there,
    # executable. Both Runners take the first executable in <suite folder>/bin without running it, so they
    # started a program that cannot run instead of doing what the warning above says. It is this run's own
    # copy (never an older LISFLOOD-FP of yours, which the copy had already replaced), so it goes.
    if [ -z "$LISFLOOD_EXE" ] && [ "${LF_SHIPPED_BAD:-0}" = 1 ] && [ -f "$PREFIX/bin/lisflood" ]; then
      rm -f "$PREFIX/bin/lisflood" || warn "could not remove $PREFIX/bin/lisflood, which does not run here: delete it yourself"
    fi
  fi
  [ -n "$LISFLOOD_EXE" ] && ok "LISFLOOD-FP: $LISFLOOD_EXE ($("$LISFLOOD_EXE" -version 2>&1 | grep -o 'LISFLOOD-FP [0-9.]*' | head -1), Runner patch with sub-grid channels$( [ -f "$PREFIX/bin/metal_fv1_kernels.metallib" ] && echo ', Metal GPU back end'))"
fi

# ---------------------------------------------------------------------------
# 5. Absaraka folder, settings, launchers
# ---------------------------------------------------------------------------
RUN="$PREFIX/absaraka-run"
if [ -d "$HERE/absaraka" ]; then
  mkdir -p "$RUN"
  (cd "$HERE/absaraka" && find . -type d -exec mkdir -p "$RUN/{}" \; )
  # The trailing `|| warn` matters: a failing `cp` is the loop body's last command, so its
  # status becomes the loop's and then the pipeline's, and errexit would end the install
  # with nothing on screen. Process substitution is deliberately avoided here — this script
  # already has to cope with hosts that have no /dev/fd (see the logging setup above).
  (cd "$HERE/absaraka" && find . -type f | while IFS= read -r f; do
     [ -e "$RUN/$f" ] || cp -p "$f" "$RUN/$f" || warn "could not copy absaraka/$f"
   done)
  mkdir -p "$RUN/work"
fi

# write_settings <ini> <set: damsafety|damit> <plugins...>
write_settings() {
  local ini="$1" set="$2"; shift 2
  mkdir -p "$(dirname "$ini")"
  qpy - "$ini" "$set" "$ANUGA_PY" "$LISFLOOD_EXE" "$THREADS" "$RUN/Dams" "$STAMP" "${ANUGA_SKIPPED:-0}" "$@" <<'PY'
import os, sys
from qgis.PyQt.QtCore import QSettings
ini, which, anuga, lisflood, threads, dams, stamp, anuga_skipped = sys.argv[1:9]
plugins = sys.argv[9:]
s = QSettings(ini, QSettings.IniFormat)
s.setValue("PythonPlugins/processing", True)
for p in plugins:
    s.setValue("PythonPlugins/" + p, True)
c = "Processing/Configuration/"
def drop_stale(key):
    # --skip-anuga (2026-12-01): a python an earlier install wrote here and whose env is gone is taken out, so
    # "the ANUGA tier is off" is true in the settings too. One that is still on disk is yours and stays.
    old = str(s.value(key, "") or "")
    if anuga_skipped == "1" and old and not os.path.isfile(old):
        s.setValue(key, "")
        print("  took out of the settings the ANUGA python that is no longer there:", old)
if anuga:
    s.setValue(c + "NDBREACH_ANUGA_PYTHON", anuga)
else:
    drop_stale(c + "NDBREACH_ANUGA_PYTHON")
s.setValue(c + "NDBREACH_THREADS", threads)
# written even when empty (= "not set": no LISFLOOD-FP), so an old path never lingers
s.setValue(c + "NDBREACH_LISFLOOD_EXE", lisflood)
if which == "damsafety":
    if anuga:
        s.setValue("ndsuite/anuga_python", anuga)
    else:
        drop_stale("ndsuite/anuga_python")
    s.setValue("ndsuite/lisflood_exe", lisflood)
    s.setValue("ndsuite/dams_folder", dams)
    s.setValue("ndsuite/setup_version", stamp)
else:
    s.setValue(c + "DAMIT_RUN_LISFLOOD_EXE", lisflood)
s.sync()
print("  wrote", ini)
PY
}
mk_launcher() {  # mk_launcher <file> <profile>
  { echo '#!/bin/bash'
    echo "# QGIS 3.34 (conda env $(basename "$QP")) in profile '$2'. Written by $STAMP."
    printf 'export PYTHONPATH=%q\n' "$QP/share/qgis/python:$QP/share/qgis/python/plugins"
    printf 'export QT_PLUGIN_PATH=%q QGIS_PREFIX_PATH=%q\n' "$QP/plugins" "$QP"
    printf 'export PROJ_DATA=%q GDAL_DATA=%q\n' "$QP/share/proj" "$QP/share/gdal"
    printf 'export NDBREACH_ANUGA_MESHER=gmsh NDBREACH_ANUGA_PYTHON=%q NDBREACH_LISFLOOD=%q\n' "$ANUGA_PY" "$LISFLOOD_EXE"
    # --sandbox: anything QGIS starts (a plugin's qgis_process, DamIT Desk) stays in the sandbox's profiles too
    [ -z "$SANDBOX" ] || printf 'export QGIS_CUSTOM_CONFIG_PATH=%q\n' "$QGIS_PROFILES_PATH"
    printf 'exec %q --profile %q' "$QP/bin/qgis" "$2"
    [ ${#PROFILES_ARG[@]} -eq 0 ] || printf ' %q %q' "${PROFILES_ARG[@]}"
    printf ' "$@"\n'; } > "$1"
  chmod +x "$1"
  if [ "$OS" = Darwin ]; then cp "$1" "${1%.sh}.command"; chmod +x "${1%.sh}.command"; fi
}
# mk_pack_builder <file>: the DamSafety offline pack from Terminal, without opening QGIS. It runs
# DamSafety_Data.pack_build from the profile's plugins folder (DamSafety_Core must be importable),
# resumes a stopped build, and then makes the folder the suite data folder (~/.ndsuite/config.json,
# which the plugins read when the profile has no data folder of its own). Usage:
#   build-offline-pack.sh [folder, default ~/ND_Suite_Data] [more pack_build options, e.g. --list]
# The folder may also be given as --out; a relative one is taken from where the script was run
# (it is made absolute before the cd). --list, --verify and --help never change the data folder.
mk_pack_builder() {
  { echo '#!/bin/bash'
    echo "# DamSafety offline pack from Terminal (conda env ndqgis, profile '$DS_PROFILE'). Written by $STAMP."
    echo '# usage: build-offline-pack.sh [folder (default ~/ND_Suite_Data)] [pack_build options]'
    printf '. %q || exit 1\n' "$CONDA_BASE/etc/profile.d/conda.sh"
    printf 'conda activate %q || exit 1\n' "$QP"
    if [ -n "$SANDBOX" ]; then printf 'OUT=%q; ARGS=()\n' "$SANDBOX/ND_Suite_Data"
    else echo 'OUT="$HOME/ND_Suite_Data"; ARGS=()'; fi
    echo 'case "${1:-}" in ""|-*) ;; *) OUT="$1"; shift ;; esac'
    echo 'while [ $# -gt 0 ]; do case "$1" in'
    echo '  --out) [ $# -gt 1 ] && OUT="$2"; shift; [ $# -gt 0 ] && shift ;;'
    echo '  --out=*) OUT="${1#--out=}"; shift ;;'
    echo '  *) ARGS+=("$1"); shift ;;'
    echo 'esac; done'
    echo 'case "$OUT" in "~") OUT="$HOME" ;; "~/"*) OUT="$HOME/${OUT#"~/"}" ;; /*) ;; *) OUT="$PWD/$OUT" ;; esac'
    printf 'cd %q || exit 1\n' "$DS_DIR/python/plugins"
    echo 'unset PYTHONPATH; export PYTHONUNBUFFERED=1'
    printf 'export PROJ_DATA=%q GDAL_DATA=%q\n' "$QP/share/proj" "$QP/share/gdal"
    echo 'KEEP_AWAKE=""; command -v caffeinate >/dev/null 2>&1 && KEEP_AWAKE="caffeinate -i"'
    echo 'echo "Building the offline pack in $OUT (a stopped build picks up where it left off)"'
    echo '$KEEP_AWAKE python -m DamSafety_Data.pack_build --out "$OUT" ${ARGS[@]+"${ARGS[@]}"} || exit 1'
    echo 'case " ${ARGS[*]-} " in *" --list "*|*" --verify "*|*" -h "*|*" --help "*) exit 0 ;; esac'
    # adopt_folder writes ~/.ndsuite/config.json, which is outside a sandbox: there the folder is
    # only reported, and chosen in the DamSafety Setup dialog of the sandbox profile
    if [ -n "$SANDBOX" ]; then echo 'echo "Pack built in $OUT. Sandbox: pick it as the data folder in DamSafety Setup (the suite-wide ~/.ndsuite/config.json is left alone)."'
    else echo 'python -c "import sys, DamSafety_Core.damsuite.suitedata as S; S._qsettings = lambda: None; print(S.adopt_folder(sys.argv[1]))" "$OUT"'; fi
  } > "$1"
  chmod +x "$1"
  if [ "$OS" = Darwin ]; then cp "$1" "${1%.sh}.command"; chmod +x "${1%.sh}.command"; fi
}
say "Settings and launchers"
if [ "$DO_DS" = 1 ]; then
  # shellcheck disable=SC2086
  write_settings "$DS_DIR/$QINI" damsafety $DS_PLUGINS; mk_launcher "$PREFIX/open-damsafety-qgis.sh" "$DS_PROFILE"
  mk_pack_builder "$PREFIX/build-offline-pack.sh"; fi
if [ "$DO_DI" = 1 ]; then
  # shellcheck disable=SC2086
  write_settings "$DI_DIR/$QINI" damit $DI_PLUGINS; mk_launcher "$PREFIX/open-damit-qgis.sh" "$DI_PROFILE"; fi

# qgis_process_profile <profile> <profile dir>: the line a qgis_process launcher needs so DamIT Desk's
# Report step finds that profile's plugins. qgis_process (3.34) has no --profile option and always
# loads the profile named "default" under QGIS_CUSTOM_CONFIG_PATH (or the usual QGIS3 folder), so
# without this it saw neither "damsafety" nor "damit". The launcher points QGIS_CUSTOM_CONFIG_PATH
# at $PREFIX/qgis-process/<profile>, whose profiles/default is a link to the real profile. Only
# the desk's own qgis_process calls see it; QGIS opened with the launchers is unchanged.
qgis_process_profile() {
  local root="$PREFIX/qgis-process/$1"
  [ -d "$2" ] || return 0
  local link="$root/profiles/default"
  mkdir -p "$root/profiles"
  # A real folder there is a profile qgis_process made itself when the link was missing: keep it.
  if [ -e "$link" ] && [ ! -L "$link" ]; then mv "$link" "$link.bak-$(date +%Y%m%d%H%M%S)"; fi
  rm -f "$link"; ln -s "$2" "$link"
  if [ ! -L "$link" ] || [ "$(readlink "$link")" != "$2" ]; then
    warn "Could not link $link to $2: DamIT Desk's Report step will not see the $1 plugins."
    printf '# QGIS_CUSTOM_CONFIG_PATH not set: the link %q was not made\n' "$link"; return 0
  fi
  printf 'export QGIS_CUSTOM_CONFIG_PATH=%q\n' "$root"
}

# qgis_process for one profile (qgis_process has no --profile; it loads the profile named "default" under
# QGIS_CUSTOM_CONFIG_PATH, here the qgis-process/<profile> link folder): DamIT Desk's launchers, and --sandbox's
mk_qgis_process() {  # mk_qgis_process <file> <profile> <profile dir>
  local line; line="$(qgis_process_profile "$2" "$3")"
  { echo '#!/bin/bash'
    echo "# qgis_process (conda env $(basename "$QP")) with the plugins of QGIS profile '$2'. Written by $STAMP."
    printf 'export PYTHONPATH=%q\n' "$QP/share/qgis/python:$QP/share/qgis/python/plugins"
    printf 'export QT_PLUGIN_PATH=%q QGIS_PREFIX_PATH=%q\n' "$QP/plugins" "$QP"
    printf 'export PROJ_DATA=%q GDAL_DATA=%q\n' "$QP/share/proj" "$QP/share/gdal"
    printf 'export NDBREACH_ANUGA_MESHER=gmsh NDBREACH_ANUGA_PYTHON=%q NDBREACH_LISFLOOD=%q\n' "$ANUGA_PY" "$LISFLOOD_EXE"
    echo "$line"
    printf 'exec %q "$@"\n' "$QP/bin/qgis_process"; } > "$1"
  chmod +x "$1"
}
# DamIT Desk (nickdbendickson/damit-desk; Nick, 2026-11-22: the one desk, with a United States and a North Dakota
# profile; DamIT Crest and the North Dakota Crest desk retire into it). It runs on the ndqgis env (Python's standard
# library and pyproj are all it needs) and opens in the browser. Each profile hands off to its own plugin set, in its
# own QGIS profile: US -> the DamIT plugins through qgis-process-damit.sh, ND -> the DWR DamSafety plugins through
# qgis-process-damsafety.sh. Both launchers are written here, outside --sandbox too, and the desk is told where they
# are (DAMSUITE_PREFIX, DAMIT_ND_QGIS_PROCESS), so the desk process itself sets no QGIS_CUSTOM_CONFIG_PATH and one
# desk can switch profiles in Settings. open-damit-desk.sh opens it in the US profile, open-damit-desk-nd.sh in ND.
# damit_catalog/handoff.py (the NID-ID rule the US profile applies) is refreshed from the Catalog plugin zip we just
# installed, so the rule always matches the plugin.
DESK_SRC="$HERE/damit_desk"
if [ "$DO_CREST" = 1 ] && [ -f "$DESK_SRC/app/desktop/run.py" ]; then
  say "DamIT Desk -> $PREFIX/damit_desk"
  rm -rf "$PREFIX/damit_desk"; mkdir -p "$PREFIX/damit_desk"
  cp -R "$DESK_SRC/." "$PREFIX/damit_desk/"
  CAT_ZIP="$(ls "$HERE"/plugins/damit/damit_catalog_*.zip 2>/dev/null | head -1 || true)"
  if [ -n "$CAT_ZIP" ] && unzip -p "$CAT_ZIP" 'damit_catalog/handoff.py' > "$PREFIX/damit_desk/damit_catalog/handoff.py.new" 2>/dev/null \
     && [ -s "$PREFIX/damit_desk/damit_catalog/handoff.py.new" ]; then
    mv "$PREFIX/damit_desk/damit_catalog/handoff.py.new" "$PREFIX/damit_desk/damit_catalog/handoff.py"
  else
    rm -f "$PREFIX/damit_desk/damit_catalog/handoff.py.new"
  fi
  [ "$DO_DI" = 1 ] && mk_qgis_process "$PREFIX/qgis-process-damit.sh" "$DI_PROFILE" "$DI_DIR"
  [ "$DO_DS" = 1 ] && mk_qgis_process "$PREFIX/qgis-process-damsafety.sh" "$DS_PROFILE" "$DS_DIR"
  for DESK_P in us nd; do
    DESK_F="$PREFIX/open-damit-desk$( [ "$DESK_P" = nd ] && echo -nd || true ).sh"
    { echo '#!/bin/bash'
      echo "# DamIT Desk, $( [ "$DESK_P" = nd ] && echo 'North Dakota' || echo 'United States') profile (conda env ndqgis). Written by $STAMP."
      printf '. %q\n' "$CONDA_BASE/etc/profile.d/conda.sh"
      printf 'conda activate %q || exit 1\n' "$QP"
      printf 'cd %q || exit 1\n' "$PREFIX/damit_desk/app/desktop"
      printf 'export PROJ_DATA=%q GDAL_DATA=%q\n' "$QP/share/proj" "$QP/share/gdal"
      printf 'export DAMSUITE_PREFIX=%q DAMIT_ND_QGIS_PROCESS=%q\n' "$PREFIX" "$PREFIX/qgis-process-damsafety.sh"
      echo "export DAMIT_DESK_PROFILE=$DESK_P"
      echo 'exec python run.py "$@"'; } > "$DESK_F"
    chmod +x "$DESK_F"
    if [ "$OS" = Darwin ]; then cp "$DESK_F" "${DESK_F%.sh}.command"; chmod +x "${DESK_F%.sh}.command"; fi
  done
  # the two desks it replaces: their launchers go, so an old desk is not opened by mistake
  rm -f "$PREFIX/open-damit-crest.sh" "$PREFIX/open-damit-crest.command" "$PREFIX/open-nd-crest.sh" "$PREFIX/open-nd-crest.command"
  for OLD in damit_crest nd_crest; do
    [ -d "$PREFIX/$OLD" ] && warn "$PREFIX/$OLD is the retired desk it replaces; delete it when you no longer need it"
  done
  ok "DamIT Desk (open: $PREFIX/open-damit-desk.sh, North Dakota: $PREFIX/open-damit-desk-nd.sh)"
elif [ "$DO_CREST" = 1 ]; then
  warn "no damit_desk/ in the package (make_package.sh --desk <damit-desk checkout>): no desk installed"
fi

if [ -n "$SANDBOX" ]; then
  say "Sandbox: qgis_process launchers and env.sh"
  [ "$DO_DS" = 1 ] && mk_qgis_process "$PREFIX/qgis-process-damsafety.sh" "$DS_PROFILE" "$DS_DIR" && ok "$PREFIX/qgis-process-damsafety.sh"
  [ "$DO_DI" = 1 ] && mk_qgis_process "$PREFIX/qgis-process-damit.sh" "$DI_PROFILE" "$DI_DIR" && ok "$PREFIX/qgis-process-damit.sh"
  { echo "# dam suite sandbox: source this file  ( . $SANDBOX/env.sh ). Written by $STAMP."
    echo "# Everything this install made is in $SANDBOX; to remove it, stop its Ollama and delete the folder."
    printf 'export DAMSUITE_SANDBOX=%q\n' "$SANDBOX"
    printf 'export QGIS_CUSTOM_CONFIG_PATH=%q\n' "$QGIS_PROFILES_PATH"
    printf 'export PATH=%q:"$PATH"\n' "$PREFIX/bin"
    printf 'export NDBREACH_LISFLOOD=%q\n' "$LISFLOOD_EXE"
    printf 'export DAMCHAIN_QGIS_PROFILES=%q\n' "$PROFILES"
    printf '[ ! -f %q ] || . %q\n' "$SANDBOX/local-ai/env.sh" "$SANDBOX/local-ai/env.sh"
  } > "$PREFIX/env.sh"
  ok "$PREFIX/env.sh"
fi

# ---------------------------------------------------------------------------
# 5b. DamIT Desk shortcuts (2026-12-01, recommendation R45: "the installer leaves no DamIT Desk icon")
# ---------------------------------------------------------------------------
# The names, the bundle layout, the identifiers and the icon files are those of the desk's own launcher maker
# (damit-desk bin/install-launcher, for a desk that is not installed by the suite). What they start is not:
# each one runs the suite's launcher (open-damit-desk.sh / open-damit-desk-nd.sh), which activates the conda
# env and sets DAMSUITE_PREFIX, DAMIT_ND_QGIS_PROCESS and DAMIT_DESK_PROFILE; bin/damit-desk does none of that.

# mk_desk_app <folder> <name> <slug> <launcher>: <folder>/<name>.app (macOS). The executable is named after
# the slug: a space in CFBundleExecutable fails on some Macs. An app has no Terminal window, so what the desk
# prints (its address, the one-time launch link, errors) is appended to PREFIX/logs/<slug>.log.
mk_desk_app() {
  local dest="$1/$2.app" slug="$3" icon="" icns="$PREFIX/damit_desk/share/damit-desk.icns"
  mkdir -p "$dest/Contents/MacOS" "$dest/Contents/Resources" || return 1
  if [ -f "$icns" ] && cp "$icns" "$dest/Contents/Resources/damit-desk.icns"; then
    icon="<key>CFBundleIconFile</key><string>damit-desk</string>"
  fi
  cat > "$dest/Contents/Info.plist" <<EOF_PLIST || return 1
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>$2</string>
  <key>CFBundleDisplayName</key><string>$2</string>
  <key>CFBundleIdentifier</key><string>org.damit.$slug</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>CFBundleExecutable</key><string>$slug</string>
  $icon
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>LSUIElement</key><false/>
</dict>
</plist>
EOF_PLIST
  { echo '#!/bin/bash'
    echo "# $2: starts the dam suite's desk launcher. Written by $STAMP."
    printf 'LOG=%q\n' "$PREFIX/logs/$slug.log"
    printf 'mkdir -p %q 2>/dev/null\n' "$PREFIX/logs"
    printf 'if : >> "$LOG" 2>/dev/null; then exec /bin/bash %q >> "$LOG" 2>&1; fi\n' "$4"
    printf 'exec /bin/bash %q\n' "$4"; } > "$dest/Contents/MacOS/$slug" || return 1
  chmod +x "$dest/Contents/MacOS/$slug" || return 1
  # A file from a zip is quarantined; clear it so the first open is not blocked. Finder caches app icons;
  # touching the bundle makes it read the new one. (Both as in the desk's bin/install-launcher.)
  xattr -cr "$dest" 2>/dev/null || true
  touch "$dest" 2>/dev/null || true
}
# mk_desk_entry <folder> <name> <slug> <launcher>: <folder>/<slug>.desktop (Linux), in the style of the desk's
# linux_entry. Terminal=true: the desk is a local server; its terminal shows the address to open and the
# log, and Ctrl+C there closes the desk.
mk_desk_entry() {
  local dest="$1/$3.desktop" exe icon="damit-desk" svg="$PREFIX/damit_desk/share/damit-desk.svg"
  # Exec is quoted so a suite folder with a space still starts. The Desktop Entry spec unescapes a value twice:
  # first as a string (\\ is one backslash), then as a quoted argument (\" \` \$ \\). So in the file " ` and $
  # get two backslashes and a backslash becomes four (2026-12-01: with one level GLib refused the entry, "Key
  # file contains key Exec which has a value that cannot be interpreted"). The path is sed's input, never part
  # of its expression.
  # A % cannot be written at all: GLib looks for the program before it undoes %%, finds none and hides the
  # entry, and a single % starts a field code. No entry is made then; the caller warns and names the launcher.
  case "$4" in *%*) return 1 ;; esac
  mkdir -p "$1" || return 1
  exe=$(printf '%s' "$4" | sed -e 's/\\/\\\\\\\\/g' -e 's/["`$]/\\\\&/g') || return 1
  # the icon by its full path: nothing is copied into ~/.local/share/icons, so --sandbox stays in its folder
  if [ -f "$svg" ]; then icon="$svg"; fi
  cat > "$dest" <<EOF_ENTRY || return 1
[Desktop Entry]
Type=Application
Name=$2
Comment=Dam breach screening, model handoff, and classification. QGIS stays in the background.
Exec="$exe"
Icon=$icon
Terminal=true
Categories=Science;Engineering;
StartupNotify=true
EOF_ENTRY
  chmod +x "$dest" || return 1
}
# desk_shortcuts: one shortcut per desk launcher that exists. Always in the suite folder; also where the
# system looks (~/Applications on macOS, the applications folder under XDG_DATA_HOME on Linux) unless
# --sandbox (nothing is written outside its folder), --root or --no-shortcuts. Sets DESK_SHORTCUTS (each one
# made, a path per line), DESK_SHORTCUT_DIR (the system folder used, or empty), DESK_IN_MENU (how many were
# made in that folder, so the closing text claims none that failed) and DESK_NOT_MADE (how many failed). Never
# fatal: one that cannot be made is a warning.
desk_shortcuts() {
  local slug name d made nl=$'\n'
  DESK_SHORTCUTS=""; DESK_SHORTCUT_DIR=""; DESK_IN_MENU=0; DESK_NOT_MADE=0
  if [ -z "$SANDBOX" ] && [ "$NO_SHORTCUTS" != 1 ]; then
    if [ "$OS" = Darwin ]; then DESK_SHORTCUT_DIR="$HOME/Applications"
    else
      # XDG_DATA_HOME counts only when it is an absolute path (the XDG base directory rule)
      case "${XDG_DATA_HOME:-}" in /*) DESK_SHORTCUT_DIR="${XDG_DATA_HOME%/}/applications" ;; *) DESK_SHORTCUT_DIR="$HOME/.local/share/applications" ;; esac
    fi
  fi
  for slug in damit-desk damit-desk-nd; do
    [ -f "$PREFIX/open-$slug.sh" ] || continue
    name="DamIT Desk"; if [ "$slug" = damit-desk-nd ]; then name="DamIT Desk (North Dakota)"; fi
    for d in "$PREFIX" "$DESK_SHORTCUT_DIR"; do
      [ -n "$d" ] || continue
      if [ "$OS" = Darwin ]; then made="$d/$name.app"; mk_desk_app "$d" "$name" "$slug" "$PREFIX/open-$slug.sh" || made=""
      else made="$d/$slug.desktop"; mk_desk_entry "$d" "$name" "$slug" "$PREFIX/open-$slug.sh" || made=""; fi
      if [ -n "$made" ]; then
        DESK_SHORTCUTS="$DESK_SHORTCUTS$made$nl"
        if [ "$d" != "$PREFIX" ]; then DESK_IN_MENU=$((DESK_IN_MENU + 1)); fi
      else DESK_NOT_MADE=$((DESK_NOT_MADE + 1)); warn "could not make the DamIT Desk shortcut for '$name' in $d (open the desk with $PREFIX/open-$slug.sh)"; fi
    done
  done
  if [ "$OS" != Darwin ] && [ -n "$DESK_SHORTCUT_DIR" ] && command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$DESK_SHORTCUT_DIR" >/dev/null 2>&1 || true
  fi
  return 0
}
DESK_SHORTCUTS=""; DESK_SHORTCUT_DIR=""; DESK_IN_MENU=0; DESK_NOT_MADE=0
if [ "$DO_CREST" = 1 ] && { [ -f "$PREFIX/open-damit-desk.sh" ] || [ -f "$PREFIX/open-damit-desk-nd.sh" ]; }; then
  say "DamIT Desk shortcuts"
  desk_shortcuts || warn "the DamIT Desk shortcuts could not be made (open the desk with $PREFIX/open-damit-desk.sh)"
  while IFS= read -r DESK_S; do [ -z "$DESK_S" ] || ok "$DESK_S"; done <<EOF_S
$DESK_SHORTCUTS
EOF_S
fi

# ---------------------------------------------------------------------------
# 6. the local AIs (damit_ai's own installers; envs + Ollama + models from offline/)
# ---------------------------------------------------------------------------
AI_OK=""
# --sandbox: the AIs' folders are in the sandbox (Linux; the macOS ones were turned off above)
AI_HOME="$HOME/local-ai"; VOR_LIB="$HOME/Vor/library"
# shellcheck disable=SC2088  # a literal ~ for display
tildify() { case "$1" in "$HOME"/*) echo "~/${1#"$HOME"/}" ;; *) echo "$1" ;; esac; }
if [ -n "$SANDBOX" ]; then AI_HOME="$SANDBOX/local-ai"; VOR_LIB="$SANDBOX/Vor/library"; fi
if [ $((DO_HEIM + DO_VOR)) -gt 0 ]; then
  say "Local AIs (Heim $( [ "$DO_HEIM" = 1 ] && echo on || echo off), vor $( [ "$DO_VOR" = 1 ] && echo on || echo off))"
  # both AIs reuse these envs when they exist, so they come from the locked local packages
  [ "$DO_VOR" = 1 ] && { make_env ndvor ndvor || warn "ndvor env not built from offline/ (the AI installer will try conda-forge)"; }
  [ "$DO_HEIM" = 1 ] && { make_env ndheim ndvor || warn "ndheim env not built from offline/ (the AI installer will try conda-forge)"; }
  if [ -d "$HERE/damit_ai/offline/models/manifests" ]; then
    mkdir -p "$AI_HOME/models"
    cp -R -n "$HERE/damit_ai/offline/models/." "$AI_HOME/models/" 2>/dev/null || true
    ok "models copied to $(tildify "$AI_HOME")/models (no pull needed)"
  fi
  if [ "$DO_VOR" = 1 ] && [ -d "$HERE/damit_ai/offline/Vor/library" ]; then
    mkdir -p "$VOR_LIB"
    cp -R -n "$HERE/damit_ai/offline/Vor/library/." "$VOR_LIB/" 2>/dev/null || true
    ok "reference library copied to $(tildify "$VOR_LIB")"
  fi
  # install test 2026-11-18: Vor came up with nothing to search. The library is not in the zip; it
  # comes from download-all (offline/Vor) or fetch_asdso.py, and is indexed with `vor ingest`.
  if [ "$DO_VOR" = 1 ] && ! find "$VOR_LIB" -type f \( -iname '*.pdf' -o -iname '*.md' \) 2>/dev/null | grep -q .; then
    warn "Vor's library ($(tildify "$VOR_LIB")) is empty, so Vor has nothing to search yet. Get the public reference set with:  python3 $HERE/damit_ai/vor/fetch_asdso.py --catalog  (or bash download-all.sh, which puts it in offline/), then run:  vor ingest"
  fi
  export CONDA_EXE
  if [ "$OS" = Linux ]; then
    AIF=(); [ "$DO_HEIM" = 1 ] || AIF=(--no-heim); [ "$DO_VOR" = 1 ] || AIF=(--no-vor)
    # an array, so a sandbox path with a space stays one argument
    [ -z "$SANDBOX" ] || AIF+=("--prefix=$SANDBOX" "--ollama-port=$OLLAMA_PORT")
    [ -n "$SANDBOX" ] || [ -z "$OLLAMA_PORT" ] || AIF+=("--ollama-port=$OLLAMA_PORT")
    if PATH="$CONDA_BASE/bin:$PATH" bash "$HERE/damit_ai/install-local-ai-linux.sh" ${AIF[@]+"${AIF[@]}"}; then AI_OK=yes
    else warn "local AI setup failed (the plugin sets are installed anyway); re-run: bash damit_ai/install-local-ai-linux.sh"; fi
  else
    command -v zsh >/dev/null 2>&1 || die "zsh is needed for the macOS AI installers"
    AI_OK=yes
    [ "$DO_HEIM" = 1 ] && { PATH="$CONDA_BASE/bin:$PATH" zsh "$HERE/damit_ai/heim/setup-local-heim.sh" \
      || { AI_OK=""; warn "Heim setup failed; re-run: zsh damit_ai/heim/setup-local-heim.sh"; }; }
    [ "$DO_VOR" = 1 ] && { PATH="$CONDA_BASE/bin:$PATH" zsh "$HERE/damit_ai/vor/setup-vor.zsh" \
      || { AI_OK=""; warn "vor setup failed; re-run: zsh damit_ai/vor/setup-vor.zsh"; }; }
  fi
fi

# ---------------------------------------------------------------------------
# 7. self-check + record
# ---------------------------------------------------------------------------
say "Self-check"
FAIL=0
# `|| true`: if that python exits non-zero the discarded stderr plus pipefail would end
# the install right here, with every plugin in place but no INSTALLED.txt, no "Done" and
# nothing on screen. The case below is what should report it.
QV="$(qpy -c 'import qgis.core as q, numpy; print(q.Qgis.QGIS_VERSION, "| numpy", numpy.__version__)' 2>/dev/null | tail -n 1 || true)"
case "$QV" in 3.34.*) ok "QGIS $QV" ;; *) warn "QGIS 3.34 does not import"; FAIL=1 ;; esac
[ -n "$ANUGA_PY" ] && ok "ANUGA $("$ANUGA_PY" -c 'import anuga,gmsh;print(anuga.__version__,"| gmsh",gmsh.__version__)' 2>/dev/null | tail -n 1)"
# 2026-12-01: left out on purpose (--skip-anuga) is not a failed check, as with --skip-lisflood below. An
# ndanuga env that is there and does not import is one (ANUGA_SKIPPED is 0 then), --skip-anuga or not.
[ -n "$ANUGA_PY" ] || [ "$ANUGA_SKIPPED" = 1 ] || { warn "no ANUGA tier"; FAIL=1; }
[ -n "$LISFLOOD_EXE" ] || [ "$SKIP_LISFLOOD" = 1 ] || FAIL=1
MISSING_PLUGINS=""
chk() { local dir="$1" p; shift; for p in "$@"; do
  if [ -f "$dir/python/plugins/$p/metadata.txt" ]; then ok "$p $(ver_of "$dir/python/plugins/$p")"
  else warn "$p missing"; FAIL=1; MISSING_PLUGINS="$MISSING_PLUGINS $p"; fi; done; }
# shellcheck disable=SC2086
[ "$DO_DS" = 1 ] && chk "$DS_DIR" $DS_PLUGINS
# shellcheck disable=SC2086
[ "$DO_DI" = 1 ] && chk "$DI_DIR" $DI_PLUGINS
if [ $((DO_HEIM + DO_VOR)) -gt 0 ]; then [ -n "$AI_OK" ] && ok "local AIs installed" || FAIL=1; fi

# write_kit: PREFIX/kit, replaced as a whole by every full install (2026-12-01). A copy of the locks (all
# platforms, small text: which files, with their sha256), VERSION, and the shipped LISFLOOD-FP of this
# platform when the package has one (Linux; macOS builds its own). That is enough to put LISFLOOD-FP back
# without the package folder. It is not enough to add ANUGA: the conda packages are not copied (hundreds of
# MB), and neither is the installer; installed.json's package_dir says where both were.
write_kit() {
  local kit="$PREFIX/kit" f
  rm -rf "${PREFIX:?}/kit" || return 1
  mkdir -p "$kit" || return 1
  cp -R "$HERE/locks" "$kit/locks" || return 1
  if [ -f "$HERE/VERSION" ]; then cp "$HERE/VERSION" "$kit/VERSION" || return 1; fi
  if [ -n "$LFBIN" ] && [ -f "$HERE/lisflood/$LFBIN/lisflood" ]; then
    mkdir -p "$kit/lisflood" || return 1
    cp -R "$HERE/lisflood/$LFBIN" "$kit/lisflood/$LFBIN" || return 1
    # its licence texts go with the binary (GPL-3, see lisflood/README.txt)
    for f in LICENSE LICENCE-3RD-PARTY.txt README.txt; do
      if [ -f "$HERE/lisflood/$f" ]; then cp "$HERE/lisflood/$f" "$kit/lisflood/$f" || return 1; fi
    done
  fi
  { echo "dam suite kit. Written by $STAMP on $(date); every full install replaces this folder."
    echo "A copy of locks/ (the pinned files of every platform, with their sha256), VERSION and, when the package had"
    echo "one for this platform, the shipped LISFLOOD-FP 8.3 with the Runner patch in lisflood/<platform>/."
    echo "Adding ANUGA still needs the package folder (install-all and offline/conda): ../installed.json names it (package_dir)."
  } > "$kit/README.txt" || return 1
}
# write_installed_json: PREFIX/installed.json, schema 1 (2026-12-01): what this install put where, for DamIT
# Desk's Install LISFLOOD-FP / Install ANUGA buttons and other tools, which had to read the install log and the
# launchers for it. Written by the QGIS env's python, a real JSON writer (a path may hold quotes and
# backslashes); every value goes in as key=value. A launcher or the desk is named only when it is on disk.
# lisflood_platform is the folder name under lisflood/ in the package and the kit (linux-x64; empty on macOS,
# which ships none): it is not the same word as platform (linux-64), which names offline/conda/<platform>.
# lisflood_exe is also filled when --skip-lisflood left an earlier install's usable one in place (LF_KEPT).
write_installed_json() {
  local f a ds=0 di=0 dsl="" dil="" dsq="" diq="" desk="" du="" dn="" anuga_env="" askip=0
  local args=()
  if [ -f "$DS_DIR/python/plugins/DamSafety_Core/metadata.txt" ]; then ds=1; fi
  if [ -f "$DI_DIR/python/plugins/damit_core/metadata.txt" ]; then di=1; fi
  f="$PREFIX/open-damsafety-qgis.sh";    if [ -f "$f" ]; then dsl="$f"; fi
  f="$PREFIX/open-damit-qgis.sh";        if [ -f "$f" ]; then dil="$f"; fi
  f="$PREFIX/qgis-process-damsafety.sh"; if [ -f "$f" ]; then dsq="$f"; fi
  f="$PREFIX/qgis-process-damit.sh";     if [ -f "$f" ]; then diq="$f"; fi
  if [ -f "$PREFIX/damit_desk/app/desktop/run.py" ]; then desk="$PREFIX/damit_desk"; fi
  f="$PREFIX/open-damit-desk.sh";        if [ -f "$f" ]; then du="$f"; fi
  f="$PREFIX/open-damit-desk-nd.sh";     if [ -f "$f" ]; then dn="$f"; fi
  # where the ndanuga env is, or would be built by --only-anuga (empty with --qgis-env and no --anuga-env)
  if [ -n "$ANUGA_ENV" ]; then anuga_env="$ANUGA_ENV"; elif [ -z "$QGIS_ENV" ]; then anuga_env="$(env_prefix ndanuga)"; fi
  if [ -z "$ANUGA_PY" ] && [ "${ANUGA_SKIPPED:-0}" = 1 ]; then askip=1; fi
  while IFS= read -r a; do if [ -n "$a" ]; then args+=("shortcut=$a"); fi; done <<EOF_J
$DESK_SHORTCUTS
EOF_J
  qpy - "$PREFIX/installed.json" "stamp=$STAMP" "platform=$P" "prefix=$PREFIX" "package_dir=$HERE" \
    "kit_dir=$KIT_DIR" "conda_exe=$CONDA_EXE" "conda_base=$CONDA_BASE" "mamba=$MAMBA" "qgis_env=$QP" \
    "anuga_env=$anuga_env" "anuga_python=$ANUGA_PY" "anuga_skipped=$askip" "lisflood_exe=${LISFLOOD_EXE:-${LF_KEPT:-}}" \
    "lisflood_skipped=$SKIP_LISFLOOD" "lisflood_why=$LF_WHY" "lisflood_platform=${LFBIN:-}" "qgis_profiles=$PROFILES" \
    "qgis_profiles_path=$QGIS_PROFILES_PATH" "sandbox=$SANDBOX" \
    "damsafety.name=$DS_PROFILE" "damsafety.dir=$DS_DIR" "damsafety.installed=$ds" \
    "damsafety.settings=$DS_DIR/$QINI" "damsafety.qgis_launcher=$dsl" "damsafety.qgis_process=$dsq" \
    "damit.name=$DI_PROFILE" "damit.dir=$DI_DIR" "damit.installed=$di" \
    "damit.settings=$DI_DIR/$QINI" "damit.qgis_launcher=$dil" "damit.qgis_process=$diq" \
    "desk.dir=$desk" "desk.launcher_us=$du" "desk.launcher_nd=$dn" ${args[@]+"${args[@]}"} <<'PY'
import datetime, json, os, sys
path = sys.argv[1]
pairs = [a.split("=", 1) for a in sys.argv[2:] if "=" in a]
v = dict(pairs)
def g(key):
    return v.get(key, "")
def yes(key):
    return v.get(key) == "1"
def profile(key):
    return dict(name=g(key + ".name"), dir=g(key + ".dir"), installed=yes(key + ".installed"),
                settings=g(key + ".settings"), qgis_launcher=g(key + ".qgis_launcher"),
                qgis_process=g(key + ".qgis_process"))
rec = dict(
    schema=1, stamp=g("stamp"),
    installed_at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    platform=g("platform"), prefix=g("prefix"), package_dir=g("package_dir"), kit_dir=g("kit_dir"),
    conda_exe=g("conda_exe"), conda_base=g("conda_base"), mamba=g("mamba"), qgis_env=g("qgis_env"),
    anuga_env=g("anuga_env"), anuga_python=g("anuga_python"), anuga_skipped=yes("anuga_skipped"),
    lisflood_exe=g("lisflood_exe"), lisflood_skipped=yes("lisflood_skipped"), lisflood_why=g("lisflood_why"),
    lisflood_platform=g("lisflood_platform"),
    qgis_profiles=g("qgis_profiles"), qgis_profiles_path=g("qgis_profiles_path"),
    profiles=dict(damsafety=profile("damsafety"), damit=profile("damit")),
    desk=dict(dir=g("desk.dir"), launcher_us=g("desk.launcher_us"), launcher_nd=g("desk.launcher_nd")),
    shortcuts=[val for key, val in pairs if key == "shortcut"],
    sandbox=g("sandbox"))
tmp = path + ".tmp"
try:
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path)
except OSError as e:
    if os.path.isfile(tmp):
        os.remove(tmp)                # no stray installed.json.tmp
    sys.exit("could not write {}: {}".format(path, e))
PY
}
# Neither is fatal: an install that works is not undone for its record. NOT_MADE names what could not be
# written, for one line under "Done" (the self-check's "all checks passed" is about the engines and plugins).
KIT_DIR=""; IJ_OK=0; NOT_MADE=""
if write_kit; then KIT_DIR="$PREFIX/kit"; ok "kit: $KIT_DIR (locks$( [ -d "$PREFIX/kit/lisflood" ] && echo ', the shipped LISFLOOD-FP' || true))"
else warn "the kit folder $PREFIX/kit could not be written (the install itself is not affected)"; NOT_MADE="$NOT_MADE, the kit folder"; fi
if write_installed_json; then IJ_OK=1; ok "installed.json: $PREFIX/installed.json"
else warn "$PREFIX/installed.json could not be written (the install itself is not affected; DamIT Desk then finds less by itself)"; NOT_MADE="$NOT_MADE, installed.json"; fi
[ "$DESK_NOT_MADE" = 0 ] || NOT_MADE="$NOT_MADE, $DESK_NOT_MADE DamIT Desk shortcut(s)"
# what INSTALLED.txt says for an engine that is not there (2026-12-01: "LISFLOOD-FP built-in engine" was untrue
# for the DamSafety Runner, which has no built-in engine unless it is asked for)
ANUGA_REC="${ANUGA_PY:-none}"; if [ -z "$ANUGA_PY" ] && [ "$ANUGA_SKIPPED" = 1 ]; then ANUGA_REC="none (skipped)"; fi
LF_REC="${LISFLOOD_EXE:-not installed}"; if [ "$SKIP_LISFLOOD" = 1 ]; then LF_REC="not installed (skipped)"; fi
if [ -n "$LF_KEPT" ]; then LF_REC="skipped (the one from an earlier install is still at $LF_KEPT)"; fi

{ echo "Installed by $STAMP on $(date)"
  if [ -f "$HERE/plugins/VERSIONS.md" ]; then grep -E '^Source|^- ' "$HERE/plugins/VERSIONS.md" | head -4 || true; fi
  echo "  platform $P | QGIS ${QV:-?} | ANUGA python $ANUGA_REC | LISFLOOD-FP $LF_REC"
  [ -z "$LF_WHY" ] || echo "  NO LISFLOOD-FP: $LF_WHY"
  [ -n "$LISFLOOD_EXE$LF_KEPT" ] || echo "  Without LISFLOOD-FP: $LF_NONE."
  [ -z "$MISSING_PLUGINS" ] || echo "  NOT INSTALLED:$MISSING_PLUGINS"
  [ "$DO_DS" = 1 ] && echo "  DamSafety -> profile $DS_PROFILE  (open: $PREFIX/open-damsafety-qgis.sh)"
  [ "$DO_DI" = 1 ] && echo "  DamIT     -> profile $DI_PROFILE  (open: $PREFIX/open-damit-qgis.sh)"
  [ -f "$PREFIX/open-damit-desk.sh" ] && echo "  DamIT Desk, United States     (open: $PREFIX/open-damit-desk.sh)"
  [ -f "$PREFIX/open-damit-desk-nd.sh" ] && echo "  DamIT Desk, North Dakota      (open: $PREFIX/open-damit-desk-nd.sh)"
  if [ -n "$DESK_SHORTCUTS" ]; then
    while IFS= read -r DESK_S; do [ -z "$DESK_S" ] || echo "  DamIT Desk shortcut           $DESK_S"; done <<EOF_S
$DESK_SHORTCUTS
EOF_S
  fi
  [ -f "$PREFIX/build-offline-pack.sh" ] && echo "  DamSafety offline pack        (build: $PREFIX/build-offline-pack.sh)"
  # only the one this run wrote: an older file that could not be replaced is not named as this install's
  [ "$IJ_OK" = 1 ] && echo "  installed.json (for DamIT Desk and other tools): $PREFIX/installed.json"
  if [ -n "$SANDBOX" ]; then
    echo "  SANDBOX: everything is in $SANDBOX (QGIS profiles in $PROFILES)"
    echo "    use it:    . $SANDBOX/env.sh   (or the launchers above; qgis_process: $SANDBOX/qgis-process-<profile>.sh)"
    if [ -f "$SANDBOX/local-ai/ollama-serve.pid" ]; then echo "    remove it: stop its Ollama (kill \$(cat $SANDBOX/local-ai/ollama-serve.pid)), then delete $SANDBOX"
    else echo "    remove it: delete $SANDBOX"; fi
  fi
  true; } > "$PREFIX/INSTALLED.txt"

if [ -n "$MISSING_PLUGINS" ]; then
  cat "$PREFIX/INSTALLED.txt"
  die "not installed:$MISSING_PLUGINS. The install is NOT complete (see above and $LOG)."
fi
say "Done$( [ "$FAIL" = 0 ] && echo ': all checks passed.' || echo ", with warnings (see above and $LOG).")"
# 2026-12-01: what is never fatal is still said once more here, so "all checks passed" does not hide it
[ -z "$NOT_MADE" ] || warn "not written (the warnings are above; the install itself works): ${NOT_MADE#, }"
cat "$PREFIX/INSTALLED.txt"
cat <<EOF

  Open one profile at a time with its launcher$( [ "$OS" = Darwin ] && echo ' (or double-click the .command file)').
  Absaraka run folder: $RUN     Check later:  bash install-all.sh --check
EOF
# 2026-12-01 (R45): say where the DamIT Desk shortcuts are
# (from what was made, DESK_IN_MENU, not from the folder that was tried)
if [ -n "$DESK_SHORTCUTS" ]; then
  if [ "$OS" = Darwin ]; then
    echo "  DamIT Desk: the apps \"DamIT Desk\" and \"DamIT Desk (North Dakota)\" are in $( [ "$DESK_IN_MENU" -gt 0 ] && echo "$DESK_SHORTCUT_DIR and in " || true)$PREFIX"
  elif [ "$DESK_IN_MENU" -gt 0 ]; then
    echo "  DamIT Desk: \"DamIT Desk\" and \"DamIT Desk (North Dakota)\" are in the application menu (each opens a terminal for the desk; Ctrl+C there closes it)"
  else
    echo "  DamIT Desk: its menu entries damit-desk.desktop and damit-desk-nd.desktop are in $PREFIX (none was put in the application menu)"
  fi
fi
if [ -z "$ANUGA_PY" ] && [ "$ANUGA_SKIPPED" = 1 ] && [ -z "$QGIS_ENV" ]; then
  # the whole call: --only-anuga finds this install only with every option that places it
  if [ -n "$SANDBOX" ]; then OA_HINT="--sandbox $(printf '%q' "$SANDBOX")"
  else
    OA_HINT="--prefix $(printf '%q' "$PREFIX")"
    [ -z "$QGIS_PROFILES_PATH" ] || OA_HINT="$OA_HINT --qgis-profiles-path $(printf '%q' "$QGIS_PROFILES_PATH")"
  fi
  [ "$DS_PROFILE" = damsafety ] || OA_HINT="$OA_HINT --damsafety-profile $(printf '%q' "$DS_PROFILE")"
  [ "$DI_PROFILE" = damit ] || OA_HINT="$OA_HINT --damit-profile $(printf '%q' "$DI_PROFILE")"
  echo "  ANUGA was skipped. To add it later, with nothing else changed:  bash install-all.sh $OA_HINT --only-anuga"
fi
[ "$OS" = Linux ] && cat <<'EOF'
  If QGIS will not open on Linux ("could not load the Qt platform plugin xcb"), install once:
    openSUSE:      sudo zypper install Mesa-libGL1 libxcb-cursor0 xcb-util-wm xcb-util-image xcb-util-keysyms xcb-util-renderutil libxkbcommon-x11-0
    Debian/Ubuntu: sudo apt install libgl1 libxcb-cursor0 libxkbcommon-x11-0 libxcb-xinerama0
EOF
exit 0
