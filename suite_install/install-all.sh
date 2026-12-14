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
#   options: --no-damsafety --no-damit --no-crest (no desk) --no-ai --no-heim --no-vor --skip-lisflood --rebuild-lisflood
#
#   ANUGA (the ndanuga env, the biggest after QGIS) can be left out and added later:
#     --skip-anuga              everything as usual but no ndanuga env (none of its packages downloaded,
#                               nothing built); the Runners' ANUGA tier is off, as with --qgis-env and no
#                               --anuga-env
#     --only-anuga              only build ndanuga in the Miniforge of an install already made with the same
#                               --prefix / --sandbox / --root / --qgis-profiles-path / profile options, and
#                               point that install's Runner settings and launchers at it; nothing else is
#                               installed. Stops if that install (its conda, ndqgis env and a Runner plugin)
#                               is not there. --offline works as usual. Not with --skip-anuga, nor with
#                               --qgis-env / --anuga-env.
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
#                               unless --ai is given after it.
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
SKIP_ANUGA=0; ONLY_ANUGA=0
# PLACE_ARGS: the options that say where an install is, as given: --skip-anuga's summary repeats them in the
# --only-anuga command that adds ANUGA to that same install later
PLACE_ARGS=""
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix|--qgis-profiles-path|--damsafety-profile|--damit-profile|--root|--sandbox)
      [ $# -lt 2 ] || PLACE_ARGS="$PLACE_ARGS $(printf '%s %q' "$1" "$2")" ;;
    --no-damsafety|--no-damit|--offline) PLACE_ARGS="$PLACE_ARGS $1" ;;
  esac
  case "$1" in
    --skip-anuga) SKIP_ANUGA=1 ;;  --only-anuga) ONLY_ANUGA=1 ;;
    --no-damsafety) DO_DS=0 ;;  --no-damit) DO_DI=0 ;;  --no-crest) DO_CREST=0 ;;
    --no-ai) DO_HEIM=0; DO_VOR=0 ;;  --no-heim) DO_HEIM=0 ;;  --no-vor) DO_VOR=0 ;;
    --skip-lisflood) SKIP_LISFLOOD=1 ;;  --rebuild-lisflood) REBUILD_LF=1 ;;  --offline) OFFLINE_ONLY=1 ;;  --check) MODE=check ;;
    --ai) DO_HEIM=1; DO_VOR=1 ;;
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
                DO_HEIM=0; DO_VOR=0 ;;
      esac; shift ;;
    -h|--help) sed -n '2,/^# It never touches/p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac; shift
done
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
# --skip-anuga / --only-anuga (2026-12-02): ndanuga is the biggest env after QGIS and some machines never run the ANUGA
# tier, so it can be left out of an install and added to that install later. The pairs below each ask for two
# different things, so they stop here, before anything is looked at or written.
if [ "$SKIP_ANUGA" = 1 ] && [ "$ONLY_ANUGA" = 1 ]; then
  echo "--skip-anuga and --only-anuga cannot be given together: --skip-anuga installs everything but ANUGA, --only-anuga adds only ANUGA to a suite installed before. Give one of them." >&2; exit 2; fi
if [ "$SKIP_ANUGA" = 1 ] && [ -n "$ANUGA_ENV" ]; then
  echo "--skip-anuga leaves ANUGA out, and --anuga-env names an ANUGA env to use: give one of them" >&2; exit 2; fi
# --qgis-env builds no conda env and takes the ANUGA env, if any, from --anuga-env as it is. --only-anuga with it would
# have to guess between building ndanuga (in which conda?) and only pointing the profiles at a given env, so it
# refuses: for an install made with --qgis-env, run that install again with --anuga-env DIR.
if [ "$ONLY_ANUGA" = 1 ] && [ -n "$QGIS_ENV" ]; then
  echo "--only-anuga builds the ndanuga env in the Miniforge of a suite installed before; it is not combined with --qgis-env / --anuga-env. For an install made with --qgis-env, run it again with the same options and --anuga-env DIR (an ANUGA env you already have)." >&2; exit 2; fi
ONLY_ANUGA_CMD="bash install-all.sh --only-anuga$PLACE_ARGS"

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
  warn "--sandbox on macOS: the local AIs (Heim, Vor) cannot be put in the sandbox yet, so they are not installed"
  DO_HEIM=0; DO_VOR=0
fi
# QGIS's own settings file inside a profile. Qt names the folder after the organisation DOMAIN on
# macOS (qgis.org) and after the organisation NAME elsewhere (QGIS). Up to 2026-11-16 this wrote
# QGIS/QGIS3.ini on a Mac too, which QGIS there never reads: the LISFLOOD-FP and ANUGA paths, the
# threads and the enabled plugins written here were ignored, and older values in qgis.org/QGIS3.ini
# (an earlier install's) stayed in force. Seen on PierreD's MacBook: the Runner used ~/nd-dam-suite.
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
  [ -f "$PREFIX/INSTALLED.txt" ] && { echo; cat "$PREFIX/INSTALLED.txt"; }
  exit 0
fi

# --only-anuga adds ANUGA to a suite installed here before (e.g. with --skip-anuga), found by the same --prefix /
# --sandbox / --root / --qgis-profiles-path / profile options. It installs nothing else (no Miniforge, no ndqgis, no
# plugins), so without that install there is nothing to add ANUGA to: it stops here, before anything is downloaded
# or written (not even the log folder). ANUGA_TARGETS: the plugin sets whose Runner gets the ANUGA setting.
ANUGA_TARGETS=""
if [ "$ONLY_ANUGA" = 1 ]; then
  AGAIN="Install the suite there first (the same options without --only-anuga; add --skip-anuga to leave ANUGA out), then run --only-anuga again with the same options."
  [ -n "$CONDA_EXE" ] || die "--only-anuga adds ANUGA to an installed dam suite, and no conda (Miniforge) was found$( [ -n "$SANDBOX" ] && [ -z "${DAMSUITE_CONDA:-}" ] && echo " in $MINIFORGE_DIR"). $AGAIN"
  B0="$("$CONDA_EXE" info --base)"
  [ -x "$B0/bin/mamba" ] || die "--only-anuga: $CONDA_EXE has no mamba next to it, so it is not the suite's Miniforge. $AGAIN"
  [ -d "$B0/envs/ndqgis/conda-meta" ] || die "--only-anuga: the conda $CONDA_EXE has no ndqgis env ($B0/envs/ndqgis), so the dam suite is not installed with it (ndanuga goes next to ndqgis, and the QGIS settings are written with it). $AGAIN"
  [ "$DO_DS" = 1 ] && [ -d "$DS_DIR/python/plugins/DamSafety_Runner" ] && ANUGA_TARGETS="damsafety"
  [ "$DO_DI" = 1 ] && [ -d "$DI_DIR/python/plugins/damit_runner" ] && ANUGA_TARGETS="$ANUGA_TARGETS damit"
  [ -n "$ANUGA_TARGETS" ] || die "--only-anuga: no Runner plugin is installed in profile '$DS_PROFILE' or '$DI_PROFILE' under $PROFILES, so there is no ANUGA setting to point. $AGAIN"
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
# (--only-anuga installs no plugin, so it needs no zips)
if [ "$ONLY_ANUGA" = 0 ]; then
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
[ $((DO_HEIM + DO_VOR)) -gt 0 ] && ROLES="$ROLES ndvor"
BUILD_ROLES="ndbuild"                    # the LISFLOOD-FP build tools, where a lock has them
[ "$SKIP_ANUGA" = 1 ] && ROLES="${ROLES/ndanuga/}"   # --skip-anuga: none of its packages
# --only-anuga: its packages only (Miniforge, ndqgis and the rest are there already)
[ "$ONLY_ANUGA" = 1 ] && { ROLES="ndanuga"; BUILD_ROLES=""; }
# a locked package's local copy: offline/conda/<P>/<channel subdir>/<file> (noarch kept apart,
# so conda reads each package's own subdir from the file:// URL)
pkg_path() { local u="${1%/*}"; echo "$CONDA_PKGS/${u##*/}/${1##*/}"; }
missing_files() {   # prints each locked file for this platform that is absent, one per line,
  local url name    # as a path relative to this folder
  for r in $ROLES $BUILD_ROLES; do
    [ -z "$QGIS_ENV" ] || continue     # --qgis-env: no conda env is built, so no package is needed
    [ -f "$HERE/locks/$P/$r.lock" ] || continue
    while read -r url _ _; do case "$url" in ''|\#*) continue ;; esac
      name="$(pkg_path "$url")"
      if [ ! -f "$name" ]; then echo "${name#"$HERE/"}"; fi
    done < "$HERE/locks/$P/$r.lock"
  done
  while read -r pl kind path _; do case "$pl" in ''|\#*) continue ;; esac
    if [ "$ONLY_ANUGA" = 1 ]; then continue; fi    # Miniforge, Ollama, LISFLOOD-FP source: not used to add ANUGA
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
  if [ "$OFFLINE_ONLY" = 1 ]; then
    die "$MISS file(s) are missing (listed above). Unzip offline-$P.zip in this folder, copy them (offline/ AND damit_ai/offline/) from an older package folder, or run  bash download-all.sh --platform $P  first (on this or any networked machine; it fetches only what is missing), then run this again."
  fi
  say "$MISS file(s) not in offline/ yet: fetching them (pinned, sha256-checked)."
  LIBFLAG=""; [ "$DO_VOR" = 1 ] || LIBFLAG="--no-library"
  # --skip-anuga / --only-anuga: download-all fetches only the envs above (so never ndanuga's packages with
  # --skip-anuga; none at all with --qgis-env), and with --only-anuga none of the other installers or the library
  DLX=()
  if [ "$SKIP_ANUGA" = 1 ] || [ "$ONLY_ANUGA" = 1 ]; then
    DL_ENVS="$ROLES $BUILD_ROLES"; [ -z "$QGIS_ENV" ] || DL_ENVS=""
    DLX=(--envs "$DL_ENVS")
  fi
  [ "$ONLY_ANUGA" = 0 ] || { DLX+=(--no-extras); LIBFLAG="--no-library"; }
  # models are pulled later by the AI installer itself if offline/models is empty
  bash "$HERE/download-all.sh" --platform "$P" --no-models $LIBFLAG ${DLX[@]+"${DLX[@]}"} || warn "download-all reported problems (continuing; checked below)"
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
if [ -n "$QGIS_ENV" ]; then
  QP="$QGIS_ENV"; ok "QGIS env: $QP (--qgis-env: used as it is, nothing built)"
  ANUGA_PREFIX="$ANUGA_ENV"
else
if [ "$ONLY_ANUGA" = 1 ]; then ok "conda env ndqgis: $(env_prefix ndqgis) (--only-anuga: kept as it is)"
else make_env ndqgis ndqgis || die "the QGIS env could not be built"; fi
QP="$(env_prefix ndqgis)"
if [ "$SKIP_ANUGA" = 1 ]; then
  ANUGA_PREFIX=""
else
  # --only-anuga is here for this env alone: its failure is the run's failure (nothing has been changed yet)
  make_env ndanuga ndanuga || { [ "$ONLY_ANUGA" = 0 ] || die "the ANUGA env could not be built (see above); the installed suite was not changed"
                                warn "the ANUGA env could not be built: the ANUGA tier will be off"; }
  ANUGA_PREFIX="$(env_prefix ndanuga)"
fi
fi
qpy() { env PYTHONPATH="$QP/share/qgis/python:$QP/share/qgis/python/plugins" QT_PLUGIN_PATH="$QP/plugins" \
            QGIS_PREFIX_PATH="$QP" PROJ_DATA="$QP/share/proj" GDAL_DATA="$QP/share/gdal" QT_QPA_PLATFORM=offscreen \
            "$MAMBA" run -p "$QP" python "$@"; }
# `mamba run` activates the env. Calling $QP/bin/python directly works on Linux (RPATH $ORIGIN)
# but fails on macOS, where dyld only resolves the QGIS dylibs with the env activated.
qpy -c "import qgis.core" >/dev/null 2>&1 || die "QGIS does not import in env ndqgis$( [ -L "$QP" ] && echo " (a link to $(readlink "$QP")); remove the link with: rm \"$QP\" and run this again to build a fresh one") (see $LOG)"
if [ -n "$ANUGA_PREFIX" ]; then
ANUGA_PY="$ANUGA_PREFIX/bin/python"
"$MAMBA" run -p "$ANUGA_PREFIX" python -c "import anuga, gmsh" >/dev/null 2>&1 || {
  [ "$ONLY_ANUGA" = 0 ] || die "anuga/gmsh do not import in $ANUGA_PREFIX; the installed suite was not changed"
  warn "anuga/gmsh do not import: ANUGA tier off"; ANUGA_PY=""; }
elif [ "$SKIP_ANUGA" = 1 ]; then
  # --skip-anuga: no ndanuga env (none of its packages were fetched in step 1), and no ANUGA python goes into the
  # profiles or launchers, the same as --qgis-env without --anuga-env: the Runners' ANUGA tier is off until --only-anuga
  ANUGA_PY=""; ok "ANUGA skipped (--skip-anuga): no ndanuga env is built; add it later with --only-anuga"
else ANUGA_PY=""; warn "--qgis-env without --anuga-env: ANUGA tier off"; fi

# ---------------------------------------------------------------------------
# --only-anuga: point the installed suite at the new env, as a full install would, and stop
# ---------------------------------------------------------------------------
# Only the ANUGA keys a full install writes (write_settings below) are set; the plugins, LISFLOOD-FP path, threads and
# everything else in the profiles stay as they are. The launchers (open-*-qgis.sh/.command, qgis-process-*.sh) get
# their NDBREACH_ANUGA_PYTHON rewritten in place (an install with ANUGA off wrote it empty), keeping the rest of that
# line, and INSTALLED.txt's ANUGA entry is updated.
if [ "$ONLY_ANUGA" = 1 ]; then
  say "ANUGA -> the installed suite ($ANUGA_PY)"
  AL="export NDBREACH_ANUGA_MESHER=gmsh NDBREACH_ANUGA_PYTHON="
  ANUGA_NEW="$(printf '%s%q NDBREACH_LISFLOOD=' "$AL" "$ANUGA_PY")"
  for set in $ANUGA_TARGETS; do
    if [ "$set" = damsafety ]; then pdir="$DS_DIR"; prof="$DS_PROFILE"; else pdir="$DI_DIR"; prof="$DI_PROFILE"; fi
    mkdir -p "$(dirname "$pdir/$QINI")"
    qpy - "$pdir/$QINI" "$set" "$ANUGA_PY" <<'PY' || die "could not write the ANUGA setting to $pdir/$QINI (see above)"
import sys
from qgis.PyQt.QtCore import QSettings
ini, which, anuga = sys.argv[1:4]
s = QSettings(ini, QSettings.IniFormat)
s.setValue("Processing/Configuration/NDBREACH_ANUGA_PYTHON", anuga)
if which == "damsafety":
    s.setValue("ndsuite/anuga_python", anuga)
s.sync()
print("  wrote", ini)
PY
    found=0
    for f in "$PREFIX/open-$set-qgis.sh" "$PREFIX/open-$set-qgis.command" "$PREFIX/qgis-process-$set.sh"; do
      [ -f "$f" ] || continue
      found=1
      # the line's NDBREACH_LISFLOOD part is kept as it was written; `cat >` keeps the file's mode
      ANUGA_NEW="$ANUGA_NEW" AL="$AL" awk 'index($0, ENVIRON["AL"]) == 1 { i = index($0, " NDBREACH_LISFLOOD=")
          if (i) { print ENVIRON["ANUGA_NEW"] substr($0, i + 19); next } } { print }' "$f" > "$f.tmp" \
        && cat "$f.tmp" > "$f" && rm -f "$f.tmp" && ok "$f (NDBREACH_ANUGA_PYTHON)"
    done
    [ "$found" = 1 ] || warn "no launcher $PREFIX/open-$set-qgis.sh: profile '$prof' has the ANUGA setting, but QGIS opened another way gets no NDBREACH_ANUGA_PYTHON"
  done
  if [ -f "$PREFIX/INSTALLED.txt" ]; then
    NEW="$ANUGA_PY" awk '/^  ANUGA skipped \(--skip-anuga\)/ { next }
      { i = index($0, "| ANUGA python "); if (i) { r = substr($0, i + 15); j = index(r, " |")
          if (j) $0 = substr($0, 1, i + 14) ENVIRON["NEW"] substr(r, j) } print }' "$PREFIX/INSTALLED.txt" > "$PREFIX/INSTALLED.txt.tmp" \
      && mv "$PREFIX/INSTALLED.txt.tmp" "$PREFIX/INSTALLED.txt"
    echo "  ANUGA added by $STAMP (--only-anuga) on $(date): $ANUGA_PY" >> "$PREFIX/INSTALLED.txt"
  fi
  say "Done: ANUGA $("$ANUGA_PY" -c 'import anuga,gmsh;print(anuga.__version__,"| gmsh",gmsh.__version__)' 2>/dev/null | tail -n 1 || true) added to:$(for s in $ANUGA_TARGETS; do [ "$s" = damsafety ] && printf " '%s'" "$DS_PROFILE" || printf " '%s'" "$DI_PROFILE"; done)"
  echo "  ANUGA python: $ANUGA_PY"
  echo "  Close QGIS if it is open, and open it again with its launcher so the Runner picks up the setting."
  echo "  Check later:  bash install-all.sh --check"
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
lf_banner() {  # lf_banner <why>: a warning that is hard to miss, repeated in the summary at the end
  LF_WHY="$1"
  warn "================================================================================"
  warn "NO LISFLOOD-FP INSTALLED: $1"
  warn "The Runners will use their BUILT-IN engine instead of LISFLOOD-FP."
  warn "To get LISFLOOD-FP: install from a package made by tools/make_package.sh, or pass"
  warn "  --lisflood-exe /path/to/lisflood   (LISFLOOD-FP 8.3 with the Runner patch),"
  warn "or set the LISFLOOD-FP path in the Runner later."
  warn "================================================================================"
}
if [ "$SKIP_LISFLOOD" = 1 ]; then warn "LISFLOOD-FP skipped (--skip-lisflood): the Runners use their built-in engine"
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

# The DamSafety Dams folder (results) is DamSafety's own default ~/DamSafety/Dams (with --sandbox, the
# sandbox's DamSafety/Dams), not the Absaraka sample folder above. DAMSUITE_DAMS_FOLDER overrides it
# (~ and relative paths are made absolute, as QGIS needs).
if [ -n "${DAMSUITE_DAMS_FOLDER:-}" ]; then DAMS_FOLDER="$(abs_path "$DAMSUITE_DAMS_FOLDER")"
elif [ -n "$SANDBOX" ]; then DAMS_FOLDER="$SANDBOX/DamSafety/Dams"
else DAMS_FOLDER="$HOME/DamSafety/Dams"; fi
mkdir -p "$DAMS_FOLDER"
# write_settings <ini> <set: damsafety|damit> <plugins...>
write_settings() {
  local ini="$1" set="$2"; shift 2
  mkdir -p "$(dirname "$ini")"
  qpy - "$ini" "$set" "$ANUGA_PY" "$LISFLOOD_EXE" "$THREADS" "$DAMS_FOLDER" "$STAMP" "$@" <<'PY'
import os, sys
from qgis.PyQt.QtCore import QSettings
ini, which, anuga, lisflood, threads, dams, stamp = sys.argv[1:8]
plugins = sys.argv[8:]
s = QSettings(ini, QSettings.IniFormat)
s.setValue("PythonPlugins/processing", True)
for p in plugins:
    s.setValue("PythonPlugins/" + p, True)
c = "Processing/Configuration/"
if anuga:
    s.setValue(c + "NDBREACH_ANUGA_PYTHON", anuga)
s.setValue(c + "NDBREACH_THREADS", threads)
# written even when empty (= "not set": the built-in engine), so an old path never lingers
s.setValue(c + "NDBREACH_LISFLOOD_EXE", lisflood)
if which == "damsafety":
    if anuga:
        s.setValue("ndsuite/anuga_python", anuga)
    s.setValue("ndsuite/lisflood_exe", lisflood)
    # the suite's Dams folder (results): an earlier choice is kept; only an empty value or the
    # Absaraka sample folder that installs before 2026-12-14 set is replaced (or DAMSUITE_DAMS_FOLDER)
    old = str(s.value("ndsuite/dams_folder") or "").replace("\\", "/").rstrip("/")
    if not old or old.endswith("/absaraka-run/Dams") or os.environ.get("DAMSUITE_DAMS_FOLDER"):
        s.setValue("ndsuite/dams_folder", dams)
    else:
        print("  dams_folder kept:", old)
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
# DamIT Desk (nickdbendickson/damit-desk; PierreD, 2026-11-22: the one desk, with a United States and a North Dakota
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
[ -z "$ANUGA_PY" ] && [ "$SKIP_ANUGA" = 1 ] && ok "ANUGA skipped (--skip-anuga)"    # asked for, so not a warning
[ -n "$ANUGA_PY" ] || [ "$SKIP_ANUGA" = 1 ] || { warn "no ANUGA tier"; FAIL=1; }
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

{ echo "Installed by $STAMP on $(date)"
  if [ -f "$HERE/plugins/VERSIONS.md" ]; then grep -E '^Source|^- ' "$HERE/plugins/VERSIONS.md" | head -4 || true; fi
  echo "  platform $P | QGIS ${QV:-?} | ANUGA python ${ANUGA_PY:-none$( [ "$SKIP_ANUGA" = 1 ] && echo ' (skipped)')} | LISFLOOD-FP ${LISFLOOD_EXE:-built-in engine}"
  # --only-anuga drops this line again when it adds ANUGA
  [ "$SKIP_ANUGA" = 0 ] || echo "  ANUGA skipped (--skip-anuga); add it later with:  $ONLY_ANUGA_CMD"
  [ -z "$LF_WHY" ] || echo "  NO LISFLOOD-FP: $LF_WHY"
  [ -z "$MISSING_PLUGINS" ] || echo "  NOT INSTALLED:$MISSING_PLUGINS"
  [ "$DO_DS" = 1 ] && echo "  DamSafety -> profile $DS_PROFILE  (open: $PREFIX/open-damsafety-qgis.sh)"
  [ "$DO_DI" = 1 ] && echo "  DamIT     -> profile $DI_PROFILE  (open: $PREFIX/open-damit-qgis.sh)"
  [ -f "$PREFIX/open-damit-desk.sh" ] && echo "  DamIT Desk, United States     (open: $PREFIX/open-damit-desk.sh)"
  [ -f "$PREFIX/open-damit-desk-nd.sh" ] && echo "  DamIT Desk, North Dakota      (open: $PREFIX/open-damit-desk-nd.sh)"
  [ -f "$PREFIX/build-offline-pack.sh" ] && echo "  DamSafety offline pack        (build: $PREFIX/build-offline-pack.sh)"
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
cat "$PREFIX/INSTALLED.txt"
cat <<EOF

  Open one profile at a time with its launcher$( [ "$OS" = Darwin ] && echo ' (or double-click the .command file)').
  Absaraka run folder: $RUN     Check later:  bash install-all.sh --check
EOF
if [ "$SKIP_ANUGA" = 1 ]; then cat <<EOF

  ANUGA was skipped (--skip-anuga): no ndanuga env, and the Runners' ANUGA tier is off (LISFLOOD-FP and the
  built-in engine work as usual). To add it later, to this same install, run:
    $ONLY_ANUGA_CMD
EOF
fi
[ "$OS" = Linux ] && cat <<'EOF'
  If QGIS will not open on Linux ("could not load the Qt platform plugin xcb"), install once:
    openSUSE:      sudo zypper install Mesa-libGL1 libxcb-cursor0 xcb-util-wm xcb-util-image xcb-util-keysyms xcb-util-renderutil libxkbcommon-x11-0
    Debian/Ubuntu: sudo apt install libgl1 libxcb-cursor0 libxkbcommon-x11-0 libxcb-xinerama0
EOF
exit 0
