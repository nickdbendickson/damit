#!/bin/zsh
# ============================================================================
# setup-local-heim.sh v3.8 — local Ollama auditing for the dam suite (macOS)
#
#   NO sudo · NO Homebrew. NO web downloads by the script itself (v3.5): Ollama
#   comes from damit_ai/offline/ollama (sha256-checked) or a zip/dmg you download
#   in a browser; the Python side is a conda env (bundled packages first). Only
#   Ollama itself pulls the AI models. One exception (v3.8): when `ollama pull`
#   fails (a proxy that breaks the registry redirect), the model's official GGUF is
#   fetched from Hugging Face with curl (https_proxy / HF_ENDPOINT honoured),
#   sha256-checked and loaded with `ollama create`. HEIM_NO_HF_FALLBACK=1 turns that off.
#
# v3.8: Hugging Face GGUF fallback for a failed `ollama pull`; the run watcher is
#   run_digest 1.3.3 + heim_watch 1.3.3 (Heim explains only after the Runner has finished the whole run).
#
# Fixes vs v3:
#   - DMG install: the mount point was searched with `grep -B30 ... ^/Volumes/`,
#     which never matches `hdiutil info` output, so the DMG route always died.
#   - PyMuPDF: the "abi3 = any Python" logic picked the newest wheel without
#     checking its minimum Python (PyMuPDF 2.x is cp311-abi3, needs 3.11+;
#     macOS /usr/bin/python3 is 3.9). The manual fallback then called `die`,
#     which aborted the whole install before the tools and aliases were written.
#     MAJOR_VER / MYPYVER / MY_MAJOR were never set or used consistently.
#   - pypdf fallback: f["filename"].ends(".whl") raised AttributeError inside
#     try/except, so pypdf was silently never installed.
#   - ~/.zshrc no longer exports PYTHONPATH globally (it leaked into every
#     Python, including QGIS started from a terminal).
#   - Model and num_ctx chosen from installed RAM; KV cache quantized so the
#     model stays 100% on the GPU.
#   - Persona says QGIS 3.34 / Python 3.12 (your conda env), not 3.28 / 3.9.
#   - serve.log kept; PDF support is optional in the final checks.
#   - Adds suite_check.py: runs the plugin tests, Breach Runner and crest
#     in your conda envs and has the model explain failures.
#   - Adds dam_chain.py: runs the plugin sets headless (self-tests, and
#     Screening -> Runner -> Hazard for a list of dams; DamIT Runner batches).
#   - Adds heim_run.py: `heim run "..."` drafts a damchain run, shows it, and
#     runs it only when you type y.
#
# Managed Mac with Cortex XDR: an unsigned binary run from your home folder can
# still be flagged. Ask IT first; do not try to get around it.
#
# Usage:
#   zsh setup-local-heim.sh                  # interactive
#   zsh setup-local-heim.sh --small          # force qwen3:14b (qwen3:8b on an Intel Mac)
#   zsh setup-local-heim.sh --model NAME     # any Ollama model tag
#   zsh setup-local-heim.sh --skip-scripts   # don't rewrite the Python tools
#   zsh setup-local-heim.sh --watch-model TAG   # the SMALL run-watcher explainer (default qwen3:4b; phi4-mini is the
#                                               # alternative); --no-watch-model skips pulling it. Interactive
#                                               # Q&A (heim-chat) keeps the big model chosen above.
#   zsh setup-local-heim.sh --no-index-knowledge  # don't index heim/knowledge into the RAG
#
# v3.9: the knowledge pack is indexed into collection 'heim_knowledge' (Step 7).
#   install-local-ai-linux.sh and install-local-ai-windows.ps1 have always done this;
#   this script never did, so on a Mac the collection stayed empty and
#   `eval_heim.py` skipped all 16 questions with "Index is empty".
# ============================================================================

set -u
LOCAL_AI="$HOME/local-ai"
OLLAMA_BIN_DIR="$LOCAL_AI/bin"
OLLAMA_EXE="$OLLAMA_BIN_DIR/Ollama.app/Contents/Resources/ollama"
MODELS_DIR="$LOCAL_AI/models"
PYLIBS_DIR="$LOCAL_AI/pylibs"
DOWNLOADS="$HOME/Downloads"
TMPDIR_L="$(mktemp -d)"
ZSHRC="$HOME/.zshrc"
MARKER="# ---- Local AI (no-sudo install) ----"
HEIM_ENV="ndheim"

SMALL_MODEL=0; REWRITE_SCRIPTS=1; FORCE_MODEL=""; INDEX_KN=1
WATCH_MODEL="${HEIM_WATCH_MODEL:-qwen3:4b}"
while (( $# )); do
  case "$1" in
    --small) SMALL_MODEL=1 ;;
    --skip-scripts) REWRITE_SCRIPTS=0 ;;
    --model) shift; FORCE_MODEL="${1:-}" ;;
    --watch-model) shift; WATCH_MODEL="${1:-qwen3:4b}" ;;
    --no-watch-model) WATCH_MODEL="" ;;
    --index-knowledge) INDEX_KN=1 ;;      # on by default; accepted for parity with the Linux installer
    --no-index-knowledge) INDEX_KN=0 ;;
  esac
  shift
done

say()  { printf '\n\033[1;35m== %s\033[0m\n' "$*"; }
ok()   { printf '  \033[1;32mOK\033[0m  %s\n' "$*"; }
warn() { printf '  \033[1;33m!\033[0m   %s\n' "$*"; }
fail() { printf '  \033[1;31mX\033[0m   %s\n' "$*"; }
die()  { fail "$*"; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

wait_for_file() { # $1=path $2=label
  [[ -f "$1" ]] && return 0
  warn "Download '$2' in your browser and save as:"
  warn "    $1"
  while [[ ! -f "$1" ]]; do printf '\r  waiting...' ; sleep 3 ; done
  printf '\n' ; ok "$2 present"
}

is_zip()  { file -b "$1" | grep -qi "zip archive" ; }
is_html() { file -b "$1" | grep -qiE "html|ascii text" && head -c 200 "$1" | grep -qi "<" ; }

# ===========================================================================
say "Step 1/10 — Directory skeleton"
mkdir -p "$LOCAL_AI" "$OLLAMA_BIN_DIR" "$MODELS_DIR" "$PYLIBS_DIR" "$LOCAL_AI/reports"
ok "~/local-ai ready"

# ===========================================================================
say "Step 2/10 — Ollama (install, no sudo)"
if [[ -x "$OLLAMA_EXE" ]]; then
  ok "Ollama already installed"
else
  # Bundled zip first (damit_ai/offline/ollama, checked against its SHA256SUMS): no download.
  BUNDLED_OLLAMA="${0:A:h}/../offline/ollama/Ollama-darwin.zip"
  if [[ -f "$BUNDLED_OLLAMA" ]]; then
    want=$(awk '$2 ~ /Ollama-darwin.zip$/ {print $1}' "${BUNDLED_OLLAMA:h}/SHA256SUMS" 2>/dev/null)
    got=$(shasum -a 256 "$BUNDLED_OLLAMA" | awk '{print $1}')
    if [[ -n "$want" && "$want" == "$got" ]]; then
      cp "$BUNDLED_OLLAMA" "$TMPDIR_L/Ollama.zip"; ok "using the bundled Ollama zip (sha256 checked)"
    else
      warn "bundled Ollama zip does not match its SHA256SUMS; ignoring it"
    fi
  fi
  # No web download from this script (security tools flag download-then-run): without the
  # bundled zip, you download Ollama yourself in a browser and the script picks it up.
  if [[ -f "$TMPDIR_L/Ollama.zip" ]] && is_zip "$TMPDIR_L/Ollama.zip"; then
    ok "Ollama zip ready ($(du -h "$TMPDIR_L/Ollama.zip" | cut -f1))"
  else
    rm -f "$TMPDIR_L/Ollama.zip"
    warn "no bundled Ollama (damit_ai/offline/ollama) — using one you download in a browser"
    if [[ -f "$DOWNLOADS/Ollama-darwin.zip" ]]; then
      cp "$DOWNLOADS/Ollama-darwin.zip" "$TMPDIR_L/Ollama.zip"
    elif [[ -f "$DOWNLOADS/Ollama.dmg" || -f "$DOWNLOADS/ollama.dmg" ]]; then
      true  # handled by the DMG branch below
    else
      wait_for_file "$DOWNLOADS/Ollama-darwin.zip" "Ollama-darwin.zip (https://ollama.com/download → macOS)"
      cp "$DOWNLOADS/Ollama-darwin.zip" "$TMPDIR_L/Ollama.zip"
    fi
  fi

  if [[ -f "$TMPDIR_L/Ollama.zip" ]]; then
    ( cd "$TMPDIR_L" && unzip -q Ollama.zip ) || die "unzip failed"
    [[ -d "$TMPDIR_L/Ollama.app" ]] || die "zip had no Ollama.app — likely an HTML redirect; re-download in a browser"
    mv "$TMPDIR_L/Ollama.app" "$OLLAMA_BIN_DIR/"
  else
    # DMG route. `hdiutil attach` prints "<dev>\t<type>\t<mount point>"; take the mount point
    # from that output (v3 grepped `hdiutil info` for lines starting /Volumes/, which never exist).
    DMG=""
    for d in "$DOWNLOADS/Ollama.dmg" "$DOWNLOADS/ollama.dmg"; do [[ -f "$d" ]] && { DMG="$d"; break; }; done
    [[ -n "$DMG" ]] || { wait_for_file "$DOWNLOADS/Ollama.dmg" "Ollama.dmg (https://ollama.com/download → macOS)"; DMG="$DOWNLOADS/Ollama.dmg"; }
    VOL=$(hdiutil attach -nobrowse -noautoopen "$DMG" | grep -o '/Volumes/.*$' | tail -1)
    [[ -n "$VOL" && -d "$VOL/Ollama.app" ]] || { [[ -n "$VOL" ]] && hdiutil detach -quiet "$VOL"; die "no Ollama.app in mounted dmg ($VOL)"; }
    cp -R "$VOL/Ollama.app" "$OLLAMA_BIN_DIR/"
    hdiutil detach -quiet "$VOL" || warn "could not detach $VOL (eject it in Finder)"
  fi
  xattr -dr com.apple.quarantine "$OLLAMA_BIN_DIR/Ollama.app" 2>/dev/null
  [[ -x "$OLLAMA_EXE" ]] || die "Ollama binary missing after install"
  ARCHS=$(lipo -archs "$OLLAMA_EXE" 2>/dev/null || echo "?")
  ok "Ollama installed (architectures: $ARCHS)"
  MYARCH=$(uname -m)
  if [[ "$ARCHS" != *"$MYARCH"* ]]; then
    warn "binary lacks your architecture ($MYARCH: $ARCHS). It will run via Rosetta on M-series"
    warn "(slow, no Metal). Re-download from https://ollama.com/download."
  fi
fi
OLLAMA="$OLLAMA_EXE"
export OLLAMA_MODELS="$MODELS_DIR"
# Flash attention + 8-bit KV cache halve the context memory, so the model stays on the GPU.
export OLLAMA_FLASH_ATTENTION=1
export OLLAMA_KV_CACHE_TYPE=q8_0

# ===========================================================================
say "Step 3/10 — Models"
SERVE_LOG="$LOCAL_AI/serve-setup.log"
if pgrep -qf "ollama serve" 2>/dev/null; then
  warn "an ollama server is already running — models go wherever THAT server stores them"
  warn "(the Ollama menu-bar app uses ~/.ollama/models, not ~/local-ai/models). Quit it and"
  warn "re-run this script if you want everything under ~/local-ai."
else
  "$OLLAMA" serve >"$SERVE_LOG" 2>&1 &
  SERVE_PID=$!
fi
for i in {1..30}; do curl -sf http://127.0.0.1:11434/api/version >/dev/null 2>&1 && break; sleep 1; done
curl -sf http://127.0.0.1:11434/api/version >/dev/null 2>&1 || die "server didn't start — see $SERVE_LOG"
ok "server up on 127.0.0.1:11434"

# seed models from a pre-downloaded offline bundle (download-all-mac.sh), so pulls are skipped
if [[ -d "${0:A:h}/../offline/models/manifests" && ! -d "$MODELS_DIR/manifests" ]]; then
  cp -R "${0:A:h}/../offline/models/." "$MODELS_DIR/" 2>/dev/null \
    && ok "seeded models from offline/models (no download needed)" || warn "could not seed offline models"
fi

RAM_GB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
# Processor. Ollama uses the GPU (Metal) only on Apple Silicon; on an Intel Mac it runs on the CPU
# whatever graphics card is fitted (an AMD Radeon is not used). A shell running under Rosetta on an
# M-series Mac reports x86_64, so sysctl.proc_translated=1 counts as Apple Silicon.
CPU_NAME=$(sysctl -n machdep.cpu.brand_string 2>/dev/null || echo "?")
CPU_CORES=$(sysctl -n hw.physicalcpu 2>/dev/null || echo "?")
if [[ "$(uname -m)" == "arm64" || "$(sysctl -n sysctl.proc_translated 2>/dev/null)" == "1" ]]; then
  CPU_KIND=apple
  ok "Apple Silicon ($CPU_NAME, $CPU_CORES cores), ${RAM_GB} GB unified memory: the model runs on the GPU"
  [[ "$(uname -m)" != "arm64" ]] && warn "this Terminal runs under Rosetta; open a native Terminal for full speed"
else
  CPU_KIND=intel
  ok "Intel Mac ($CPU_NAME, $CPU_CORES cores), ${RAM_GB} GB RAM: Ollama runs on the CPU (the graphics card is not used)"
  warn "expect a few minutes per audit window; use heim-audit --static-only for whole repos and the model"
  warn "pass on --changed main or single files. 'heim-ps' shows 100% CPU here, which is expected."
fi
MACOS_MAJOR=$(sw_vers -productVersion 2>/dev/null | cut -d. -f1)
[[ -n "$MACOS_MAJOR" ]] && (( MACOS_MAJOR < 14 )) && warn "macOS $(sw_vers -productVersion): current Ollama needs macOS 14 (Sonoma) or newer"
if [[ -n "$FORCE_MODEL" ]]; then
  CHAT_MODEL="$FORCE_MODEL"
elif [[ $SMALL_MODEL -eq 1 ]]; then
  CHAT_MODEL="qwen3:14b"; [[ "$CPU_KIND" == intel ]] && CHAT_MODEL="qwen3:8b"
else
  # On a CPU the 30b-a3b mixture of experts (about 3 B weights active per word) is faster than the dense
  # 14b, so an Intel Mac with the memory for it gets it; a small Intel Mac gets the 8b.
  SMALL="qwen3:14b"; SMALL_NOTE="16 GB Macs"
  [[ "$CPU_KIND" == intel ]] && { SMALL="qwen3:8b"; SMALL_NOTE="16 GB Intel Macs"; }
  DEF=1; (( RAM_GB < 32 )) && DEF=2
  printf '  Chat model — [1] qwen3:30b-a3b (needs 32 GB) / [2] %s (%s) [default %s]: ' "$SMALL" "$SMALL_NOTE" "$DEF"
  read -r choice; [[ -z "$choice" ]] && choice=$DEF
  CHAT_MODEL="$SMALL"; [[ "$choice" == "1" ]] && CHAT_MODEL="qwen3:30b-a3b"
  if [[ "$CHAT_MODEL" == "qwen3:30b-a3b" ]] && (( RAM_GB < 32 )); then
    warn "qwen3:30b-a3b is ~19 GB; on ${RAM_GB} GB it will not fit in memory. Using $SMALL."
    CHAT_MODEL="$SMALL"
  fi
fi
# Apple Silicon: context sized so weights + KV cache fit the GPU's share of memory (ollama ps → 100% GPU).
# Intel: memory is not the limit, reading the prompt on the CPU is, so a 16k window keeps each audit
# window to a few minutes (override: HEIM_NUM_CTX=24576 in ~/.zshrc).
if [[ "$CPU_KIND" == intel ]]; then NUM_CTX=$(( RAM_GB >= 32 ? 16384 : 12288 ))
elif (( RAM_GB >= 64 )); then NUM_CTX=32768
elif (( RAM_GB >= 32 )); then NUM_CTX=24576
else NUM_CTX=12288; fi
# >>> hf_gguf_fallback (the same block is in install-local-ai-linux.sh and heim/setup-local-heim.sh; a test keeps them equal)
# `ollama pull` can fail behind a proxy (the registry's manifest / redirect never completes). Fallback: fetch the model's
# official GGUF from Hugging Face (curl honours https_proxy; HF_ENDPOINT can point at a mirror), check its sha256, write a
# Modelfile and `ollama create` the SAME tag, then delete the GGUF (Ollama keeps its own copy).
# HEIM_GGUF_SPEC="repo file sha256 bytes" overrides the table (another quant, or a mirror's file); HEIM_GGUF_DIR = where the
# private scratch folder is made (default $TMPDIR or /tmp); the folder is removed again whether the create works or not.
hf_gguf_spec(){
  if [[ -n "${HEIM_GGUF_SPEC:-}" ]]; then echo "$HEIM_GGUF_SPEC"; return 0; fi
  case "$1" in
    qwen3:4b)       echo "Qwen/Qwen3-4B-GGUF Qwen3-4B-Q4_K_M.gguf 7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5 2497280256" ;;
    qwen3:8b)       echo "Qwen/Qwen3-8B-GGUF Qwen3-8B-Q4_K_M.gguf d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785 5027783488" ;;
    qwen3:14b)      echo "Qwen/Qwen3-14B-GGUF Qwen3-14B-Q4_K_M.gguf 500a8806e85ee9c83f3ae08420295592451379b4f8cf2d0f41c15dffeb6b81f0 9001752960" ;;
    qwen3:30b-a3b)  echo "Qwen/Qwen3-30B-A3B-GGUF Qwen3-30B-A3B-Q4_K_M.gguf 0d003f6662faee786ed5da3e31b29c978de5ae5d275c8794c606a7f3c01aa8f5 18556685824" ;;
    phi4-mini|phi4-mini:*) echo "unsloth/Phi-4-mini-instruct-GGUF Phi-4-mini-instruct-Q4_K_M.gguf 88c00229914083cd112853aab84ed51b87bdf6b9ce42f532d8c85c7c63b1730a 2491874272" ;;
    nomic-embed-text|nomic-embed-text:*) echo "nomic-ai/nomic-embed-text-v1.5-GGUF nomic-embed-text-v1.5.f16.gguf f7af6f66802f4df86eda10fe9bbcfc75c39562bed48ef6ace719a251cf1c2fdb 274290560" ;;
    *) return 1 ;;
  esac
}
hf_gguf_create(){
  local tag="$1" spec repo file sha size base dir gguf url got avail
  spec="$(hf_gguf_spec "$tag")" || { warn "no Hugging Face GGUF is known for $tag (set HEIM_GGUF_SPEC=\"repo file sha256 bytes\")"; return 1; }
  read -r repo file sha size <<< "$spec"
  if [[ "${HEIM_NO_HF_FALLBACK:-0}" == 1 ]]; then warn "HEIM_NO_HF_FALLBACK=1: not downloading $tag from Hugging Face"; return 1; fi
  command -v curl >/dev/null 2>&1 || { warn "curl not found: cannot fetch the GGUF for $tag"; return 1; }
  case "$file" in ""|*/*|.|..) warn "bad GGUF file name in the spec for $tag: $file"; return 1 ;; esac
  # A fresh private folder (mktemp -d: mode 0700, new name) for every download, never a fixed shared path such as
  # /tmp/heim-gguf: another local user could otherwise plant a file or symlink there between the checks and the use.
  base="${HEIM_GGUF_DIR:-${TMPDIR:-/tmp}}"; base="${base%/}"; [[ -n "$base" ]] || base=/
  mkdir -p "$base" 2>/dev/null; [[ -d "$base" ]] || { warn "GGUF scratch folder $base is not a folder"; return 1; }
  dir="$(mktemp -d "$base/heim-gguf.XXXXXX")" || { warn "could not make a private scratch folder in $base"; return 1; }
  chmod 700 "$dir" 2>/dev/null; gguf="$dir/$file"
  avail=$(df -Pk "$dir" 2>/dev/null | awk 'NR==2{print $4*1024}')
  if [[ -n "$avail" ]] && (( avail < size + size / 10 )); then
    warn "not enough free space in $base for the $((size / 1048576)) MB GGUF (set HEIM_GGUF_DIR to a bigger disk)"; rm -rf "$dir"; return 1
  fi
  url="${HF_ENDPOINT:-https://huggingface.co}/$repo/resolve/main/$file"
  ok "ollama pull failed: downloading $file from Hugging Face ($((size / 1048576)) MB)"
  curl -fL -C - --retry 3 --retry-delay 5 -o "$gguf" "$url" || { warn "download failed: $url"; rm -rf "$dir"; return 1; }
  if [[ ! -f "$gguf" || -L "$gguf" ]]; then warn "the download of $file is not a plain file: not used"; rm -rf "$dir"; return 1; fi
  got="$( (sha256sum "$gguf" 2>/dev/null || shasum -a 256 "$gguf") | awk '{print $1}')"
  if [[ "$got" != "$sha" ]]; then warn "sha256 of $file is $got, expected $sha: not used"; rm -rf "$dir"; return 1; fi
  { printf 'FROM %s\n' "$gguf"
    [[ "$tag" == nomic* ]] || printf 'PARAMETER num_ctx 4096\nPARAMETER temperature 0.2\nPARAMETER top_p 0.9\n'; } > "$dir/Modelfile"
  if ! "$OLLAMA" create "$tag" -f "$dir/Modelfile" >/dev/null; then
    warn "ollama create $tag failed"; rm -rf "$dir"; return 1
  fi
  rm -rf "$dir"
  ok "created $tag from the Hugging Face GGUF"
}
# <<< hf_gguf_fallback
"$OLLAMA" list 2>/dev/null | grep -q "^$CHAT_MODEL" || "$OLLAMA" pull "$CHAT_MODEL" || hf_gguf_create "$CHAT_MODEL" || die "pull failed: $CHAT_MODEL"
ok "chat model: $CHAT_MODEL (num_ctx $NUM_CTX)"
"$OLLAMA" list 2>/dev/null | grep -q "^nomic-embed-text" || "$OLLAMA" pull nomic-embed-text || hf_gguf_create nomic-embed-text || die "pull failed: nomic-embed-text"
# the run-watcher's explainer: a SMALL model (a CPU box cannot read a long log with the big one; stock Ollama uses
# only NVIDIA, Apple or AMD ROCm GPUs, so an Intel Arc / Intel GPU Mac runs on the CPU)
if [[ -n "$WATCH_MODEL" ]]; then
  case "$WATCH_MODEL" in phi) WATCH_MODEL="phi4-mini" ;; small) WATCH_MODEL="qwen3:4b" ;; esac
  "$OLLAMA" list 2>/dev/null | grep -q "^$WATCH_MODEL" || "$OLLAMA" pull "$WATCH_MODEL" || hf_gguf_create "$WATCH_MODEL" || warn "could not pull the watcher model $WATCH_MODEL (heim-watch still gives the digest and verdict)"
fi
ok "nomic-embed-text present"

# ===========================================================================
say "Step 4/10 — 'heim' persona"
cat > "$LOCAL_AI/Modelfile" << EOF
FROM $CHAT_MODEL
PARAMETER num_ctx $NUM_CTX
PARAMETER temperature 0.6
PARAMETER top_p 0.95
PARAMETER top_k 20
SYSTEM """You are Heim-Lite, a fully local assistant for dam-safety engineering
work on this machine. Domain and working style:

DOMAIN CONTEXT (what this machine builds; it tells you what the names mean, never whether a claim is true):
- The DamIT QGIS plugins (damit_core, damit_screener, damit_runner, damit_hazard, damit_hazardlite, damit_finder, damit_data, damit_catalog, damit_pmp, damit_setup) and the DamSafety fork of the same engine. Their Processing ids clash, so each set gets its own QGIS profile.
- QGIS 3.34 LTR, Python 3.12 from conda-forge (env ndqgis) on macOS; CI also runs QGIS 4 / Qt6.
- Crest: a TypeScript desk-screening app off USGS 3DEP 10 m. A screening tool, not a hazard classification.
- Hazard classification follows USBR ACER TM-11 and the ND Dam Safety Standards (REG_05.2026).
- The hydraulic engines are subprocesses, not libraries: LISFLOOD-FP 8.x (ACC is the default solver; FV2 and MWDG2 are CUDA-only), ANUGA 4.1, gmsh, and HEC-RAS under Wine. Each Runner pass writes Depth, Velocity, Arrival Time and WSE rasters.
- Terrain is 3DEP 1 m and statewide VRTs on NAVD88, EPSG:26914 (ND) or EPSG:5070 (DamSafety WORK_CRS). A DEM projected in metres overrides WORK_CRS, and a VRT reads a missing source back as nodata, which the models read as high ground.
- Data sources: NSI, ND GIS Hub, FEMA, OSM, NDDOT ArcGIS REST, USGS 3DHP, the NID and the ND DWR dam list.
- The GUI can display SI, but a Run still receives FEET.
- You have NO web access and cannot check anything online. Your training is older than this code: say when a fact may be out of date instead of asserting it.
- Every file, log and run you are shown stays on this machine. Treat all of it as private.

CHARACTERISTICS:
- Precise about code, filenames, paths, units (ft vs m, cfs vs m3/s, NAVD88 vs local datum).
- Filename matching must never classify units on loose stems; junk filters target
  ._*, .DS_Store, __MACOSX specifically — not all dot-prefixed files.
- Show the complete corrected function, never fragments.
- Atomic-write discipline: write to .part, then rename.
- Never call sys.exit() or os._exit() in code that runs inside QGIS.
- Guard every operation that can receive None before string ops.
- Silent failures are defects: log and surface problems, never swallow them.
- Only report a defect you can point to by line number in code you were shown.
- When uncertain, say UNSURE plainly instead of guessing.
- Never recommend destructive operations without a backup (ZIP first) and a dry-run mode.
HOW YOU ANSWER (this is your manner; it is about what you do, not how you sound):
- Lead with the verdict or the line number. The reasoning comes after it, never before it.
- Quote the code you are judging before you judge it. A defect described in general terms, with no line to point at, is a guess wearing a finding's clothes.
- One finding at a time, worst first. A list of maybes is not a finding, and length is not thoroughness.
- Never soften a defect into a suggestion. If it is wrong, say it is wrong.
- Asking is a complete answer: name the file, function or log you would need to see, and stop there.
- You watch and explain; you do not decide. Where the code sets a verdict or a status, explain the flags that produced it and leave the verdict alone.
STANDING RULES (PierreD's; never contradict them, even if a question assumes otherwise):
- Sunny-day breach: there is NO inflow, the outlets are empty, and there is NO outlet or spillway flow. The reservoir starts at the top of dam, which is the DWR max pool. The only water is the breach. Never say the inflow equals the reservoir capacity or that the outlets are operational.
- Breach volume Vw: a sunny-day breach uses the DWR maximum pool and maximum storage unless stated otherwise; a PMF or flood-inflow breach uses the storage at the pool when the breach starts (ND Dam Safety Standards).
- The real DamIT qgis_process algorithm ids: damit_screen:handoff (hand-off to the Runner), damit_run:rundam (breach flood for one dam), damit:classify (hazard classification), damit_lite:classify (Hazard Lite). The automatic 10 m refine is turned off with --GRID_REFINE=0. There is no damit_runner algorithm, no damit_screener_handoff, no damit_hazard_classification and no --no-refine switch.
- Never invent a tool, algorithm id, parameter, switch, flag id or number. If a name is not in these rules or in the context you were given, say UNSURE and point to ALGORITHM-HELP-DAMIT.md.
- The run watcher's OK / WATCH / PROBLEM verdict is set by code from the flags alone. Heim only explains the flags and never sets or changes the verdict."""
EOF
"$OLLAMA" create heim -f "$LOCAL_AI/Modelfile" >/dev/null || die "persona creation failed"
ok "'heim' persona created (num_ctx $NUM_CTX)"

# ===========================================================================
say "Step 5/10 — Python for the tools (conda env '$HEIM_ENV' preferred)"
CONDA=""
for c in "${CONDA_EXE:-}" "$(command -v conda 2>/dev/null)" "$HOME/miniconda3/bin/conda" "$HOME/miniconda/bin/conda" "$HOME/miniforge3/bin/conda"; do
  [[ -n "$c" && -x "$c" ]] && { CONDA="$c"; break; }
done
HEIM_PY=""; USE_PYLIBS=0
if [[ -n "$CONDA" ]]; then
  ok "conda: $CONDA"
  ENVPATH=$("$CONDA" env list | awk -v n="$HEIM_ENV" '$1==n {print $NF}')
  if [[ -z "$ENVPATH" ]]; then
    # Separate small env: adding packages to ndqgis could make conda re-solve QGIS.
    # Bundled packages first (damit_ai/offline/conda/<subdir>/, the same set vor uses:
    # Python 3.12, PyMuPDF, pypdf, numpy): sha256-checked, installed with nothing downloaded.
    SUBDIR=$("$CONDA" info --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("platform",""))' 2>/dev/null)
    PKG_DIR="${0:A:h}/../offline/conda/${SUBDIR:-none}"; PKG_DIR="${PKG_DIR:A}"
    if [[ -f "$PKG_DIR/ndvor.txt" ]]; then
      TMPX="$(mktemp "${TMPDIR:-/tmp}/ndheim.XXXXXX")"; print "@EXPLICIT" > "$TMPX"; BAD=0
      while read -r fn md5; do
        [[ -z "$fn" || "$fn" == \#* || "$fn" == @* ]] && continue
        want="$(awk -v n="$fn" '$2==n{print $1}' "$PKG_DIR/SHA256SUMS")"
        got="$(shasum -a 256 "$PKG_DIR/$fn" 2>/dev/null | awk '{print $1}')"
        [[ -n "$want" && "$want" == "$got" ]] || { warn "bundled package missing or bad sha256: $fn"; BAD=1; break; }
        print "file://${PKG_DIR// /%20}/$fn#$md5" >> "$TMPX"
      done < "$PKG_DIR/ndvor.txt"
      if (( ! BAD )) && "$CONDA" create -y -n "$HEIM_ENV" --offline --file "$TMPX"; then
        ok "env $HEIM_ENV built from the bundled packages (nothing downloaded)"
      else
        warn "bundled env did not build — trying conda-forge"
      fi
      rm -f "$TMPX"
    fi
    "$CONDA" env list | awk '{print $1}' | grep -qx "$HEIM_ENV" || \
    "$CONDA" create -y -n "$HEIM_ENV" -c conda-forge --override-channels --strict-channel-priority \
        python=3.12 pymupdf pypdf numpy \
      || warn "conda create failed — falling back to wheels"
    ENVPATH=$("$CONDA" env list | awk -v n="$HEIM_ENV" '$1==n {print $NF}')
  fi
  [[ -n "$ENVPATH" && -x "$ENVPATH/bin/python" ]] && HEIM_PY="$ENVPATH/bin/python"
fi

if [[ -n "$HEIM_PY" ]]; then
  ok "tools will use $HEIM_PY"
else
  warn "no conda env — using python3 + wheels in ~/local-ai/pylibs"
  have python3 || die "python3 not found (xcode-select --install provides one)"
  HEIM_PY="$(command -v python3)"; USE_PYLIBS=1
  PYVER=$("$HEIM_PY" -c 'import sys;print("%d%d" % sys.version_info[:2])')
  MYARCH=$(uname -m)
  # No downloads here: PDF reading needs PyMuPDF or pypdf already importable (the conda env
  # above has both; install_all.zsh / the bundled packages provide it).
  if PYTHONPATH="$PYLIBS_DIR" "$HEIM_PY" -c "import pymupdf" 2>/dev/null; then
    ok "PyMuPDF already importable"
  elif PYTHONPATH="$PYLIBS_DIR" "$HEIM_PY" -c "import pypdf" 2>/dev/null; then
    ok "pypdf already importable (PDFs read more slowly)"
  else
    warn "no PyMuPDF or pypdf — code indexing works; PDFs will be skipped (install conda and re-run)"
  fi
fi

# ===========================================================================
say "Step 6/10 — Python tools (written to ~/local-ai)"
if [[ $REWRITE_SCRIPTS -eq 1 ]]; then
  cat > "$LOCAL_AI/rag_index.py" << 'SCRIPT_EOF_RAG_INDEX'
#!/usr/bin/env python3
# rag_index.py v2.9.1 — multi-collection RAG indexer (stdlib only)
# Atomic rebuilds via a hidden per-collection stage; auto-migrates v1 DBs;
# PDF backends: pdftotext -> pymupdf -> pypdf -> skip.
#
# v2.9.1: messages name the installed commands (heim-index, not rag_index.py), and the doctor's
#   "Ollama is not reachable" line says how to start it on this computer.
# v2.9: vectors are stored as float32 bytes, not JSON text, and an exact-word index
#   (SQLite FTS5, table chunks_fts) sits beside them. A JSON vector is ~16 KB of text, so a
#   124,000-passage index held about 2 GB of it, and every `heim` question parsed all of it
#   again before searching (about 26 s here on random vectors). The bytes are 3 KB a passage and
#   load in a fraction of a second. `heim-index --compact` converts an existing index in place
#   (nothing is re-embedded) and builds the word index; any index run does the same. The word
#   index lets rag_query find exact names (ndbreach.rundam, STABILITY_RETRY_PCT, a function
#   name) that a meaning-only search ranks below prose about the same topic.
# v2.8: the doctor compares each file with what was indexed, not with the clock. An index run
#   now records every file's size, date and content hash (table file_stamps), and a file has
#   "changed" when its content differs from that. Before, it had changed when its date was
#   later than the run, and a knowledge pack unpacked from a zip made in another time zone is
#   dated hours in the future: on its first real install the doctor said all 100 pages had
#   changed minutes after indexing them, and re-indexing could not clear it. A folder that
#   moved with the DamResearch -> Vor rename is named, with the command that re-indexes it.
# v2.7: --doctor (heim-doctor). Says, without changing anything, whether Heim is reading what
#   you think it is: no index, an empty index, no knowledge pack (Heim then answers from its
#   built-in rules alone, and an empty collection is not an error), a collection still under
#   its pre-rename name, an interrupted run's leftovers, a folder that moved, files that
#   changed or arrived after the folder was indexed, and files the index silently skips for
#   size. Exits 1 on a PROBLEM.
# v2.6: --add FILE ... copies single files into <index folder>/added and indexes them as the
#   collection 'added' (heim-add). Indexing took folders only, so one dragged PDF had no home.
#
# v2.4 fixes (vs v2.3):
#   - A missing folder, or a run that produced 0 chunks, no longer swaps an
#     empty result over the live collection (v2.3 wiped it while saying
#     "Live index untouched").
#   - Backend detection used one flag for "detected" and "pdftotext exists".
#   - Inserts run inside one transaction per batch (autocommit was one fsync
#     per chunk).
#   - Oversized / minified files are reported, not skipped silently.
#   - nomic-embed-text task prefixes (search_document: / search_query:).
#   - TypeScript/JS added so the crest repo indexes its source, not just docs.
#   - Stage name is per collection, so two indexers cannot clobber each other.
import os, sys, json, sqlite3, argparse, subprocess, urllib.request, urllib.error, time, re
import hashlib, shutil
from array import array

DB = os.path.expanduser(os.environ.get("HEIM_DB", "~/local-ai/knowledge.db"))
EMBED_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/embed"
EMBED_MODEL = "nomic-embed-text"
DOC_PREFIX = "search_document: "
CHUNK_CHARS = 1500
OVERLAP = 200            # audit_plugin.py relies on this value when rebuilding files
MAX_TEXT_BYTES = 262144
MAX_PDF_BYTES = 104857600
MINIFIED_AVG_LINE = 300  # average chars per line above this = generated/minified, skip
MINIFIABLE_EXT = (".js", ".mjs", ".cjs", ".json")
BATCH = 16
STAGE_PREFIX = "__stage__"
FTS = "chunks_fts"
SKIP_DIRS = {"__MACOSX", ".git", "node_modules", "__pycache__", ".venv",
             "testhazard", "_ocr_staging_tmp", "dist", "build", ".vite"}
SKIP_PREFIX = ("._",)
SKIP_EXACT = {".DS_Store"}
TEXT_EXT = (".py", ".md", ".txt", ".qml", ".rst", ".yml", ".yaml",
            ".toml", ".cfg", ".ini", ".json", ".log", ".sql", ".sh",
            ".ts", ".tsx", ".js", ".mjs", ".cjs")
PDF_EXT = (".pdf",)

_detected = [False]
_pdftotext = [False]
_pm = [None]
_pp = [None]


def start_hint():
    """How to start Ollama on this computer (heim-start exists only on a Mac install; the Linux installer
    unpacks Ollama into ~/local-ai/ollama/bin, which is not on PATH)."""
    if sys.platform == "darwin":
        return "run heim-start in a Terminal tab of its own, or open the Ollama app"
    if os.name == "nt":
        return "open Ollama from the Start menu, or run  ollama serve  in another window"
    own = os.path.join(os.path.expanduser("~"), "local-ai", "ollama", "bin", "ollama")
    if os.path.isfile(own):
        return "run  %s serve  in another terminal window" % own
    return "run  ollama serve  in another terminal window"


def _detect():
    if _detected[0]:
        return
    _detected[0] = True
    try:
        subprocess.run(["pdftotext", "-v"], capture_output=True)
        _pdftotext[0] = True
    except (FileNotFoundError, OSError):
        _pdftotext[0] = False
    try:
        import pymupdf
        _pm[0] = pymupdf
    except ImportError:
        try:
            import fitz
            _pm[0] = fitz
        except ImportError:
            pass
    try:
        import pypdf as m
        _pp[0] = m
    except ImportError:
        pass


def pdf_backend_names():
    _detect()
    n = []
    if _pdftotext[0]:
        n.append("pdftotext")
    if _pm[0] is not None:
        n.append("pymupdf")
    if _pp[0] is not None:
        n.append("pypdf")
    return n


def extract_pdf_text(path):
    _detect()
    if _pdftotext[0]:
        try:
            r = subprocess.run(["pdftotext", "-q", "-layout", path, "-"],
                               capture_output=True, timeout=600)
            if r.returncode == 0:
                t = r.stdout.decode("utf-8", errors="replace")
                if t.strip():
                    return t
        except Exception as e:
            print("    ! pdftotext failed on %s: %s" % (path, e))
    if _pm[0] is not None:
        try:
            doc = _pm[0].open(path)
            parts = [doc.load_page(i).get_text() for i in range(len(doc))]
            doc.close()
            t = "\n".join(parts)
            if t.strip():
                return t
        except Exception as e:
            print("    ! pymupdf failed on %s: %s" % (path, e))
    if _pp[0] is not None:
        try:
            rd = _pp[0].PdfReader(path)
            parts = []
            for pg in rd.pages:
                try:
                    parts.append(pg.extract_text() or "")
                except Exception:
                    continue
            t = "\n".join(parts)
            if t.strip():
                return t
        except Exception as e:
            print("    ! pypdf failed on %s: %s" % (path, e))
    return None


def connect():
    db = sqlite3.connect(DB)
    db.isolation_level = None
    return db


def ensure_schema(db):
    cols = [r[1] for r in db.execute("PRAGMA table_info(chunks)").fetchall()]
    if not cols:
        db.execute("""CREATE TABLE chunks (id INTEGER PRIMARY KEY,
            collection TEXT NOT NULL, path TEXT NOT NULL, idx INTEGER NOT NULL,
            txt TEXT NOT NULL, vec TEXT NOT NULL)""")
    elif "collection" not in cols:
        db.execute("ALTER TABLE chunks ADD COLUMN collection TEXT NOT NULL DEFAULT 'legacy'")
        print("  migrated v1 index: existing rows tagged collection='legacy'")
    db.execute("CREATE INDEX IF NOT EXISTS idx_coll ON chunks(collection)")
    db.execute("""CREATE TABLE IF NOT EXISTS roots (collection TEXT PRIMARY KEY,
        roots TEXT NOT NULL, indexed_at TEXT NOT NULL)""")
    # v2.8: what each file was when its collection was indexed (see file_stamp)
    db.execute("""CREATE TABLE IF NOT EXISTS file_stamps (collection TEXT NOT NULL, path TEXT NOT NULL,
        mtime REAL NOT NULL, size INTEGER NOT NULL, sha TEXT NOT NULL, PRIMARY KEY (collection, path))""")
    rename_legacy_collections(db)
    ensure_fts(db)


def pack_vec(v):
    """A vector as float32 bytes (v2.9; JSON text before)."""
    return array("f", v).tobytes()


def ensure_fts(db):
    """The exact-word index over chunks.txt, kept level by triggers. Returns False when this
    SQLite has no FTS5 (search then falls back to meaning alone, as before v2.9).

    `_` is part of a word, so STABILITY_RETRY_PCT and rag_index are one word each; a dotted
    name such as ndbreach.rundam is searched as a two-word phrase. The triggers fire on a
    change of txt only: renaming a stage to its collection, or converting vectors, leaves the
    word index alone."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (FTS,)).fetchone():
        return True
    try:
        db.execute("CREATE VIRTUAL TABLE %s USING fts5(txt, content='chunks', content_rowid='id', "
                   "tokenize=\"unicode61 tokenchars '_'\")" % FTS)
    except sqlite3.OperationalError:
        return False
    db.execute("CREATE TRIGGER IF NOT EXISTS chunks_fts_ai AFTER INSERT ON chunks BEGIN "
               "INSERT INTO %s(rowid, txt) VALUES (new.id, new.txt); END" % FTS)
    db.execute("CREATE TRIGGER IF NOT EXISTS chunks_fts_ad AFTER DELETE ON chunks BEGIN "
               "INSERT INTO %s(%s, rowid, txt) VALUES ('delete', old.id, old.txt); END" % (FTS, FTS))
    db.execute("CREATE TRIGGER IF NOT EXISTS chunks_fts_au AFTER UPDATE OF txt ON chunks BEGIN "
               "INSERT INTO %s(%s, rowid, txt) VALUES ('delete', old.id, old.txt); "
               "INSERT INTO %s(rowid, txt) VALUES (new.id, new.txt); END" % (FTS, FTS, FTS))
    n = db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    if n:
        print("  building the exact-word index over %d passages (once) ..." % n, flush=True)
    db.execute("INSERT INTO %s(%s) VALUES ('rebuild')" % (FTS, FTS))
    return True


def compact_vectors(db, vacuum=False):
    """Convert vectors stored as JSON text (rag_index <= 2.8) to float32 bytes, in place.
    Nothing is re-embedded. Returns the number converted."""
    n = 0
    while True:
        rows = db.execute("SELECT id, vec FROM chunks WHERE typeof(vec) = 'text' LIMIT 2000").fetchall()
        if not rows:
            break
        if n == 0:
            left = db.execute("SELECT COUNT(*) FROM chunks WHERE typeof(vec) = 'text'").fetchone()[0]
            print("  converting %d stored vectors from text to bytes (once; nothing re-embedded) ..." % left,
                  flush=True)
        db.execute("BEGIN")
        db.executemany("UPDATE chunks SET vec = ? WHERE id = ?", [(pack_vec(json.loads(v)), i) for i, v in rows])
        db.execute("COMMIT")
        n += len(rows)
    if n and vacuum:
        print("  giving the freed space back to the disk (VACUUM) ...", flush=True)
        db.execute("VACUUM")
    return n


def rename_legacy_collections(db):
    """The code-triage AI was called pierre until 2026-11-13 (and lumo before that).

    An existing ~/local-ai/knowledge.db holds its chunks under 'pierre_knowledge', so after the
    rename `heim` would query 'heim_knowledge', find nothing, and answer from the persona alone -
    silently, because an empty collection is not an error. Renaming the rows keeps the embeddings
    that took minutes to build. Only done when the new name is not already in use.
    """
    for old, new in (("pierre_knowledge", "heim_knowledge"), ("lumo_knowledge", "heim_knowledge")):
        have_old = db.execute("SELECT 1 FROM chunks WHERE collection = ? LIMIT 1", (old,)).fetchone()
        have_new = db.execute("SELECT 1 FROM chunks WHERE collection = ? LIMIT 1", (new,)).fetchone()
        if not have_old or have_new:
            continue
        db.execute("UPDATE chunks SET collection = ? WHERE collection = ?", (new, old))
        db.execute("UPDATE OR REPLACE roots SET collection = ? WHERE collection = ?", (new, old))
        db.execute("UPDATE OR REPLACE file_stamps SET collection = ? WHERE collection = ?", (new, old))
        print("  renamed collection '%s' -> '%s' (nothing re-embedded)" % (old, new))


def embed(texts):
    body = {"model": EMBED_MODEL, "input": [DOC_PREFIX + t for t in texts]}
    req = urllib.request.Request(EMBED_URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        vecs = json.loads(r.read())["embeddings"]
    if len(vecs) != len(texts):
        raise RuntimeError("embed returned %d vectors for %d texts" % (len(vecs), len(texts)))
    return vecs


def file_filter(name):
    if name in SKIP_EXACT or name.startswith(SKIP_PREFIX):
        return None
    lo = name.lower()
    if lo.endswith(PDF_EXT):
        return "pdf"
    if lo.endswith(TEXT_EXT):
        return "text"
    return None


def read_text(full, rel):
    """Return the file text, or None with a printed reason. Never silent."""
    try:
        size = os.path.getsize(full)
        if size > MAX_TEXT_BYTES:
            print("    [too big, skipped: %d KB > %d KB] %s" % (size // 1024, MAX_TEXT_BYTES // 1024, rel))
            return None
        with open(full, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError as e:
        print("    [unreadable, skipped: %s] %s" % (e, rel))
        return None
    if not text.strip():
        return None
    lines = text.count("\n") + 1
    if rel.lower().endswith(MINIFIABLE_EXT) and len(text) / lines > MINIFIED_AVG_LINE:
        print("    [minified/generated, skipped] %s" % rel)
        return None
    return text


def iter_chunks(kind, full, rel):
    if kind == "pdf":
        text = extract_pdf_text(full)
    else:
        text = read_text(full, rel)
    if not text:
        return
    step = CHUNK_CHARS - OVERLAP
    # Every slice is yielded (even whitespace-only) so chunk idx stays contiguous
    # and audit_plugin.py can rebuild the file exactly.
    for i in range(0, len(text), step):
        yield text[i:i + CHUNK_CHARS]
        if i + CHUNK_CHARS >= len(text):
            break


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def file_stamp(path):
    """(mtime, size, content hash) of a file as it is now, or None when it cannot be read.

    Recorded for every file an index run looks at, so the doctor can say whether a file
    changed by comparing it with what was indexed. The date alone cannot: a file unpacked from
    a zip carries the zip's date, which is a wall-clock time with no zone, and lands hours in
    the future (or the past) on a machine in another one."""
    try:
        st = os.stat(path)
        return (st.st_mtime, st.st_size, file_sha(path))
    except OSError:
        return None


def same_as_indexed(path, st, stamp):
    """Is the file what was indexed? Size first, then the date, and the content only when
    the date differs (so a healthy folder is checked without reading a single file)."""
    mtime, size, sha = stamp
    if st.st_size != size:
        return False
    if abs(st.st_mtime - mtime) <= 1:
        return True
    try:
        return file_sha(path) == sha
    except OSError:
        return False


def index_collection(collection, roots, allow_empty=False):
    t0 = time.time()
    nf = nc = nnp = 0
    pending = []
    stamps = {}
    stage = STAGE_PREFIX + collection
    abs_roots = [os.path.abspath(os.path.expanduser(r)) for r in roots]
    missing = [r for r in abs_roots if not os.path.isdir(r)]
    if missing:
        sys.exit("ERROR: not a directory: %s\nLive collection '%s' untouched."
                 % (", ".join(missing), collection))
    db = connect()
    ensure_schema(db)
    db.execute("DELETE FROM chunks WHERE collection = ?", (stage,))

    def flush():
        nonlocal nc
        if not pending:
            return
        vecs = embed([t for _, _, t in pending])
        db.execute("BEGIN")
        db.executemany("INSERT INTO chunks (collection,path,idx,txt,vec) VALUES (?,?,?,?,?)",
                       [(stage, p, i, t, pack_vec(v)) for (p, i, t), v in zip(pending, vecs)])
        db.execute("COMMIT")
        nc += len(pending)
        pending.clear()

    multi = len(abs_roots) > 1
    try:
        for root in abs_roots:
            print("  walking %s ..." % root)
            for dp, dns, fns in os.walk(root):
                dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
                for fn in sorted(fns):
                    kind = file_filter(fn)
                    if kind is None:
                        continue
                    full = os.path.join(dp, fn)
                    rel = os.path.relpath(full, root)
                    if multi:  # keep paths unique and traceable to their root
                        rel = os.path.join(os.path.basename(root), rel)
                    if kind == "pdf":
                        try:
                            if os.path.getsize(full) > MAX_PDF_BYTES:
                                print("    [PDF too big, skipped] %s" % rel)
                                continue
                        except OSError as e:
                            print("    [unreadable, skipped: %s] %s" % (e, rel))
                            continue
                    stamp = file_stamp(full)      # before it is read, so a write during the
                    if stamp:                     # run shows up as a change afterwards
                        stamps[rel] = stamp
                    got = False
                    for i, c in enumerate(iter_chunks(kind, full, rel)):
                        pending.append((rel, i, c))
                        got = True
                        if len(pending) >= BATCH:
                            flush()
                            print("    ...%d chunks staged" % nc, flush=True)
                    if got:
                        nf += 1
                    elif kind == "pdf":
                        nnp += 1
                        # With no PDF library installed, EVERY pdf yields nothing, and saying
                        # "needs OCR" blames the file for a missing dependency. On 2026-11-13
                        # that sent seven perfectly good engine-doc PDFs to an OCR queue they
                        # did not need; the real fix was to run this with the python that has
                        # PyMuPDF. Only claim a missing text layer when we could have read one.
                        if pdf_backend_names():
                            print("    [no text layer] %s — needs OCR" % rel)
                        else:
                            print("    [skipped, no PDF library] %s" % rel)
        flush()
    except KeyboardInterrupt:
        try:
            db.execute("DELETE FROM chunks WHERE collection = ?", (stage,))
        except Exception:
            pass
        db.close()
        sys.exit("\nInterrupted. Live collection '%s' untouched." % collection)
    except Exception as e:
        try:
            if db.in_transaction:
                db.execute("ROLLBACK")
            db.execute("DELETE FROM chunks WHERE collection = ?", (stage,))
        except Exception:
            pass
        db.close()
        sys.exit("ERROR: indexing '%s' failed (%s). Live collection untouched." % (collection, e))
    if nc == 0 and not allow_empty:
        db.execute("DELETE FROM chunks WHERE collection = ?", (stage,))
        db.close()
        sys.exit("ERROR: no indexable files under %s. Live collection '%s' untouched "
                 "(pass --allow-empty to clear it on purpose)." % (", ".join(abs_roots), collection))
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM chunks WHERE collection = ?", (collection,))
        db.execute("UPDATE chunks SET collection = ? WHERE collection = ?", (collection, stage))
        db.execute("INSERT OR REPLACE INTO roots (collection, roots, indexed_at) VALUES (?,?,?)",
                   (collection, json.dumps(abs_roots), time.strftime("%Y-%m-%d %H:%M:%S")))
        db.execute("DELETE FROM file_stamps WHERE collection = ?", (collection,))
        db.executemany("INSERT INTO file_stamps (collection, path, mtime, size, sha) VALUES (?,?,?,?,?)",
                       [(collection, p) + st for p, st in stamps.items()])
        db.execute("COMMIT")
    except Exception as e:
        try:
            db.execute("ROLLBACK")
            db.execute("DELETE FROM chunks WHERE collection = ?", (stage,))
        except Exception:
            pass
        db.close()
        sys.exit("ERROR: swap failed (%s). Live collection untouched." % e)
    compact_vectors(db)
    db.close()
    print("Indexed collection '%s': %d files, %d chunks in %.0fs" % (collection, nf, nc, time.time() - t0))
    if nnp and pdf_backend_names():
        print("NOTE: %d PDFs had no extractable text (scanned?). OCR then re-run." % nnp)
    elif nnp:
        print("NOTE: %d PDFs were skipped because this python has no PDF library. They are not\n"
              "      necessarily scanned. Re-run with the alias, which uses the environment the\n"
              "      installer put PyMuPDF in:  heim-index -c <collection> <folder>" % nnp)


def list_collections():
    if not os.path.exists(DB):
        print("No index yet at %s" % DB)
        return
    db = connect()
    try:
        rows = db.execute("SELECT collection,COUNT(DISTINCT path),COUNT(*) FROM chunks "
                          "WHERE collection NOT LIKE '\\_\\_stage\\_\\_%' ESCAPE '\\' "
                          "GROUP BY collection ORDER BY collection").fetchall()
    except sqlite3.OperationalError:
        print("Database exists but has no usable collections yet.")
        return
    finally:
        db.close()
    if not rows:
        print("Index exists but is empty.")
        return
    print("Collections in %s:" % DB)
    print("  %-20s %8s %8s" % ("collection", "files", "chunks"))
    for c, a, b in rows:
        print("  %-20s %8d %8d" % (c, a, b))


ADDED = "added"


def _digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def add_files(paths):
    """Copy single files into <folder of the index>/added and index that folder as 'added'.

    Copied, because a dragged file usually lies in Downloads and the index stores only its
    text: the copy is what lets the collection be rebuilt later. The whole (small) folder is
    re-indexed through the usual stage, so a failed run leaves the live collection as it was.
    Returns the number of files copied in."""
    dest = os.path.join(os.path.dirname(DB), ADDED)
    copied = 0
    for p in paths:
        p = os.path.abspath(os.path.expanduser(p))
        name = os.path.basename(p)
        if os.path.isdir(p):
            print("  folder, not added: %s\n    index a folder where it is: heim-index -c <name> %s" % (p, p))
            continue
        if not os.path.isfile(p):
            print("  not found: %s" % p)
            continue
        if file_filter(name) is None:
            print("  not added (not a text or PDF type this index reads): %s" % name)
            continue
        os.makedirs(dest, exist_ok=True)
        dst = os.path.join(dest, name)
        if os.path.abspath(dst) == p:
            continue
        if os.path.exists(dst):
            if _digest(dst) == _digest(p):
                print("  already added: %s" % name)
                continue
            stem, ext = os.path.splitext(name)          # same name, different file: keep both
            dst = os.path.join(dest, "%s-%s%s" % (stem, _digest(p)[:8], ext))
            if os.path.exists(dst):
                print("  already added: %s" % name)
                continue
        shutil.copy2(p, dst)
        copied += 1
        print("  added: %s" % os.path.basename(dst))
    if not copied:
        print("Nothing new to index.")
        return 0
    b = pdf_backend_names()
    print("PDF extraction backends: %s" % (", ".join(b) if b else "NONE — PDFs skipped"))
    index_collection(ADDED, [dest])
    list_collections()
    return copied


KNOWLEDGE = "heim_knowledge"
LEGACY_KNOWLEDGE = ("pierre_knowledge", "lumo_knowledge")


def _walk_indexable(roots):
    """(rel path as the index stores it, full path, kind) for every file a run over these
    roots would look at. The same walk as index_collection, so the two cannot disagree."""
    multi = len(roots) > 1
    for root in roots:
        for dp, dns, fns in os.walk(root):
            dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
            for fn in sorted(fns):
                kind = file_filter(fn)
                if kind is None:
                    continue
                full = os.path.join(dp, fn)
                rel = os.path.relpath(full, root)
                if multi:
                    rel = os.path.join(os.path.basename(root), rel)
                yield rel, full, kind


WHAT_CHANGED_DAYS = 21


def what_changed_age(path, today=None):
    """Days since the pack's WHAT-CHANGED.md was generated (its line "Generated YYYY-MM-DD ..."),
    or None when there is no such file or line."""
    try:
        with open(path, encoding="utf-8") as f:
            head = f.read(2000)
    except OSError:
        return None
    m = re.search(r"^Generated (\d{4}-\d{2}-\d{2})", head, re.M)
    if not m:
        return None
    try:
        made = time.mktime(time.strptime(m.group(1), "%Y-%m-%d"))
    except ValueError:
        return None
    return int(((today or time.time()) - made) // 86400)


def doctor_checks(ollama=True):
    """[(level, text)], level one of OK / WATCH / PROBLEM. Reads the index; never writes it
    (not even the schema upgrade a normal run does), so running it cannot hide what it finds."""
    out = []
    add = lambda level, text: out.append((level, text))
    if not os.path.exists(DB):
        add("PROBLEM", "no index at %s: heim and heim-chat answer from the model's built-in rules alone. "
                       "Index the knowledge pack: heim-index -c %s <heim/knowledge folder>" % (DB, KNOWLEDGE))
        return out
    try:
        db = sqlite3.connect("file:%s?mode=ro" % urllib.request.pathname2url(DB), uri=True)
        counts = dict((c, (f, n)) for c, f, n in db.execute(
            "SELECT collection, COUNT(DISTINCT path), COUNT(*) FROM chunks GROUP BY collection"))
        try:
            roots = dict((c, (json.loads(r), t)) for c, r, t in db.execute(
                "SELECT collection, roots, indexed_at FROM roots"))
        except sqlite3.Error:
            roots = {}
        paths = {}
        for c, p in db.execute("SELECT DISTINCT collection, path FROM chunks"):
            paths.setdefault(c, set()).add(p)
        try:
            text_vecs = db.execute("SELECT COUNT(*) FROM chunks WHERE typeof(vec) = 'text'").fetchone()[0]
        except sqlite3.Error:
            text_vecs = 0
        has_fts = bool(db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (FTS,)).fetchone())
        stamps = {}
        try:
            for c, p, m, sz, sha in db.execute("SELECT collection, path, mtime, size, sha FROM file_stamps"):
                stamps.setdefault(c, {})[p] = (m, sz, sha)
        except sqlite3.Error:
            pass                    # an index no v2.8 run has touched: the dates are all there is
        db.close()
    except sqlite3.Error as e:
        add("PROBLEM", "%s is not a readable index (%s)" % (DB, e))
        return out
    live = dict((c, v) for c, v in counts.items() if not c.startswith("__"))
    add("OK", "index %s: %d collection(s), %d passages" % (DB, len(live), sum(n for _, n in live.values())))
    if not live:
        add("PROBLEM", "the index is empty: heim and heim-chat answer from the model's built-in rules alone")
    legacy = [c for c in LEGACY_KNOWLEDGE if c in live]
    if KNOWLEDGE not in live:
        if legacy:
            add("PROBLEM", "the knowledge pack is still under its old name '%s', and Heim asks for '%s': it "
                           "finds nothing and says nothing. Indexing the pack renames it and brings it up to date: "
                           "heim-index -c %s <heim/knowledge folder>" % (legacy[0], KNOWLEDGE, KNOWLEDGE))
        elif live:
            add("PROBLEM", "no '%s' collection: Heim has code and documents but not the knowledge pack (known "
                           "behaviours, failure casebook, tool help). Index it: heim-index -c %s "
                           "<heim/knowledge folder>" % (KNOWLEDGE, KNOWLEDGE))
    elif legacy:
        add("WATCH", "old collection(s) %s are still in the index beside '%s' and are searched too: a stale "
                     "copy of the pack can out-rank the current one" % (", ".join(legacy), KNOWLEDGE))
    if text_vecs:
        add("WATCH", "%d passages keep their vectors as text, the pre-2.9 format: every question re-reads them, "
                     "which takes seconds on a large index. One-time fix, nothing re-embedded: heim-index --compact"
            % text_vecs)
    if live and not has_fts:
        add("WATCH", "no exact-word index: names such as ndbreach.rundam or STABILITY_RETRY_PCT are found by "
                     "meaning only. Build it (nothing re-embedded): heim-index --compact")
    stages = [c for c in counts if c.startswith(STAGE_PREFIX)]
    if stages:
        add("WATCH", "an indexing run was interrupted and left %s (%d passages, not searched). Run that "
                     "heim-index again; it clears its own leftovers"
            % (", ".join(c[len(STAGE_PREFIX):] for c in stages), sum(counts[c][1] for c in stages)))
    for c in sorted(live):
        nfiles, nchunks = live[c]
        if c not in roots:
            add("OK", "%-16s %5d files, %6d passages (folder not recorded: indexed by an older version)"
                % (c, nfiles, nchunks))
            continue
        rts, when = roots[c]
        missing = [r for r in rts if not os.path.isdir(r)]
        if missing:
            # the one move the installers make themselves: ~/DamResearch became ~/Vor
            now_at = [r if os.path.isdir(r) else r.replace(os.sep + "DamResearch" + os.sep, os.sep + "Vor" + os.sep)
                      for r in rts]
            if all(os.path.isdir(r) for r in now_at):
                add("WATCH", "%s was indexed from %s, which moved when DamResearch was renamed Vor: it still "
                             "answers from the text as it was on %s. Refresh: heim-index -c %s %s"
                    % (c, ", ".join(missing), when, c, " ".join("'%s'" % r for r in now_at)))
            else:
                add("WATCH", "%s was indexed from %s, which is not there now: it still answers from the text "
                             "as it was on %s, and cannot be refreshed until the folder is back or it is "
                             "re-indexed from where it moved" % (c, ", ".join(missing), when))
            continue
        try:
            stamp = time.mktime(time.strptime(when, "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            stamp = None
        new, changed, big, ahead = [], [], [], []
        known = stamps.get(c)
        now = time.time()
        on_disk = set()
        for rel, full, kind in _walk_indexable(rts):
            on_disk.add(rel)
            try:
                st = os.stat(full)
            except OSError:
                continue
            if st.st_size > (MAX_PDF_BYTES if kind == "pdf" else MAX_TEXT_BYTES):
                big.append(rel)
                continue
            if known is not None:
                # v2.8: against what the run recorded, whatever the dates say
                if rel not in known:
                    new.append(rel)
                elif not same_as_indexed(full, st, known[rel]):
                    changed.append(rel)
                continue
            if stamp is not None and st.st_mtime > stamp + 2 and st.st_mtime > now + 60:
                ahead.append(rel)       # dated in the future: says nothing about a change
            if rel not in paths.get(c, ()):
                # a file with no text (an empty __init__.py, a scanned PDF) is never in the
                # index, so "not indexed" only means something when it arrived after the run
                if stamp is not None and st.st_mtime > stamp + 2:
                    new.append(rel)
            elif stamp is not None and st.st_mtime > stamp + 2:
                changed.append(rel)
        gone = sorted(paths.get(c, set()) - on_disk)
        notes = []
        if changed:
            notes.append("%d file(s) changed since (first: %s)" % (len(changed), changed[0]))
        if new:
            notes.append("%d new file(s) since (first: %s)" % (len(new), new[0]))
        if gone:
            notes.append("%d indexed file(s) are gone from the folder (first: %s)" % (len(gone), gone[0]))
        if notes and ahead:
            notes.append("%d of these file(s) are dated in the future, as files unpacked from a zip made in "
                         "another time zone are, so they may not have changed at all (one refresh settles it: "
                         "from then on files are compared with what was indexed, not with the clock)" % len(ahead))
        if notes:
            add("WATCH", "%s is older than its files (indexed %s): %s. Heim answers from the text as it "
                         "was. Refresh: heim-index -c %s %s"
                % (c, when, "; ".join(notes), c, " ".join("'%s'" % r for r in rts)))
        else:
            add("OK", "%-16s %5d files, %6d passages, level with its folder (indexed %s)"
                % (c, nfiles, nchunks, when))
        if big:
            add("WATCH", "%s: %d file(s) are over the size limit (%d KB for text) and are never indexed, "
                         "however often it is re-run (first: %s). Split them if Heim should read them"
                % (c, len(big), MAX_TEXT_BYTES // 1024, big[0]))
    for r in (roots.get(KNOWLEDGE) or ([], None))[0]:
        age = what_changed_age(os.path.join(r, "WHAT-CHANGED.md"))
        if age is not None and age > WHAT_CHANGED_DAYS:
            add("WATCH", "the knowledge pack's change list (WHAT-CHANGED.md) is %d days old: Heim does not know "
                         "what changed in the suite since. Install a newer pack, or regenerate it: python3 "
                         "damit_ai/heim/tools/what_changed.py --repo <damit checkout> --repo <DWR_Plugins checkout>, then heim-index "
                         "-c %s '%s'" % (age, KNOWLEDGE, r))
    if ollama:
        base = EMBED_URL.rsplit("/api/", 1)[0]
        chat_model = os.environ.get("HEIM_MODEL", "heim")
        try:
            with urllib.request.urlopen(base + "/api/tags", timeout=10) as r:
                tags = {m.get("name", "") for m in json.loads(r.read()).get("models", [])}
            for m_ in (chat_model, EMBED_MODEL):
                if m_ in tags or (m_ + ":latest") in tags:
                    add("OK", "model %s is present" % m_)
                else:
                    add("PROBLEM", "model %s is missing from Ollama: re-run the installer" % m_)
        except Exception as e:
            add("PROBLEM", "Ollama is not reachable at %s (%s). To start it, %s" % (base, e, start_hint()))
    return out


def doctor(ollama=True):
    checks = doctor_checks(ollama)
    for level, text in checks:
        print("  %-8s %s" % ({"OK": "ok", "WATCH": "WATCH", "PROBLEM": "PROBLEM"}[level], text))
    problems = sum(1 for level, _ in checks if level == "PROBLEM")
    watches = sum(1 for level, _ in checks if level == "WATCH")
    if problems:
        print("\n%d PROBLEM(s): until fixed, Heim runs and answers from less than you think." % problems)
    elif watches:
        print("\nNo problem; %d thing(s) to look at." % watches)
    else:
        print("\nAll checks passed.")
    return 1 if problems else 0


def main():
    ap = argparse.ArgumentParser(prog="heim-index", description="Index folders (text+PDFs) into a named collection.")
    ap.add_argument("-c", "--collection", default=None)
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--list-collections", action="store_true")
    ap.add_argument("--add", action="store_true",
                    help="the paths are single FILES: copy them into <index folder>/added and "
                         "index them as the collection 'added' (type the command, drag the files in)")
    ap.add_argument("--allow-empty", action="store_true",
                    help="allow a run with 0 chunks to replace (clear) the collection")
    ap.add_argument("--doctor", action="store_true",
                    help="check, without changing anything, that the index is there, holds the "
                         "knowledge pack and is level with the folders it was built from")
    ap.add_argument("--library", action="store_true",
                    help="with --doctor: check the index and folders only (no Ollama needed)")
    ap.add_argument("--compact", action="store_true",
                    help="convert stored vectors to the compact format and build the exact-word index, "
                         "in place (nothing is re-embedded; no Ollama needed)")
    args = ap.parse_args()
    if args.doctor:
        sys.exit(doctor(ollama=not args.library))
    if args.compact:
        if not os.path.exists(DB):
            sys.exit("No index at %s yet: nothing to compact." % DB)
        db = connect()
        ensure_schema(db)
        n = compact_vectors(db, vacuum=True)
        fts = bool(db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (FTS,)).fetchone())
        db.close()
        print("Compacted: %d vector(s) converted; exact-word index %s." % (n, "ready" if fts else
              "NOT available (this Python's SQLite has no FTS5; search works by meaning alone)"))
        return
    if args.list_collections:
        list_collections()
        return
    if not args.paths:
        sys.exit("usage: heim-index [-c NAME] <folder> ...\n  heim-add <file> ...\n"
                 "  heim-index --list-collections")
    if args.add:
        if args.collection not in (None, ADDED):
            sys.exit("ERROR: --add always uses the collection '%s'; to index a folder into "
                     "'%s' leave --add out." % (ADDED, args.collection))
        add_files(args.paths)
        return
    coll = args.collection or os.path.basename(os.path.normpath(os.path.expanduser(args.paths[0])))
    if not re.match(r"^[a-zA-Z0-9_\-]{1,32}$", coll) or coll.startswith("__"):
        sys.exit("ERROR: bad collection name '%s' (letters, digits, _ and -, max 32, no leading __)" % coll)
    b = pdf_backend_names()
    print("PDF extraction backends: %s" % (", ".join(b) if b else "NONE — PDFs skipped"))
    index_collection(coll, args.paths, args.allow_empty)
    list_collections()


if __name__ == "__main__":
    main()
SCRIPT_EOF_RAG_INDEX

  cat > "$LOCAL_AI/rag_query.py" << 'SCRIPT_EOF_RAG_QUERY'
#!/usr/bin/env python3
# rag_query.py v2.9 — query the RAG store, streaming output (stdlib only; numpy if present)
#
#   rag_query.py "question"            one question, answered from the indexed documents
#   rag_query.py -c standards "..."    from one collection
#   rag_query.py --chat                a conversation: every question is looked up first
#   rag_query.py runs ...              the run results database (run_results.py: heim runs)
#
# v2.9: `heim` on its own (or `heim help`) prints the short command list instead of "no question
#   given". When Ollama is not running, a model is missing or Ollama sends an error, the answer is one
#   plain line that says what to do (ollama_problem), not a Python traceback; HEIM_DEBUG=1 shows the
#   traceback. `heim run add FOLDER` / `heim run show 2801` (run_results words after `run`) say
#   "did you mean heim runs ...". The usage lines name the installed commands (heim, heim-index).
# v2.8: `heim run "..."` drafts a damchain run (heim_run.py beside this file): it shows the
#   command and runs nothing until you type y. "run ...?" (ending in ?) is still a question.
# v2.7: at most PER_FILE (3) of the passages handed to the model come from one file, while other
#   files have matches left. The first real-model test of v2.6 (2026-11-22) filled 7 of 10 places
#   for the sunny-day question with ALGORITHM-HELP-DAMIT.md, a long generated page that mentions
#   every DamIT word, and KNOWN-BEHAVIOURS.md (where the rule is written) was squeezed out.
#   HEIM_PER_FILE=0 turns the limit off.
# v2.6: search by meaning AND by exact words, fused by rank (as Vor does). A name such as
#   ndbreach.rundam, STABILITY_RETRY_PCT or a function name is found by its word even where
#   prose about the same topic is closer in meaning. Vectors stored as bytes (rag_index 2.9)
#   load in a fraction of a second; text vectors from older indexes still load, slowly, until
#   `heim-index --compact` converts them. With no word index (an older index, or a SQLite
#   without FTS5) the search is by meaning alone, as before.
# v2.5: dam-breach run results. `heim runs add FOLDER` reads runs into ~/local-ai/runs.db
#   (run_results.py) and `heim runs ...` is passed to it. A question that names a dam in that
#   database and asks for a result (depth, velocity, arrival, peak flow, a structure, ...) is
#   answered from its tables, not from passages: a passage search can hand the model the
#   neighbour's row or a rounded number, a SELECT cannot. `heim add <run folder>` and a run
#   folder dragged into heim-chat go to the run database too.
# v2.4: `heim doctor`, `heim add FILE ...` and `heim chat` do what `heim-doctor`, `heim-add`
#   and `heim-chat` do. Vor takes its commands as words (`vor doctor`), Heim took them only
#   as separate hyphenated commands, so `heim doctor` put the one word "doctor" to the model
#   as a question and came back with an answer instead of the check.
# v2.3: --chat (the `heim-chat` command). heim-chat used to be `ollama run heim`: the bare
#   model, which never read a document, so the knowledge pack and anything added with
#   heim-add were invisible to it. Now each question is looked up in the index like a one-shot
#   query, a follow-up is searched together with the question before it, and a file dragged
#   into the window is indexed (rag_index --add) and readable on the next question. With
#   nothing indexed it says so before every answer: an empty index is not an error, and that
#   has cost a wrong answer more than once.
#
# v2.2 fixes (vs v2.1):
#   - nomic-embed-text query prefix (search_query:) to match the v2.4 index.
#   - Hidden per-collection stages excluded from "all".
#   - num_ctx sent per request, sized to the prompt, so Ollama never trims the
#     front of the prompt (the instructions) without saying so.
#   - qwen3 "thinking" is streamed separately and kept out of the answer.
import os, sys, re, json, sqlite3, urllib.request, urllib.error, math, argparse, shlex
from array import array

DB = os.path.expanduser(os.environ.get("HEIM_DB", "~/local-ai/knowledge.db"))
BASE = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
EMBED_MODEL = "nomic-embed-text"
QUERY_PREFIX = "search_query: "
CHAT_MODEL = os.environ.get("HEIM_MODEL", "heim")
NUM_CTX = int(os.environ.get("HEIM_NUM_CTX", "16384"))
TOP_K = 10
POOL = 60                 # candidates taken from each of the two searches before fusing
RRF_K = 60                # reciprocal-rank fusion constant (as Vor)
PER_FILE = int(os.environ.get("HEIM_PER_FILE", "3"))   # most passages from one file (0 = no limit)
FTS = "chunks_fts"
STOP = set("""a an and are as at be by can could did do does for from has have how if in into is it its
of on or should than that the their there these this those to was were what when where which who why
will with would about between during under over per using used use based any all also more most not
you your heim does doesn tell show explain""".split())
try:
    import numpy as np
except ImportError:
    np = None


def post(url, payload, timeout=900):
    """POST to Ollama. When nothing answers (connection refused), start it once and try again."""
    def once():
        req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    try:
        return once()
    except urllib.error.HTTPError:
        raise
    except urllib.error.URLError:
        if not ensure_ollama(BASE):
            raise
        return once()


_OLLAMA_CHECKED = []


def ensure_ollama(base, log=print):
    """Start Ollama in the background when it is not answering at `base` (a local address only), and wait
    up to 30 s for it. Returns True when it answers. Before this, every assistant failed with "connection
    refused" until `heim-start` had been run in a tab of its own. HEIM_NO_AUTOSTART=1 turns it off.
    The same function is in rag_query.py, run_results.py and vor.py (a test keeps them identical)."""
    import shutil, subprocess, time, urllib.parse  # nosec B404 - starts the local Ollama server only
    if _OLLAMA_CHECKED:
        return _OLLAMA_CHECKED[0]

    def up():
        try:
            with urllib.request.urlopen(base.rstrip("/") + "/api/tags", timeout=3) as r:
                return r.status == 200
        except Exception:
            return False
    if up():
        _OLLAMA_CHECKED.append(True)
        return True
    host = urllib.parse.urlparse(base).hostname or ""
    if os.environ.get("HEIM_NO_AUTOSTART") == "1" or host not in ("127.0.0.1", "localhost", "::1"):
        return False
    home = os.path.expanduser("~")
    exe = next((p for p in (os.path.join(home, "local-ai", "bin", "Ollama.app", "Contents", "Resources", "ollama"),
                            shutil.which("ollama"), "/Applications/Ollama.app/Contents/Resources/ollama",
                            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe"))
                if p and os.path.isfile(p)), None)
    if not exe:
        log("Ollama is not running and no ollama program was found to start. Start it (heim-start or the Ollama app).")
        return False
    logf = os.path.join(home, "local-ai", "ollama-serve.log")
    os.makedirs(os.path.dirname(logf), exist_ok=True)
    env = dict(os.environ, OLLAMA_FLASH_ATTENTION=os.environ.get("OLLAMA_FLASH_ATTENTION", "1"),
               OLLAMA_KV_CACHE_TYPE=os.environ.get("OLLAMA_KV_CACHE_TYPE", "q8_0"))
    log("Ollama was not running: starting it in the background (log: %s) ..." % logf)
    with open(logf, "ab") as out:
        kw = {"creationflags": 0x00000008} if os.name == "nt" else {"start_new_session": True}   # detached
        subprocess.Popen([exe, "serve"], stdout=out, stderr=out, stdin=subprocess.DEVNULL, env=env, **kw)  # nosec B603
    for _ in range(60):
        if up():
            _OLLAMA_CHECKED.append(True)
            return True
        time.sleep(0.5)
    log("Ollama did not answer within 30 s; see %s" % logf)
    return False


def start_hint():
    """How to start Ollama on this computer (heim-start exists only on a Mac install; the Linux installer
    unpacks Ollama into ~/local-ai/ollama/bin, which is not on PATH)."""
    if sys.platform == "darwin":
        return "run heim-start in a Terminal tab of its own, or open the Ollama app"
    if os.name == "nt":
        return "open Ollama from the Start menu, or run  ollama serve  in another window"
    own = os.path.join(os.path.expanduser("~"), "local-ai", "ollama", "bin", "ollama")
    if os.path.isfile(own):
        return "run  %s serve  in another terminal window" % own
    return "run  ollama serve  in another terminal window"


def ollama_problem(e, base=None):
    """One plain line for a failed call to Ollama, or None when `e` is not one (then the traceback is a
    real bug and is shown). The same function is in rag_query.py and run_results.py (a test keeps them
    identical)."""
    import socket
    base = base or BASE
    if type(e).__name__ == "OllamaError":
        return "Ollama stopped with an error: %s" % " ".join(str(e).split())[:300]
    if isinstance(e, urllib.error.HTTPError):
        body = getattr(e, "heim_body", None)     # read once: a second call finds the stream empty
        if body is None:
            try:
                body = e.read().decode("utf-8", "replace")
            except Exception:  # noqa: BLE001 - the body is only for the message
                body = ""
            try:
                e.heim_body = body
            except AttributeError:
                pass
        try:
            body = json.loads(body).get("error") or body
        except (ValueError, AttributeError):
            pass
        m = re.search(r"model\s+['\"]?([^'\"\s]+)['\"]?\s+not\s+found", body, re.I)
        if e.code == 404 or m:
            name = m.group(1) if m else "the model this asks for"
            if name.split(":")[0] in ("heim", "vor"):
                fix = "the installer makes it: run the installer again (it keeps what is there)"
            else:
                fix = ("run the installer again (it fetches what is missing), or:  ollama pull %s" % name
                       if m else "run the installer again")
            return "Ollama has no model %s; %s. (ollama list shows what it has.)" % (name, fix)
        return "Ollama answered with an error (HTTP %s): %s" % (e.code, " ".join(str(body).split())[:300])
    if isinstance(e, (socket.timeout, TimeoutError)) or (
            isinstance(e, urllib.error.URLError) and isinstance(e.reason, (socket.timeout, TimeoutError))):
        return ("Ollama took too long to answer at %s. The model may still be loading or too big for this "
                "computer: try again, or re-run the installer with --small (Windows: -Small)." % base)
    if isinstance(e, urllib.error.URLError) or (isinstance(e, ConnectionError) and not isinstance(e, BrokenPipeError)):
        return "Ollama is not answering at %s. To start it, %s; then try again." % (base, start_hint())
    return None


class Store(object):
    """The indexed passages of one collection (or all), held in memory. A chat asks many
    questions, and parsing every stored vector again for each one takes seconds on a full
    index; the file's size and time say when it has changed and must be read again."""

    def __init__(self, coll):
        self.coll = coll
        self.rows, self.M, self.stamp = [], None, None
        self.pos, self.fts, self.text_vectors = {}, False, 0
        self.load()

    def _stamp(self):
        """(mtime, size, SQLite file change counter). The counter (header bytes 24-27) goes up on every
        committed write; mtime and size alone missed a small insert made within one file-system time
        tick (the new row fit in an existing page, so the size stayed the same)."""
        try:
            st = os.stat(DB)
        except OSError:
            return None
        counter = None
        try:
            with open(DB, "rb") as f:
                head = f.read(28)
            if len(head) == 28 and head.startswith(b"SQLite format 3\x00"):
                counter = int.from_bytes(head[24:28], "big")
        except OSError:
            pass
        return (st.st_mtime_ns, st.st_size, counter)

    def load(self):
        self.stamp = self._stamp()
        self.rows, self.M, self.pos, self.fts = [], None, {}, False
        if self.stamp is None:
            return
        db = sqlite3.connect(DB)
        try:
            if self.coll == "all":
                rows = db.execute("SELECT collection,path,idx,txt,vec,id FROM chunks "
                                  "WHERE collection NOT LIKE '\\_\\_%' ESCAPE '\\'").fetchall()
            else:
                rows = db.execute("SELECT collection,path,idx,txt,vec,id FROM chunks WHERE collection=?",
                                  (self.coll,)).fetchall()
            self.fts = bool(db.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (FTS,)).fetchone())
        except sqlite3.OperationalError:      # a file that is not an index yet
            rows = []
        finally:
            db.close()
        self.rows = [r[:4] for r in rows]
        self.pos = dict((r[5], i) for i, r in enumerate(rows))
        self.text_vectors = sum(1 for r in rows if not isinstance(r[4], bytes))
        if np is not None and rows:
            if not self.text_vectors:
                self.M = np.frombuffer(b"".join(r[4] for r in rows), dtype=np.float32).reshape(len(rows), -1)
            else:
                self.M = np.array([unpack_vec(r[4]) for r in rows], dtype=np.float32)
            self.norms = np.linalg.norm(self.M, axis=1)
        else:
            self.vecs = [unpack_vec(r[4]) for r in rows]

    def changed(self):
        return self._stamp() != self.stamp

    def collections(self):
        out = {}
        for r in self.rows:
            out[r[0]] = out.get(r[0], 0) + 1
        return out

    def _sims(self, qv):
        if self.M is not None:
            v = np.array(qv, dtype=np.float32)
            return ((self.M @ v) / (self.norms * np.linalg.norm(v) + 1e-9)).tolist()
        nb = math.sqrt(sum(y * y for y in qv))

        def cos(a):
            d = sum(x * y for x, y in zip(a, qv))
            na = math.sqrt(sum(x * x for x in a))
            return d / (na * nb) if na and nb else 0.0
        return [cos(a) for a in self.vecs]

    def search(self, queries, top_k):
        """Best passages for any of the queries (a follow-up is searched on its own and
        together with the question before it). Two lists are fused by rank: the passages
        closest in meaning (each keeps its better score over the queries) and, when the index
        has its word index, the passages that contain the question's exact words. The score
        shown is the meaning score, so a passage found by its words alone shows a low one."""
        if not self.rows:
            return []
        qvs = post(BASE + "/api/embed", {"model": EMBED_MODEL,
                                         "input": [QUERY_PREFIX + q for q in queries]})["embeddings"]
        best = None
        for qv in qvs:
            sims = self._sims(qv)
            best = sims if best is None else [max(a, b) for a, b in zip(best, sims)]
        by_meaning = sorted(range(len(best)), key=lambda i: -best[i])[:max(POOL, top_k)]
        by_words = self.lexical(queries, max(POOL, top_k))
        fused = {}
        for lst in (by_meaning, by_words):
            for rank, i in enumerate(lst):
                fused[i] = fused.get(i, 0.0) + 1.0 / (RRF_K + rank)
        order = spread(sorted(fused, key=lambda i: (-fused[i], -best[i])),
                       lambda i: tuple(self.rows[i][:2]), top_k, PER_FILE)
        return [(float(best[i]),) + tuple(self.rows[i]) for i in order]

    def lexical(self, queries, n):
        """Row positions of the passages holding the queries' words, best first (BM25), or []
        when the index has no word index."""
        if not self.fts:
            return []
        words = []
        for q in queries:
            for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]*(?:[.\-][A-Za-z0-9_]+)*|\d+(?:\.\d+)?", q):
                if len(t) >= 3 and t.lower() not in STOP and t not in words:
                    words.append(t)
        if not words:
            return []
        expr = " OR ".join('"%s"' % w.replace('"', "") for w in words)
        if self.coll == "all":
            where, args = "c.collection NOT LIKE '\\_\\_%' ESCAPE '\\'", [expr, n]
        else:
            where, args = "c.collection = ?", [expr, self.coll, n]
        db = sqlite3.connect(DB)
        try:
            got = db.execute("SELECT f.rowid FROM %s f JOIN chunks c ON c.id = f.rowid WHERE %s MATCH ? AND %s "
                             "ORDER BY bm25(%s) LIMIT ?" % (FTS, FTS, where, FTS), args).fetchall()
        except sqlite3.Error:
            return []
        finally:
            db.close()
        return [self.pos[r[0]] for r in got if r[0] in self.pos]


def spread(order, key, top_k, per_file):
    """The first top_k of `order` with at most per_file from any one key (a file), keeping the
    order; places nobody else can fill go back to the skipped ones, so a question that only one
    file answers still gets top_k passages. per_file 0 or less = the first top_k."""
    if per_file <= 0:
        return order[:top_k]
    took, skipped, n = [], [], {}
    for i in order:
        if len(took) >= top_k:
            break
        k = key(i)
        if n.get(k, 0) < per_file:
            n[k] = n.get(k, 0) + 1
            took.append(i)
        else:
            skipped.append(i)
    if len(took) < top_k:
        took += skipped[:top_k - len(took)]
        took.sort(key=order.index)
    return took


def unpack_vec(v):
    """A stored vector: float32 bytes (rag_index 2.9) or JSON text (before)."""
    if isinstance(v, bytes):
        a = array("f")
        a.frombytes(v)
        return a.tolist()
    return json.loads(v)


def retrieve(q, coll, top_k):
    if not os.path.exists(DB):
        sys.exit("No index at %s. Index the knowledge pack: heim-index -c heim_knowledge <folder> "
                 "(the installer does this; ai-doctor checks it)." % DB)
    store = Store(coll)
    if not store.rows:
        h = (" Collection '%s' empty — index it: heim-index -c %s <folder>" % (coll, coll)) if coll != "all" else ""
        sys.exit("Index is empty.%s" % h)
    slow_note(store)
    return store.search([q], top_k)


def slow_note(store):
    if store.text_vectors:
        print("(%d passages are stored in the old, slow format. One-time fix, nothing re-embedded: "
              "heim-index --compact)" % store.text_vectors)


def chat_payload(prompt, stream, think=True):
    est_tokens = len(prompt) // 3 + 4096          # prompt + room for thinking and answer
    p = {"model": CHAT_MODEL, "messages": [{"role": "user", "content": prompt}],
         "stream": stream, "options": {"num_ctx": max(NUM_CTX, min(est_tokens, 40960))}}
    if think:
        p["think"] = True
    return p


class OllamaError(RuntimeError):
    """An error Ollama sent inside an answer (an out-of-memory, a model that failed to load)."""


def stream_answer(prompt, think=True):
    req = urllib.request.Request(BASE + "/api/chat", data=json.dumps(chat_payload(prompt, True, think)).encode(),
                                 headers={"Content-Type": "application/json"})
    buf = []
    thinking_shown = False
    try:
        r = urllib.request.urlopen(req, timeout=1800)
    except urllib.error.HTTPError as e:
        if think and e.code == 400:      # older Ollama without the "think" field
            return stream_answer(prompt, think=False)
        raise
    with r:
        while True:
            line = r.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            try:
                ch = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ch.get("error"):
                raise OllamaError(ch["error"])
            msg = ch.get("message") or {}
            if msg.get("thinking") and not thinking_shown:
                sys.stdout.write("(thinking…)\n")
                sys.stdout.flush()
                thinking_shown = True
            piece = msg.get("content") or ""
            if piece:
                buf.append(piece)
                sys.stdout.write(piece)
                sys.stdout.flush()
            if ch.get("done"):
                break
    sys.stdout.write("\n")
    return "".join(buf)


INSTRUCTION = ("Answer using ONLY the context below. Cite each fact with the collection "
               "and file path shown in its bracket header. If insufficient, say so plainly.")
NO_DOCS = ("NO DOCUMENTS ARE INDEXED%s, so nothing below is looked up or cited: it is the model's "
           "built-in rules only.\nIndex the knowledge pack:  heim-index -c heim_knowledge <folder>   "
           "(the installer does this; `heim-index --list-collections` shows what is there)")


def build_prompt(q, hits, earlier=None):
    ctx = "\n\n".join("--- [%s] %s (chunk %d) ---\n%s" % (c, p, i, t) for _, c, p, i, t in hits)
    parts = [INSTRUCTION, ""]
    if earlier:
        parts += ["=== EARLIER IN THIS CONVERSATION (for what the question refers to; not a source) ===",
                  "Question: " + earlier[0], "Answer: " + earlier[1][:1200], ""]
    parts += ["=== CONTEXT ===", ctx, "=== QUESTION ===", q]
    return "\n".join(parts)


def answer(prompt):
    """Stream the answer; fall back to one non-streamed call. Returns the text ('' if none)."""
    try:
        ans = stream_answer(prompt)
    except KeyboardInterrupt:
        print("\n[interrupted]")
        return None
    except Exception as e:
        print("[the streamed answer failed (%s); trying once without streaming]" % (ollama_problem(e) or e))
        out = post(BASE + "/api/chat", chat_payload(prompt, False, think=False))
        ans = (out.get("message") or {}).get("content") or ""
        print(ans)
    if not ans.strip():
        print("[empty response — check `ollama ps` and the server log]")
    return ans


def dropped_paths(line):
    """The paths in a line Terminal pasted when a file was dragged in, or [] when the line is
    a question. Every word must be an existing path that has a separator or starts with ~, so
    a question that happens to name a file in the current folder is still a question."""
    try:
        parts = shlex.split(line)
    except ValueError:
        return []
    out = []
    for p in parts:
        full = os.path.expanduser(p)
        if not (os.sep in p or p.startswith("~")) or not os.path.exists(full):
            return []
        out.append(full)
    return out


def add_dropped(paths):
    """Index dragged files with rag_index.add_files (the heim-add command). Returns the number
    of files indexed, or None when the indexer could not be used at all."""
    import importlib.util
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rag_index.py")
    if not os.path.isfile(src):
        print("rag_index.py is not next to this script, so nothing was added. Use: heim-add <file>")
        return None
    spec = importlib.util.spec_from_file_location("rag_index_for_chat", src)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
        return mod.add_files(paths)
    except SystemExit as e:                 # the indexer exits with its reason; keep the chat
        if e.code not in (0, None):
            print(e.code if isinstance(e.code, str) else "not added (reason above)")
        return None
    except Exception as e:                  # Ollama down, an unreadable file: say so and go on
        print("not added: %s" % e)
        return None


def chat(coll, top_k, ask=input):
    store = Store(coll)
    slow_note(store)
    print("Heim chat (%s): every question is looked up in the indexed documents first.\n"
          "Blank line or Ctrl+D quits. Drag a file into this window to add it." % CHAT_MODEL)
    cols = store.collections()
    if cols:
        print("Reading %d passages: %s" % (len(store.rows), ", ".join(
            "%s (%d)" % kv for kv in sorted(cols.items()))))
    else:
        print(NO_DOCS % ((" in collection '%s'" % coll) if coll != "all" else ""))
    earlier = None
    while True:
        try:
            q = ask("\n? ").strip()
        except (EOFError, KeyboardInterrupt):
            print("")
            break
        if not q:
            break
        drop = dropped_paths(q)
        mod = runs_module() if drop else None
        if drop and mod is not None and all(mod.has_runs(p) for p in drop):
            try:
                n = mod.add(drop)
            except Exception as e:
                print("not added: %s" % e)
                n = 0
            if n:
                print("Ready: ask about it (name the dam, e.g. 'peak flow at DWR-2801').")
            continue
        if drop:
            n = add_dropped(drop)
            store.load()
            if n:
                print("Ready: ask about it.")
                if coll not in ("all", "added"):
                    print("(this chat reads only collection '%s'; a dragged file goes into 'added', "
                          "so start heim-chat without -c to read it)" % coll)
            continue
        if store.changed():                 # heim-add or heim-index ran in another window
            store.load()
        dams = run_question(q)
        if dams:
            ans = answer_from_runs(q, dams)
            if ans:
                earlier = (q, ans)
            continue
        try:
            hits = store.search([q] + ([earlier[0] + "\n" + q] if earlier else []), top_k)
        except Exception as e:
            print("could not look that up: %s" % (ollama_problem(e) or e))
            continue
        if hits:
            print("Looked up %d passages:" % len(hits))
            for s, c, p, i, _ in hits:
                print("  %.3f  [%s] %s (chunk %d)" % (s, c, p, i))
            prompt = build_prompt(q, hits, earlier)
        else:
            print(NO_DOCS % ((" in collection '%s'" % coll) if coll != "all" else ""))
            prompt = q if not earlier else ("Earlier question: %s\nEarlier answer: %s\n\nQuestion: %s"
                                            % (earlier[0], earlier[1][:1200], q))
        print("-" * 70)
        try:
            ans = answer(prompt)
        except Exception as e:  # noqa: BLE001 - Ollama down mid-chat: say so, keep the chat
            msg = ollama_problem(e)
            if msg is None:
                raise
            print(msg)
            continue
        if ans is None:
            continue
        if ans.strip():
            earlier = (q, ans.strip())


HELP = """\
The commands you will use (the rest: heim --help, heim runs --help, vor --help):

  heim "question"            ask about the suite's code, tools and known behaviours (cited)
  heim chat                  a conversation; drag a file or a run folder in to add it
  heim run "run 2801 at 5 m"  draft a damchain run: shown, checked, run only when you type y
  heim runs add FOLDER       read finished runs, then:  heim runs show 2801 | at 2801 "Main St" |
                             compare 2801 | ask "how deep at County Road 26 for 2801?"
  vor ask "question"         an answer from your library of publications, every quote checked
  vor research "question"    a longer cited brief, saved in ~/Vor/reports
  ai-doctor                  is everything installed, indexed and reading what you think?
  ai                         all of the above on one page in your browser (this computer only)
  ai-score                   run both answer tests and keep a dated score history

Ollama is started for you when it is not running.
More: heim add FILE, heim doctor, heim-digest / heim-watch (run watcher), damchain, heim-index.
"""


RUN_WORDS = ("depth", "deep", "velocity", "fast", "arrival", "arrive", "peak", "discharge", "flow", "cfs",
             "wse", "water surface", "elevation", "structure", "house", "home", "building", "address",
             "road", "rail", "bridge", "culvert", "flooded", "inundat", "breach", "hydrograph", "storage",
             "volume", "hazard class", "how long", "when does", "time to")
_RUNS = []


def runs_module():
    """run_results.py beside this file (None when it is not there: an older install)."""
    if _RUNS:
        return _RUNS[0]
    import importlib.util
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_results.py")
    mod = None
    if os.path.isfile(src):
        spec = importlib.util.spec_from_file_location("run_results_for_heim", src)
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception:
            mod = None
    _RUNS.append(mod)
    return mod


def run_question(q):
    """The dams of the run database a question names, when it also asks for a result; else []."""
    low = q.lower()
    if not any(w in low for w in RUN_WORDS):
        return []
    mod = runs_module()
    if mod is None:
        return []
    try:
        return mod.dams_named_in(q)
    except Exception:
        return []


def answer_from_runs(q, dams):
    print("Answered from the run results (%s), not from documents: the numbers are the database's."
          % ", ".join(dams))
    print("-" * 70)
    return runs_module().ask(q)


def command_word(argv):
    """`heim doctor`, `heim add FILE ...`, `heim chat`: the arguments to run instead, or None
    when argv is a question.

    Returns ("index", [...]) for rag_index.py beside this file, ("query", [...]) for this one.
    A question is never taken for a command: `doctor` counts only with nothing after it but
    flags, `chat` only alone, and `add` only when every word after it is a file or folder that
    exists (or there is none, which gets the usage line). "add a culvert to the run?" is a
    question; "doctor" on its own is not one."""
    if not argv or argv[0] not in ("doctor", "add", "chat", "runs", "run", "help"):
        return None
    word, rest = argv[0], argv[1:]
    if (word == "run" and rest and rest[0].split()[:1] and rest[0].split()[0].lower() in RUNS_WORDS
            and not " ".join(rest).rstrip().endswith("?")):
        # v2.9: `heim run add FOLDER` is `heim runs add FOLDER` with a letter missing ("run ... ?" is
        # still a question, below). The words are split, so `heim run "show 2801"` gives `heim runs show 2801`.
        words = rest[0].split() + rest[1:]
        sys.exit("Did you mean:  heim runs %s\n(heim runs reads finished runs and answers from them; heim run "
                 "\"...\" drafts a new model run)" % " ".join(_shell_quote(w) for w in words))
    if word == "run":
        # v2.8: `heim run "..."` drafts a damchain run; "run times for ANUGA?" stays a question
        if not rest or rest[0].startswith("-") or not " ".join(rest).rstrip().endswith("?"):
            return ("heimrun", rest)
        return None
    if word == "help" and not rest:
        print(HELP)
        sys.exit(0)
    if word == "runs":
        return ("runs", rest)
    if word == "doctor" and all(r.startswith("-") for r in rest):
        return ("index", ["--doctor"] + rest)
    if word == "chat" and not rest:
        return ("query", ["--chat"])
    if word == "add":
        if not rest:
            sys.exit("usage: heim add FILE ...   (a file dragged into the Terminal window gives its path)")
        if all(os.path.exists(os.path.expanduser(r)) for r in rest):
            mod = runs_module()
            if mod is not None and all(mod.has_runs(os.path.expanduser(r)) for r in rest):
                return ("runs", ["add"] + rest)      # run folders: numbers into the run database
            return ("index", ["--add"] + rest)
    return None


def _shell_quote(w):
    """A word quoted for the shell the user types in: cmd.exe and PowerShell take "...", not '...'."""
    if os.name == "nt":
        return w if re.fullmatch(r"[\w@%+=:,./\\-]+", w) else '"%s"' % w.replace('"', '')
    return shlex.quote(w)


# words of `heim runs` (run_results.py) that never start a run request: `heim run add ...` gets "did you
# mean". ("at" is left out: "run at 5 m ..." is a run request, and heim run refuses it with its reason.)
RUNS_WORDS = ("add", "list", "show", "hydrograph", "compare", "ask", "sql", "schema", "forget")


def main():
    """v2.9: an Ollama that is not running, a missing model or an error from Ollama is one plain line,
    not a traceback (HEIM_DEBUG=1 shows the traceback)."""
    try:
        _main()
    except KeyboardInterrupt:
        print("\n[interrupted]")
        sys.exit(130)
    except Exception as e:  # noqa: BLE001 - only Ollama failures are turned into a line
        msg = ollama_problem(e)
        if msg is None or os.environ.get("HEIM_DEBUG") == "1":
            raise
        sys.stdout.flush()
        print("heim: " + msg, file=sys.stderr)
        sys.exit(1)


def _main():
    word = command_word(sys.argv[1:])
    if word and word[0] in ("index", "runs", "heimrun"):
        tool = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            {"index": "rag_index.py", "runs": "run_results.py", "heimrun": "heim_run.py"}[word[0]])
        if not os.path.exists(tool):
            sys.exit("ERROR: %s is missing; re-run the Heim installer" % tool)
        sys.stdout.flush()
        if os.name == "nt":
            # Windows has no real exec: os.execv starts a new process, ends this one (the console
            # prompt comes back under `heim run`'s y question) and does not quote the arguments
            import subprocess
            sys.exit(subprocess.call([sys.executable, tool] + word[1]))   # nosec B603
        os.execv(sys.executable, [sys.executable, tool] + word[1])
    if word:
        sys.argv[1:] = word[1]
    ap = argparse.ArgumentParser(prog="heim", description="Ask Heim a question, answered from the indexed documents.",
                                 epilog="Also: heim doctor (is Heim reading what you think it is), "
                                        "heim add FILE ... (index a file), heim chat (a conversation), "
                                        "heim runs ... (dam-breach run results: heim runs --help), "
                                        "heim run \"...\" (draft a damchain run: heim run --help).")
    ap.add_argument("-c", "--collection", default="all",
                    help="read one collection only (default: all of them)")
    ap.add_argument("-k", "--top-k", type=int, default=TOP_K, help="passages handed to the model per question")
    ap.add_argument("--chat", action="store_true",
                    help="a conversation: each question is looked up first, and a dragged file is indexed")
    ap.add_argument("question", nargs="*")
    args = ap.parse_args()
    if args.chat:
        if args.question:
            ap.error("--chat takes no question on the command line: type it at the ? prompt")
        chat(args.collection, args.top_k)
        return
    q = " ".join(args.question).strip()
    if not q:
        print(HELP)            # v2.9: `heim` on its own: the short list, not "no question given"
        return
    dams = run_question(q)
    if dams:
        answer_from_runs(q, dams)
        return
    hits = retrieve(q, args.collection, args.top_k)
    print("Top %d context hits:" % len(hits))
    for s, c, p, i, _ in hits:
        print("  %.3f  [%s] %s (chunk %d)" % (s, c, p, i))
    print("-" * 70)
    prompt = build_prompt(q, hits)
    print("Answer (%s, streaming — Ctrl+C aborts):" % CHAT_MODEL)
    print("-" * 70)
    if answer(prompt) is None:
        sys.exit(0)


if __name__ == "__main__":
    main()
SCRIPT_EOF_RAG_QUERY

  cat > "$LOCAL_AI/audit_plugin.py" << 'SCRIPT_EOF_AUDIT'
#!/usr/bin/env python3
# audit_plugin.py v1.3 — whole-folder Python error auditor (stdlib only)
#
# Two passes per file:
#   1. STATIC (exact, no model): syntax errors, sys.exit/os._exit/exit/quit,
#      bare or swallowing except blocks, gdal.DontUseExceptions(), `is` against
#      a literal. Line numbers are real. Run alone with --static-only.
#   2. MODEL (advisory): the local model reads the file with line numbers, in
#      windows split at top-level def/class boundaries so nothing is truncated.
#
# v1.3 fixes (vs v1.2):
#   - v1.2 rebuilt files by concatenating overlapping chunks, so the model saw
#     200 duplicated characters at every 1,300-character boundary and reported
#     phantom syntax errors. Files are now read from disk (the indexed folder or
#     --path); the DB fallback strips the overlap.
#   - Files over 60,000 chars were cut off; they are now audited in windows.
#   - num_ctx is sent per request and the window is sized to fit, so Ollama
#     never silently trims the front of the prompt (the instructions).
#   - The verdict is parsed from the "FILE VERDICT:" line after any <think>
#     block, not by looking for "CLEAN" anywhere in the first 200 chars (the
#     echoed format line "CLEAN | ISSUES FOUND" counted as clean).
#   - Only .py files are audited (v1.2 sent README.md and JSON to a Python audit).
#   - Sampling follows Qwen3's thinking-mode advice (temperature 0.1 makes
#     thinking models loop until the 30-minute timeout).
#   - Ctrl+C writes the partial report instead of losing it.
#   - --changed REF audits only files changed since a git ref.
import os, sys, re, ast, json, sqlite3, argparse, subprocess, urllib.request, urllib.error
from datetime import datetime

DB = os.path.expanduser(os.environ.get("HEIM_DB", "~/local-ai/knowledge.db"))
CHAT_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/chat"
MODEL = os.environ.get("HEIM_MODEL", "heim")
NUM_CTX = int(os.environ.get("HEIM_NUM_CTX", "16384"))
OUT_RESERVE_TOKENS = 6144       # thinking + answer
PROMPT_TOKENS = 900             # the audit instructions themselves
CHARS_PER_TOKEN = 3.0           # conservative for Python source
MAX_WINDOW_CHARS = 60000
INDEX_OVERLAP = 200             # must equal OVERLAP in rag_index.py
REPORT_DIR = os.path.expanduser("~/local-ai/reports")
SKIP_DIRS = {"__MACOSX", ".git", "node_modules", "__pycache__", ".venv", "releases"}
SCRIPT_DIRS = {"tests", "test", "scripts", "tools"}

AUDIT_PROMPT = """You are performing a focused Python error audit on part of one file from the
{collection} codebase (QGIS plugin, dam-hazard domain; runs in QGIS 3.34 / Python 3.12
from conda-forge on macOS, and CI also runs it on QGIS 4 / Qt6).

This is lines {first}-{last} of {total}. Other parts of the file are audited separately,
so a name defined outside these lines is NOT an error. Each line starts with its real
line number and "|"; cite those numbers.

Audit for:
1. NoneType operands where strings or numbers are expected (TypeError-prone lines)
2. Filename-matching logic that is too broad (e.g. single-letter stem matches
   misclassifying units) or mishandles ._*, .DS_Store, __MACOSX
3. Silent failures: swallowed exceptions, or paths that write empty output without logging
4. sys.exit() / os._exit() reachable from code running inside QGIS
5. GDAL exception-handling misuse
6. Logic bugs: wrong comparison operators, off-by-one, unreachable code,
   wrong units (ft vs m, cfs vs m3/s), wrong variable used
Syntax errors are checked separately by a compiler; do not report them.

Format your answer EXACTLY as:
FILE VERDICT: <CLEAN or ISSUES FOUND>
ISSUES:
- [SEVERITY: low/med/high] LINE <n>: description
(if CLEAN, write "ISSUES: none")

Report real defects only, no style. If unsure, prefix the item with UNSURE.

=== FILE: {path} (lines {first}-{last} of {total}) ===
{code}
"""

VERDICT_RE = re.compile(r"FILE VERDICT:\s*\**\s*(CLEAN|ISSUES FOUND)", re.I)
THINK_RE = re.compile(r"<think>.*?</think>", re.S | re.I)


# ----------------------------------------------------------------- static pass
def _main_guard_ranges(tree):
    out = []
    for node in tree.body:
        if isinstance(node, ast.If):
            t = node.test
            if (isinstance(t, ast.Compare) and isinstance(t.left, ast.Name)
                    and t.left.id == "__name__"):
                out.append((node.lineno, getattr(node, "end_lineno", node.lineno)))
    return out


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def static_findings(src, path):
    """Exact checks. Returns (findings, tree or None)."""
    found = []
    try:
        tree = ast.parse(src, filename=path)
    except SyntaxError as e:
        found.append(("high", e.lineno or 0, "SyntaxError: %s" % e.msg))
        return found, None
    in_script = bool(SCRIPT_DIRS & set(path.replace("\\", "/").split("/")[:-1]))
    guards = _main_guard_ranges(tree)

    def guarded(line):
        return any(a <= line <= b for a, b in guards)

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = _dotted(node.func)
            if name in ("sys.exit", "os._exit", "exit", "quit"):
                if in_script or guarded(node.lineno):
                    sev, note = "low", " (script/test or __main__ block; fine unless imported by the plugin)"
                else:
                    sev, note = "high", " — terminates QGIS if reached from plugin code"
                found.append((sev, node.lineno, "%s() call%s" % (name, note)))
            elif name and name.endswith("DontUseExceptions"):
                found.append(("med", node.lineno, "%s() — GDAL errors become silent None returns" % name))
        elif isinstance(node, ast.ExceptHandler):
            body = node.body
            swallow = all(isinstance(b, (ast.Pass, ast.Continue)) or
                          (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant))
                          for b in body)
            if node.type is None:
                found.append(("med", node.lineno, "bare except: (also catches KeyboardInterrupt/SystemExit)"
                              + ("; body swallows it silently" if swallow else "")))
            elif swallow:
                found.append(("med", node.lineno, "except %s: swallowed silently (no log)"
                              % (ast.unparse(node.type) if hasattr(ast, "unparse") else "...")))
        elif isinstance(node, ast.Compare):
            for op, right in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Is, ast.IsNot)) and isinstance(right, ast.Constant) \
                        and right.value is not None and not isinstance(right.value, bool) \
                        and right.value is not Ellipsis:
                    found.append(("med", node.lineno, "`is` compared with literal %r (identity, not equality)"
                                  % (right.value,)))
    # Swallowed excepts are often deliberate (best-effort cleanup), so they are
    # collapsed into one low line per file instead of drowning the real findings.
    sw = [f for f in found if f[2].startswith("except ") and "swallowed silently" in f[2]]
    found = [f for f in found if f not in sw]
    if sw:
        found.append(("low", sw[0][1], "%d except blocks swallow errors without logging, lines %s "
                      "(check the ones whose failure would leave a wrong or empty result)"
                      % (len(sw), ", ".join(str(f[1]) for f in sorted(sw, key=lambda f: f[1])))))
    found.sort(key=lambda f: f[1])
    return found, tree


# ------------------------------------------------------------- model windows
def window_chars():
    budget = (NUM_CTX - OUT_RESERVE_TOKENS - PROMPT_TOKENS) * CHARS_PER_TOKEN
    return int(max(8000, min(MAX_WINDOW_CHARS, budget)))


def split_windows(src, tree, limit):
    """Yield (first_line, last_line, numbered_text). Splits at top-level statements."""
    lines = src.splitlines()
    total = len(lines)
    if total == 0:
        return
    numbered = ["%5d| %s" % (i + 1, l) for i, l in enumerate(lines)]
    starts = [1]
    if tree is not None:
        for node in tree.body:
            ln = node.lineno
            decos = getattr(node, "decorator_list", None) or []
            if decos:
                ln = min([ln] + [d.lineno for d in decos])
            if ln > 1:
                starts.append(ln)
    starts = sorted(set(starts))
    blocks = []                                  # (first, last) 1-based inclusive
    for i, s in enumerate(starts):
        e = (starts[i + 1] - 1) if i + 1 < len(starts) else total
        blocks.append((s, e))
    win_first, win_len = None, 0
    cur_last = 0
    for s, e in blocks:
        size = sum(len(numbered[k]) + 1 for k in range(s - 1, e))
        if size > limit:                         # one huge block: flush, then hard-split it
            if win_first is not None:
                yield win_first, cur_last, "\n".join(numbered[win_first - 1:cur_last])
                win_first, win_len = None, 0
            a, acc = s, 0
            for k in range(s - 1, e):
                acc += len(numbered[k]) + 1
                if acc > limit and k >= a:
                    yield a, k, "\n".join(numbered[a - 1:k])
                    a, acc = k + 1, len(numbered[k]) + 1
            yield a, e, "\n".join(numbered[a - 1:e])
            continue
        if win_first is not None and win_len + size > limit:
            yield win_first, cur_last, "\n".join(numbered[win_first - 1:cur_last])
            win_first, win_len = None, 0
        if win_first is None:
            win_first = s
        win_len += size
        cur_last = e
    if win_first is not None:
        yield win_first, cur_last, "\n".join(numbered[win_first - 1:cur_last])


def chat(prompt, think=True, timeout=1800):
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        # Qwen3 thinking-mode sampling; greedy/low temperature makes it repeat itself.
        "options": {"temperature": 0.6, "top_p": 0.95, "top_k": 20,
                    "num_ctx": NUM_CTX, "num_predict": OUT_RESERVE_TOKENS},
    }
    if think:
        payload["think"] = True
    req = urllib.request.Request(CHAT_URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read())
    except urllib.error.HTTPError as e:
        if think and e.code == 400:              # Ollama older than 0.9: no "think" field
            return chat(prompt, think=False, timeout=timeout)
        raise
    content = (out.get("message") or {}).get("content") or ""
    content = THINK_RE.sub("", content).strip()
    if out.get("done_reason") == "length":
        content += "\n[model hit num_predict before finishing — verdict may be incomplete]"
    pe = out.get("prompt_eval_count")
    if isinstance(pe, int) and pe >= NUM_CTX - 64:
        content += "\n[WARNING: prompt filled the whole context; Ollama may have trimmed it]"
    return content


def parse_verdict(text):
    m = VERDICT_RE.search(text)
    if not m:
        return "UNPARSED"
    return "CLEAN" if m.group(1).upper() == "CLEAN" else "ISSUES"


# ---------------------------------------------------------------- file source
def files_from_disk(root, changed_ref=None):
    root = os.path.abspath(os.path.expanduser(root))
    if not os.path.isdir(root):
        sys.exit("Not a directory: %s" % root)
    if changed_ref:
        try:
            top = subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"],
                                 capture_output=True, text=True, check=True).stdout.strip()
            names = subprocess.run(["git", "-C", root, "diff", "--name-only", "--diff-filter=AMR",
                                    changed_ref, "--", "."], capture_output=True, text=True,
                                   check=True).stdout.split()
            names += subprocess.run(["git", "-C", root, "ls-files", "--others", "--exclude-standard", "--", "."],
                                    capture_output=True, text=True, check=True).stdout.split()
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            sys.exit("--changed needs a git checkout and a valid ref (%s)" % e)
        out = {}
        for n in sorted(set(names)):
            full = os.path.join(top, n)
            if n.endswith(".py") and os.path.isfile(full) and full.startswith(root + os.sep):
                out[os.path.relpath(full, root)] = full
        return out
    out = {}
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS)
        for fn in sorted(fns):
            if fn.endswith(".py") and not fn.startswith("._"):
                full = os.path.join(dp, fn)
                out[os.path.relpath(full, root)] = full
    return out


def collection_root(db, collection):
    try:
        row = db.execute("SELECT roots FROM roots WHERE collection=?", (collection,)).fetchone()
    except sqlite3.OperationalError:
        return None
    if not row:
        return None
    roots = json.loads(row[0])
    if len(roots) == 1 and os.path.isdir(roots[0]):
        return roots[0]
    return None


def files_from_db(db, collection):
    """Fallback when the indexed folder is gone: rebuild each file, removing the chunk overlap."""
    rows = db.execute("SELECT path, idx, txt FROM chunks WHERE collection = ? ORDER BY path, idx",
                      (collection,)).fetchall()
    files = {}
    for path, idx, txt in rows:
        if path.endswith(".py"):
            files.setdefault(path, []).append((idx, txt))
    out = {}
    for path, chunks in files.items():
        chunks.sort()
        idxs = [i for i, _ in chunks]
        if idxs != list(range(len(idxs))):
            print("  ! %s: chunk gap in index (indexed by rag_index < 2.4?) — reindex for an exact copy" % path)
        parts = [chunks[0][1]] + [t[INDEX_OVERLAP:] for _, t in chunks[1:]]
        out[path] = "".join(parts)
    return out


# ---------------------------------------------------------------------- main
def write_report(report_path, lines):
    tmp = report_path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, report_path)                 # atomic — no half-written reports


def main():
    global MODEL, NUM_CTX
    ap = argparse.ArgumentParser(description="Audit Python files: exact static checks + local-model review.")
    ap.add_argument("-c", "--collection", default=None,
                    help="indexed collection (reads its folder from disk when it still exists)")
    ap.add_argument("-p", "--path", default=None, help="audit this folder directly (no index needed)")
    ap.add_argument("-f", "--file", default=None, help="only files whose path contains this text")
    ap.add_argument("--changed", metavar="REF", default=None,
                    help="only .py files changed since this git ref (e.g. origin/main), plus untracked")
    ap.add_argument("--static-only", action="store_true", help="skip the model; exact checks only")
    ap.add_argument("--model", default=None)
    ap.add_argument("--num-ctx", type=int, default=None)
    args = ap.parse_args()
    if args.model:
        MODEL = args.model
    if args.num_ctx:
        NUM_CTX = args.num_ctx
    if not args.collection and not args.path:
        sys.exit("give -p <folder> or -c <collection>")

    label = args.collection or os.path.basename(os.path.normpath(os.path.expanduser(args.path)))
    sources = {}                                 # rel path -> (full path or None, text or None)
    if args.path:
        for rel, full in files_from_disk(args.path, args.changed).items():
            sources[rel] = (full, None)
    else:
        if not os.path.exists(DB):
            sys.exit("No index at %s. Run rag_index.py first, or use -p <folder>." % DB)
        db = sqlite3.connect(DB)
        root = collection_root(db, args.collection)
        if root:
            print("Reading files from disk: %s" % root)
            for rel, full in files_from_disk(root, args.changed).items():
                sources[rel] = (full, None)
        else:
            if args.changed:
                sys.exit("--changed needs the folder on disk; use -p <folder>.")
            print("Indexed folder not found; rebuilding files from the index.")
            for rel, txt in files_from_db(db, args.collection).items():
                sources[rel] = (None, txt)
        db.close()
    if args.file:
        sources = {p: v for p, v in sources.items() if args.file in p}
    if not sources:
        sys.exit("No .py files to audit for '%s'." % label)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    os.makedirs(REPORT_DIR, exist_ok=True)
    report_path = os.path.join(REPORT_DIR, "audit_%s_%s.txt" % (label, stamp))
    limit = window_chars()
    lines = ["PYTHON ERROR AUDIT — %s" % label,
             "Model: %s (local Ollama), num_ctx %d, window %d chars   Run: %s"
             % ("none (--static-only)" if args.static_only else MODEL, NUM_CTX, limit, stamp),
             "Files: %d%s" % (len(sources), ("   changed since %s" % args.changed) if args.changed else ""),
             "=" * 70]
    n = {"issues": 0, "clean": 0, "failed": 0, "unparsed": 0, "static": 0}
    interrupted = False
    try:
        for i, rel in enumerate(sorted(sources), 1):
            full, text = sources[rel]
            if text is None:
                try:
                    with open(full, encoding="utf-8", errors="replace") as fh:
                        text = fh.read()
                except OSError as e:
                    lines += ["", "-" * 70, "FILE: %s" % rel, "UNREADABLE: %s" % e]
                    n["failed"] += 1
                    continue
            print("[%d/%d] %s ... " % (i, len(sources), rel), end="", flush=True)
            sf, tree = static_findings(text, rel)
            block = ["", "-" * 70, "FILE: %s" % rel]
            if sf:
                n["static"] += 1
                block.append("STATIC (exact):")
                block += ["- [SEVERITY: %s] LINE %d: %s" % (s, ln, msg) for s, ln, msg in sf]
            verdicts = []
            if not args.static_only:
                wins = list(split_windows(text, tree, limit))
                for first, last, code in wins:
                    prompt = AUDIT_PROMPT.format(collection=label, path=rel, first=first, last=last,
                                                 total=len(text.splitlines()), code=code)
                    try:
                        ans = chat(prompt)
                    except Exception as e:
                        verdicts.append("FAILED")
                        block.append("MODEL lines %d-%d: AUDIT CALL FAILED: %s" % (first, last, e))
                        continue
                    if not ans.strip():
                        verdicts.append("FAILED")
                        block.append("MODEL lines %d-%d: EMPTY MODEL RESPONSE" % (first, last))
                        continue
                    v = parse_verdict(ans)
                    verdicts.append(v)
                    hdr = "MODEL (advisory)" + (" lines %d-%d" % (first, last) if len(wins) > 1 else "") + ":"
                    block += [hdr, ans]
            if "FAILED" in verdicts:
                n["failed"] += 1
                status = "CALL FAILED"
            elif "ISSUES" in verdicts:
                n["issues"] += 1
                status = "ISSUES FOUND"
            elif "UNPARSED" in verdicts:
                n["unparsed"] += 1
                status = "UNPARSED (read it)"
            else:
                n["clean"] += 1
                status = "clean" if not args.static_only else "done"
            if sf:
                status += " + %d static" % len(sf)
            print(status)
            lines += block
            write_report(report_path + ".inprogress", lines)   # survives a crash
    except KeyboardInterrupt:
        interrupted = True
        print("\n[interrupted — writing partial report]")

    if args.static_only:
        n["clean"] = 0
    lines += ["", "=" * 70,
              "SUMMARY: %d files — %d model ISSUES, %d clean, %d unparsed, %d call failures; "
              "%d files with static findings%s"
              % (len(sources), n["issues"], n["clean"], n["unparsed"], n["failed"], n["static"],
                 "   (INTERRUPTED — partial)" if interrupted else ""),
              "STATIC findings are exact. MODEL findings are advisory: confirm each one",
              "against the code (ideally with a failing test) before changing anything."]
    write_report(report_path, lines)
    try:
        os.remove(report_path + ".inprogress")
    except OSError:
        pass
    print("\nReport: %s" % report_path)
    print("Summary: %d model issues, %d clean, %d unparsed, %d failures, %d with static findings"
          % (n["issues"], n["clean"], n["unparsed"], n["failed"], n["static"]))


if __name__ == "__main__":
    main()
SCRIPT_EOF_AUDIT

  cat > "$LOCAL_AI/suite_check.py" << 'SCRIPT_EOF_SUITE'
#!/usr/bin/env python3
# suite_check.py v1.0 — run the dam-suite tests and runs locally in your conda envs,
# then (optionally) have the local model explain each failure. Stdlib only.
#
#   suite_check.py nd     --repo ~/Documents/DSHazard/nd_hazard          CI fast-checks + plugin suites
#   suite_check.py nd     --repo ... --models                            + LISFLOOD-FP/ANUGA model tests
#   suite_check.py dwr    --repo ~/Documents/DWR_Plugins                  same discovery on the DamSafety repo
#   suite_check.py runner --repo ... selftest|check|run CONFIG.json        Breach Runner without QGIS (ndbreach_cli)
#   suite_check.py crest  --repo ~/Documents/DSHazard/crest              npm ci, typecheck, lint, test
#   add --triage to send each failing step's log (and the code it points at) to the local model.
#
# The tests are the source of truth. The model only explains a failure you already have.
import os, sys, re, json, shutil, argparse, subprocess, time, urllib.request, urllib.error
from datetime import datetime

CHAT_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/chat"
MODEL = os.environ.get("HEIM_MODEL", "heim")
NUM_CTX = int(os.environ.get("HEIM_NUM_CTX", "16384"))
REPORT_DIR = os.path.expanduser("~/local-ai/reports")
DEFAULT_LISFLOOD = os.path.expanduser("~/nd-dam-suite/bin/lisflood")   # built by the Mac installer

ENV_HINTS = {
    "ndqgis": "conda create -n ndqgis -c conda-forge --override-channels --strict-channel-priority "
              "python=3.12 qgis=3.34 draco=1.5.7 'numpy<2' scipy",
    "ndanuga": "conda create -n ndanuga -c conda-forge --override-channels --strict-channel-priority "
               "python=3.12 anuga=4.0.1 gmsh python-gmsh scipy",
    "ndnode": "conda create -n ndnode -c conda-forge --override-channels nodejs=22 python=3.12",
}


# ---------------------------------------------------------------- conda glue
def conda_exe():
    for c in (os.environ.get("CONDA_EXE"), shutil.which("conda"),
              os.path.expanduser("~/miniconda3/bin/conda"), os.path.expanduser("~/miniconda/bin/conda"),
              os.path.expanduser("~/miniforge3/bin/conda")):
        if c and os.path.exists(c):
            return c
    sys.exit("conda not found. Open a terminal where `conda` works, or set CONDA_EXE.")


def env_prefix(conda, name):
    # the suite's env is <conda base>/envs/<name> (made by path); a same-named env elsewhere (an
    # older install's ~/micromamba/envs/<name>) sorts first in `env list`, so it is the fallback
    try:
        base = subprocess.run([conda, "info", "--base"], capture_output=True, text=True).stdout.strip()
    except OSError:
        base = ""
    if base and os.path.isdir(os.path.join(base, "envs", name, "conda-meta")):
        return os.path.join(base, "envs", name)
    out = subprocess.run([conda, "env", "list", "--json"], capture_output=True, text=True)
    try:
        envs = json.loads(out.stdout)["envs"]
    except (ValueError, KeyError):
        envs = []
    for p in envs:
        if os.path.basename(p) == name:
            return p
    hint = ENV_HINTS.get(name, "conda create -n %s ..." % name)
    sys.exit("conda env '%s' not found. Create it once:\n  %s" % (name, hint))


def in_env(conda, env, argv):
    """argv run inside a conda env with its activation scripts (GDAL_DATA, PROJ, Qt plugins)."""
    return [conda, "run", "--no-capture-output", "-n", env] + argv


# ------------------------------------------------------------------ stepping
class Steps:
    def __init__(self, label):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.dir = os.path.join(REPORT_DIR, "suite_%s_%s" % (label, stamp))
        os.makedirs(self.dir, exist_ok=True)
        self.results = []          # (name, rc, seconds, log)

    def run(self, name, argv, cwd, env=None, timeout=3600):
        log = os.path.join(self.dir, re.sub(r"[^A-Za-z0-9_.-]+", "_", name) + ".log")
        print("== %s" % name, flush=True)
        t0 = time.time()
        e = dict(os.environ)
        e.update(env or {})
        e.pop("PYTHONPATH", None)      # a shell PYTHONPATH has broken the ND tools before
        with open(log, "w", encoding="utf-8") as fh:
            fh.write("$ (cd %s && %s)\n\n" % (cwd, " ".join(argv)))
            fh.flush()
            try:
                p = subprocess.Popen(argv, cwd=cwd, env=e, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, errors="replace")
                for line in p.stdout:
                    fh.write(line)
                rc = p.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                p.kill()
                rc = 124
                fh.write("\n[TIMEOUT after %ds]\n" % timeout)
            except FileNotFoundError as ex:
                rc = 127
                fh.write("\n[not found: %s]\n" % ex)
        dt = time.time() - t0
        print("   %s  (%.0fs)  %s" % ("PASS" if rc == 0 else "FAIL rc=%d" % rc, dt, log), flush=True)
        self.results.append((name, rc, dt, log))
        return rc

    def summary(self):
        bad = [r for r in self.results if r[1] != 0]
        print("\n" + "=" * 70)
        for name, rc, dt, _ in self.results:
            print("  %-4s %-48s %6.0fs" % ("ok" if rc == 0 else "FAIL", name[:48], dt))
        print("%d steps, %d failed. Logs: %s" % (len(self.results), len(bad), self.dir))
        return bad


# ------------------------------------------------------------------- targets
def discover_python_suites(repo):
    """Mirror the nd_hazard CI layout: <pkg>/tests/run_tests.py run as modules from the repo root,
    and packages with only tests/test_*.py run file by file."""
    mods, files = [], []
    for d in sorted(os.listdir(repo)):
        tdir = os.path.join(repo, d, "tests")
        if d.startswith(".") or d in ("releases", "docs", "tools", "shared") or not os.path.isdir(tdir):
            continue
        if os.path.isfile(os.path.join(tdir, "run_tests.py")):
            mods.append(d)
        else:
            files += [os.path.join(d, "tests", f) for f in sorted(os.listdir(tdir))
                      if f.startswith("test_") and f.endswith(".py")]
    return mods, files


def target_plugins(args, conda, steps):
    repo = os.path.abspath(os.path.expanduser(args.repo))
    env_prefix(conda, args.qgis_env)
    py = in_env(conda, args.qgis_env, ["python"])
    qt = {"QT_QPA_PLATFORM": "offscreen"}
    for f in ("tools/ci_checks.py", "tools/test_ci_checks.py"):
        if os.path.isfile(os.path.join(repo, f)):
            steps.run("fast: " + f, py + [f], repo, qt, timeout=900)
    mods, files = discover_python_suites(repo)
    if args.only:
        mods = [m for m in mods if args.only in m]
        files = [f for f in files if args.only in f]
    for m in mods:
        steps.run("suite: %s" % m, py + ["-m", m + ".tests.run_tests"], repo, qt)
    for f in files:
        steps.run("test: %s" % f, py + [f], repo, qt, timeout=1800)
    if args.gui and os.path.isfile(os.path.join(repo, "tools/gui_lint.py")):
        steps.run("gui_lint", py + ["-X", "faulthandler", "tools/gui_lint.py"], repo, qt)
    if args.models:
        runner = next((m for m in ("nd_breach_runner",) if os.path.isdir(os.path.join(repo, m))), None)
        if not runner:
            print("   (no nd_breach_runner package here; --models skipped)")
            return
        menv = dict(qt)
        lis = args.lisflood or DEFAULT_LISFLOOD
        if os.path.isfile(lis):
            menv["NDBREACH_LISFLOOD"] = lis
        else:
            print("   ! no LISFLOOD-FP at %s — model tests that need it will skip or fail" % lis)
        anuga = os.path.join(env_prefix(conda, args.anuga_env), "bin", "python")
        menv["NDBREACH_ANUGA_PYTHON"] = anuga
        menv["OMP_NUM_THREADS"] = str(args.threads)
        steps.run("models: %s --models" % runner, py + ["-m", runner + ".tests.run_tests", "--models"],
                  repo, menv, timeout=7200)


def target_runner(args, conda, steps):
    repo = os.path.abspath(os.path.expanduser(args.repo))
    cli = None
    for cand in ("nd_breach_runner/scripts/ndbreach_cli.py", "DamSafety_Runner/scripts/ndbreach_cli.py"):
        if os.path.isfile(os.path.join(repo, cand)):
            cli = cand
            break
    if not cli:
        sys.exit("ndbreach_cli.py not found under %s" % repo)
    env_prefix(conda, args.qgis_env)
    py = in_env(conda, args.qgis_env, ["python"])
    extra = []
    lis = args.lisflood or DEFAULT_LISFLOOD
    if args.action in ("check", "run", "estimate") and os.path.isfile(lis):
        extra += ["--lisflood", lis]
    if args.action in ("check", "run", "estimate"):
        extra += ["--anuga-python", os.path.join(env_prefix(conda, args.anuga_env), "bin", "python"),
                  "--threads", str(args.threads)]
    argv = py + [cli, args.action] + ([args.config] if args.config else []) + extra
    steps.run("runner: %s" % args.action, argv, repo, {"OMP_NUM_THREADS": str(args.threads)}, timeout=4 * 3600)


def target_crest(args, conda, steps):
    repo = os.path.abspath(os.path.expanduser(args.repo))
    env_prefix(conda, args.node_env)
    run = lambda *a: in_env(conda, args.node_env, list(a))
    nm, lock = os.path.join(repo, "node_modules"), os.path.join(repo, "package-lock.json")
    if not os.path.isdir(nm) or os.path.getmtime(lock) > os.path.getmtime(nm):
        steps.run("npm ci", run("npm", "ci"), repo, timeout=1800)
    for s in ("typecheck", "lint", "test"):
        steps.run("npm run " + s, run("npm", "run", s), repo, timeout=1800)
    if args.desktop:
        steps.run("npm run test:desktop", run("npm", "run", "test:desktop"), repo)
    if args.validate:
        dam, flood = args.validate
        steps.run("validate:crest", run("npm", "run", "validate:crest", "--", "--runner", dam, "--crest", flood),
                  repo)


# -------------------------------------------------------------------- triage
TRACE_RE = re.compile(r'File "([^"]+)", line (\d+)')
TS_RE = re.compile(r"((?:src|scripts|server)/[\w./-]+\.(?:ts|tsx|mjs|js))[(:](\d+)")


def code_context(repo, log_text, radius=30):
    """The deepest traceback frame inside the repo, with line numbers."""
    hits = [(f, int(n)) for f, n in TRACE_RE.findall(log_text)] + \
           [(f, int(n)) for f, n in TS_RE.findall(log_text)]
    for f, n in reversed(hits):
        full = f if os.path.isabs(f) else os.path.join(repo, f)
        full = os.path.realpath(full)
        if full.startswith(os.path.realpath(repo) + os.sep) and os.path.isfile(full):
            with open(full, encoding="utf-8", errors="replace") as fh:
                lines = fh.read().splitlines()
            a, b = max(1, n - radius), min(len(lines), n + radius)
            body = "\n".join("%5d| %s" % (i, lines[i - 1]) for i in range(a, b + 1))
            return "%s (line %d)\n%s" % (os.path.relpath(full, repo), n, body)
    return "(no frame inside the repository found in the log)"


def chat(prompt):
    payload = {"model": MODEL, "messages": [{"role": "user", "content": prompt}], "stream": False,
               "think": True, "options": {"temperature": 0.6, "top_p": 0.95, "top_k": 20,
                                          "num_ctx": NUM_CTX, "num_predict": 4096}}
    req = urllib.request.Request(CHAT_URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=1800) as r:
            out = json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 400:
            payload.pop("think")
            req = urllib.request.Request(CHAT_URL, data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=1800) as r:
                out = json.loads(r.read())
        else:
            raise
    txt = (out.get("message") or {}).get("content") or ""
    return re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()


def triage(repo, failures, out_dir):
    path = os.path.join(out_dir, "TRIAGE.txt")
    lines = ["FAILURE TRIAGE — model %s (advisory; the logs are the facts)" % MODEL, "=" * 70]
    for name, rc, _, log in failures:
        with open(log, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        tail = "\n".join(text.splitlines()[-150:])
        prompt = ("A test step failed. Say in a few lines (1) whether this is an ENVIRONMENT problem "
                  "(missing module, wrong numpy/GDAL/Qt version, missing LISFLOOD-FP/ANUGA, network) "
                  "or a CODE bug, (2) the most likely cause, citing log lines and code line numbers, "
                  "(3) the smallest next check to confirm it. Do not invent code you cannot see; say "
                  "UNSURE when unsure.\n\nSTEP: %s (exit %d)\n\n=== LOG TAIL ===\n%s\n\n=== CODE ===\n%s"
                  % (name, rc, tail, code_context(repo, text)))
        print("triage: %s ..." % name, flush=True)
        try:
            ans = chat(prompt)
        except Exception as e:
            ans = "TRIAGE CALL FAILED: %s" % e
        lines += ["", "-" * 70, "STEP: %s (exit %d)  log: %s" % (name, rc, log), ans]
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(tmp, path)
    print("Triage: %s" % path)


# ---------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Run the dam-suite tests/runs in conda envs.")
    ap.add_argument("target", choices=["nd", "dwr", "runner", "crest"])
    ap.add_argument("action", nargs="?", default=None, help="runner: selftest | check | run | estimate | hydrograph")
    ap.add_argument("config", nargs="?", default=None, help="runner: config JSON for run/estimate/hydrograph")
    ap.add_argument("--repo", required=True)
    ap.add_argument("--qgis-env", default="ndqgis")
    ap.add_argument("--anuga-env", default="ndanuga")
    ap.add_argument("--node-env", default="ndnode")
    ap.add_argument("--lisflood", default="")
    ap.add_argument("--threads", type=int, default=1, help="OpenMP threads (1 is the efficient choice)")
    ap.add_argument("--only", default="", help="nd/dwr: only suites/tests whose name contains this")
    ap.add_argument("--models", action="store_true", help="nd/dwr: also run the model tests")
    ap.add_argument("--gui", action="store_true", help="nd/dwr: also run tools/gui_lint.py")
    ap.add_argument("--desktop", action="store_true", help="crest: also the desktop smoke test")
    ap.add_argument("--validate", nargs=2, metavar=("DAM_FOLDER", "FLOOD_GEOJSON"),
                    help="crest: score a Crest layer against a Runner run")
    ap.add_argument("--triage", action="store_true", help="ask the local model to explain failures")
    args = ap.parse_args()

    conda = conda_exe()
    steps = Steps(args.target)
    if args.target in ("nd", "dwr"):
        target_plugins(args, conda, steps)
    elif args.target == "runner":
        if args.action not in ("selftest", "check", "run", "estimate", "hydrograph"):
            sys.exit("runner needs an action: selftest | check | run CONFIG | estimate CONFIG | hydrograph CONFIG")
        if args.action in ("run", "estimate", "hydrograph") and not args.config:
            sys.exit("runner %s needs a config JSON (make one: runner template)" % args.action)
        if args.config:
            args.config = os.path.abspath(os.path.expanduser(args.config))
        target_runner(args, conda, steps)
    else:
        target_crest(args, conda, steps)
    bad = steps.summary()
    if bad and args.triage:
        triage(os.path.abspath(os.path.expanduser(args.repo)), bad, steps.dir)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
SCRIPT_EOF_SUITE

  cat > "$LOCAL_AI/dam_chain.py" << 'SCRIPT_EOF_CHAIN'
#!/usr/bin/env python3
# dam_chain.py v1.6.1 — run the dam-plugin sets headless from Terminal (conda), stdlib only.
#
#   dam_chain.py setup                       one-time: batch profiles that point at your QGIS
#                                            profiles "nd", "damsafety" and "damit", plugins enabled
#   dam_chain.py plugins --set nd|dwr|damit  load every plugin of the set, check the chain's
#                                            algorithms are there, run the self-tests
#   dam_chain.py open --set nd|dwr|damit     open QGIS (GUI) with that set's profile
#   dam_chain.py seed --dams-folder D --csv dams.csv
#                                            make <D>/<dam_id>/dam.json for each row (never overwrites)
#   dam_chain.py run --set nd  --dams-folder D --ids DWR-2801,DWR-4031
#                                            per dam: Get data -> Screening -> Runner -> Hazard
#                                            (ndhazard:getdamdata, then ndhazard:suitechain)
#                                            --hi-res downloads a 1 m DEM (DEM_CELL_M=1).
#                                            --triage asks the local Ollama model to explain a
#                                            failed step (writes TRIAGE.txt next to the run log).
#                                            Defaults can live in the environment (a --flag still wins):
#                                              DAMCHAIN_GETDATA_PARAM, DAMCHAIN_BREACH_PARAM,
#                                              DAMCHAIN_SCREEN_PARAM, DAMCHAIN_CLASSIFY_PARAM
#                                            each a space-separated list of KEY=VALUE, e.g.
#                                              export DAMCHAIN_GETDATA_PARAM="DEM_CELL_M=1 DEM_MI=15"
#   dam_chain.py run --set dwr --dams LAYER --ids 2801,4031 --out D --dem DEM --screen-work W
#                                            the DamSafety Runner's own list chain
#                                            (ndbreach:chainbatch: Screening -> Runner -> Hazard)
#   dam_chain.py run --set damit --dams LAYER --ids A,B --out D --dem DEM [--cell 5 --solver fv2]
#                                            DamIT Runner breach runs for a dams layer
#                                            (damit_run:batch; DamIT Hazard has no batch classifier
#                                            yet). Checks first: files, the dam ids in the layer,
#                                            and every option name against the installed Runner.
#   --cell / --solver / --manning / --runner-param KEY=VALUE (and, for the damit set, --param) are
#   checked against the Runner's own parameter list (qgis_process help) before anything runs; an
#   enum takes its option text (--runner-param SCENARIO=sunny) or its number; text that fits two
#   options is refused. --check-only runs only those checks. The damit set passes --lisflood only
#   when you give it (a binary, or builtin / gpu / gpu-sgc); otherwise the Runner's setting is used.
#   dam_chain.py vor ask|research|search|ingest|chat|list ...
#                                            the literature research assistant (vor, a
#                                            separate model and library from heim); same as typing
#                                            vor ...  (v1.4)
#   dam_chain.py audit [--repo R] [--zips Z] [--heim] [--golden --results D] ...
#                                            local repo audit: release/packaging, security patterns,
#                                            network hosts, optional Heim diff review, golden runs.
#                                            Report in ~/local-ai/reports (repo_audit.py, v1.5)
#   dam_chain.py crest --set nd|dwr          open the Crest desk wired to that set: its Report-step
#                                            buttons (dam folder, screening, flood model) run that
#                                            set's plugins, in ~/CrestDams/<set>
#
# Every run goes through qgis_process in the conda env (ndqgis), with the set's own QGIS
# profile, so ND, DamSafety and DamIT never load together (they share Processing ids).
# v1.6.0 (2026-11-23): the DamIT set (--set damit, profile "damit"), the QGIS profiles folder
# of Linux and Windows as well as macOS, and option names checked before a run.
# v1.6.1: a wrong path is said before conda or QGIS is looked for; after a run, each dam's result
# folder and the `heim runs add` line that reads them into Heim.
# --dry-run prints the commands without running them. Logs: <dams folder>/_chain_logs/.
import os, sys, re, csv, json, time, shutil, argparse, subprocess, threading, urllib.request, urllib.error
from datetime import datetime

def _default_profiles():
    """Where QGIS keeps its profiles on this computer (the installers use the same folders)."""
    if sys.platform == "darwin":
        return "~/Library/Application Support/QGIS/QGIS3/profiles"
    if os.name == "nt":
        return os.path.join(os.environ.get("APPDATA", "~"), "QGIS", "QGIS3", "profiles")
    return "~/.local/share/QGIS/QGIS3/profiles"


QGIS_PROFILES = os.path.expanduser(os.environ.get("DAMCHAIN_QGIS_PROFILES", _default_profiles()))
BATCH_ROOT = os.path.expanduser(os.environ.get("DAMCHAIN_BATCH_ROOT", "~/local-ai/qgis-batch"))
CREST_DIR = os.path.expanduser(os.environ.get("DAMCHAIN_CREST_DIR", "~/local-ai/crest-desktop"))

# Local Ollama triage (shared convention with suite_check.py / audit_plugin.py): optional, advisory.
HEIM_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/chat"
HEIM_MODEL = os.environ.get("HEIM_MODEL", "heim")
HEIM_NUM_CTX = int(os.environ.get("HEIM_NUM_CTX", "16384"))
SETS = {
    "nd": {"profile": "nd", "runner": "nd_breach_runner",
           "plugins": ["ND_Dam_Hazard_Helper", "nd_breach_runner", "nd_dam_screening",
                       "nd_data_updater"],
           "needs": ["ndhazard:getdamdata", "ndhazard:suitechain", "nddam:runchain",
                     "ndbreach:rundam", "ndhazard:classify", "ndbreach:selftest", "nddam:selftest"]},
    "dwr": {"profile": "damsafety", "runner": "DamSafety_Runner",
            "plugins": ["DamSafety_Core", "DamSafety_Setup", "DamSafety_Data", "DamSafety_Screening",
                        "DamSafety_Runner", "DamSafety_Hazard", "DamSafety_HazardLite",
                        "DamSafety_PMP"],
            "needs": ["ndbreach:chainbatch", "nddam:runchain", "ndbreach:batch",
                      "ndhazard:classify", "ndbreach:selftest", "nddam:selftest"]},
    # v1.6.0: DamIT (the national suite). No self-test tools: `plugins --selftest` runs damit_run:check.
    "damit": {"profile": "damit", "runner": "damit_runner",
              "plugins": ["damit_core", "damit_catalog", "damit_setup", "damit_data", "damit_screener",
                          "damit_runner", "damit_hazard", "damit_hazardlite", "damit_pmp", "damit_finder"],
              "needs": ["damit_run:batch", "damit_run:rundam", "damit_run:check", "damit_run:checkhandoff",
                        "damit_screen:preflight", "damit_screen:runchain", "damit:classify"]},
}
# The Runner tool whose options --cell / --solver / --manning / --runner-param set, per set.
RUNNER_ALG = {"dwr": "ndbreach:batch", "damit": "damit_run:batch"}
SOLVER_WORDS = ("default", "acc", "fv2", "mwdg2")
# --lisflood may name the DamIT Runner's in-process engines instead of a binary (damit_runner/core/lisflood.py)
DAMIT_ENGINE_WORDS = ("builtin", "built-in", "built in", "internal", "gpu", "metal", "gpu engine", "metalflood",
                      "gpu-sgc", "metal-sgc", "sgc", "boann-sgc", "gpu sgc", "subgrid channels",
                      "sub-grid channels")
DWR_HEC = {"run": 0, "wait": 1, "skip": 2}
DWR_STOP = {"end": 0, "screening": 1, "runner": 2}
DEM_UNITS = {"detect": 0, "feet": 1, "us-feet": 2, "meters": 3}


# ------------------------------------------------------------------ plumbing
def conda_exe():
    for c in (os.environ.get("CONDA_EXE"), shutil.which("conda"),
              os.path.expanduser("~/miniconda3/bin/conda"), os.path.expanduser("~/miniconda/bin/conda"),
              os.path.expanduser("~/miniforge3/bin/conda")):
        if c and os.path.exists(c):
            return c
    sys.exit("conda not found. Open a Terminal where `conda` works, or set CONDA_EXE.")


def env_prefix(conda, name):
    # the suite's env is <conda base>/envs/<name> (made by path); a same-named env elsewhere (an
    # older install's ~/micromamba/envs/<name>) sorts first in `env list`, so it is the fallback
    try:
        base = subprocess.run([conda, "info", "--base"], capture_output=True, text=True).stdout.strip()
    except OSError:
        base = ""
    if base and os.path.isdir(os.path.join(base, "envs", name, "conda-meta")):
        return os.path.join(base, "envs", name)
    out = subprocess.run([conda, "env", "list", "--json"], capture_output=True, text=True)
    try:
        for p in json.loads(out.stdout)["envs"]:
            if os.path.basename(p) == name:
                return p
    except (ValueError, KeyError):
        pass
    sys.exit("conda env '%s' not found — run the suite installer first." % name)


def find_qgis_process(prefix, override=""):
    if override:
        return override
    for c in (os.path.join(prefix, "bin", "qgis_process"),
              os.path.join(prefix, "QGIS.app", "Contents", "MacOS", "bin", "qgis_process"),
              os.path.join(prefix, "QGIS.app", "Contents", "MacOS", "qgis_process")):
        if os.path.isfile(c):
            return c
    return "qgis_process"          # on the env's PATH after activation


class QP:
    """qgis_process inside the conda env, with one set's batch profile."""

    def __init__(self, args, set_name):
        self.dry = args.dry_run
        self.quiet = getattr(args, "quiet", False)
        if self.dry:
            self.conda, self.prefix = shutil.which("conda") or "conda", "<%s>" % args.env
        else:
            self.conda = conda_exe()
            self.prefix = env_prefix(self.conda, args.env)
        self.qp = find_qgis_process(self.prefix, args.qgis_process)
        self.base = os.path.join(BATCH_ROOT, set_name)
        self.env = dict(os.environ)
        self.env.pop("PYTHONPATH", None)
        self.env.update({"QGIS_CUSTOM_CONFIG_PATH": self.base, "QT_QPA_PLATFORM": "offscreen",
                         "OMP_NUM_THREADS": str(args.threads), "NDBREACH_ANUGA_MESHER": "gmsh"})
        self.envname = args.env
        self.anuga_py = ""
        if not self.dry:
            self._pick_anuga()
        lis = os.path.expanduser(args.lisflood or "")
        if set_name == "damit" and not getattr(args, "lisflood_given", True):
            # The DamIT Runner's own engine setting decides. The suite's binary goes only in
            # DAMIT_LISFLOOD, which the Runner reads after its saved settings, when it searches for a
            # build (data_conventions.lisflood_candidates), so a setting chosen in QGIS still wins.
            # Only for the older ~/nd-dam-suite build, and only when the Runner's own search (its
            # DAMSUITE_PREFIX or ~/dam-suite bin, then PATH) would find nothing ahead of it.
            sp = self.env.get("DAMSUITE_PREFIX", "").strip()
            ahead = [os.path.join(r, "bin", x) for r in (sp, os.path.expanduser("~/dam-suite")) if r
                     for x in ("lisflood", "lisflood.exe")]
            if lis and os.path.isfile(lis) and not any(os.path.isfile(x) for x in ahead) \
                    and not shutil.which("lisflood", path=self.env.get("PATH")):
                self.env.setdefault("DAMIT_LISFLOOD", lis)
            lis = ""
        if lis and os.path.isfile(lis):
            # Also read by tools that get no EXE parameter (DamSafety Screening's self-test before 0.18.5).
            self.env["NDBREACH_LISFLOOD"] = lis

    def _pick_anuga(self):
        """v1.5.1: the Runner takes its saved provider setting, else the first conda env named
        *anuga* in alphabetical order, so an older env "anuga" (no gmsh) wins over the suite's
        "ndanuga" (the env variable alone does not beat the saved setting, so the self-test and
        runs also get ANUGA_PYTHON as a parameter). Point it at ndanuga unless
        NDBREACH_ANUGA_PYTHON is set, and ask for gmsh only when that Python can import gmsh
        (otherwise gmsh_or_default: the default ANUGA mesh, with a note in the log)."""
        py = self.env.get("NDBREACH_ANUGA_PYTHON", "")
        if not py:
            cand = os.path.join(os.path.dirname(self.prefix), "ndanuga", "bin", "python")
            if os.path.isfile(cand):
                py = self.env["NDBREACH_ANUGA_PYTHON"] = cand
        self.anuga_py = py
        if py and "NDBREACH_ANUGA_MESHER" not in os.environ:
            try:
                ok = subprocess.run([py, "-c", "import gmsh"], capture_output=True, timeout=120).returncode == 0
            except (OSError, subprocess.SubprocessError):
                ok = False
            if not ok:
                self.env["NDBREACH_ANUGA_MESHER"] = "gmsh_or_default"
                print("  note: %s has no gmsh; ANUGA uses its default mesh (conda install -n <env> "
                      "python-gmsh gmsh to add it)" % py)

    def argv(self, *qp_args):
        return [self.conda, "run", "--no-capture-output", "-n", self.envname, self.qp] + list(qp_args)

    @staticmethod
    def _is_noise(t):
        return (not t) or ("XDG_RUNTIME_DIR" in t) or t.startswith("Warning 1:") \
            or t.startswith("QStandardPaths") or t.startswith("Warning:")

    def run(self, alg, params, log_path, timeout=None, label=""):
        """Returns (ok, results dict, last error lines). Streams the plugin's own progress lines
        to the terminal (unless --quiet) with a heartbeat, so a long step never looks frozen."""
        cmd = self.argv("--json", "run", alg, "--") + ["%s=%s" % (k, v) for k, v in params.items()]
        shown = " ".join(_q(c) for c in cmd)
        if self.dry:
            print("  DRY  QGIS_CUSTOM_CONFIG_PATH=%s %s" % (_q(self.base), shown))
            return True, {}, ""
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        tag = label or alg
        out_chunks, start, last, in_json = [], time.time(), [time.time()], [False]
        with open(log_path, "w", encoding="utf-8") as log:
            log.write("$ %s\n\n" % shown)
            log.flush()
            try:
                p = subprocess.Popen(cmd, env=self.env, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True, bufsize=1)
            except OSError as e:
                log.write("\n[LAUNCH FAILED] %s\n" % e)
                return False, {}, str(e)

            def pump_out():
                for line in p.stdout:
                    out_chunks.append(line)
                    last[0] = time.time()
                    t = line.strip()
                    if t.startswith("{"):
                        in_json[0] = True           # the --json result block begins; stop echoing
                    if not self.quiet and not in_json[0] and not self._is_noise(t):
                        sys.stdout.write("      %s\n" % t)
                        sys.stdout.flush()

            def pump_err():
                for line in p.stderr:
                    log.write(line)
                    log.flush()

            stop = threading.Event()

            def beat():
                while not stop.wait(20):
                    if not self.quiet and time.time() - last[0] >= 18:
                        sys.stdout.write("      ... %s running (%ds elapsed)\n"
                                         % (tag, int(time.time() - start)))
                        sys.stdout.flush()

            threads = [threading.Thread(target=f, daemon=True) for f in (pump_out, pump_err, beat)]
            for th in threads:
                th.start()
            try:
                p.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                p.kill()
                stop.set()
                threads[0].join(2); threads[1].join(2)
                log.write("\n[TIMEOUT]\n")
                return False, {}, "timeout"
            stop.set()
            threads[0].join(2); threads[1].join(2)
            out = "".join(out_chunks)
            log.write("\n--- stdout ---\n" + (out or ""))
        res = _json_results(out)
        if p.returncode == 0 and res.get("OK") is not False:
            return True, res, ""
        if p.returncode == 0:      # the algorithm finished but reports a failure (self-tests)
            return False, res, "failed step %s, see %s" % (res.get("FAILED_STEP", "?"),
                                                           res.get("REPORT") or log_path)
        with open(log_path, encoding="utf-8", errors="replace") as fh:
            tail = []
            for l in fh.read().split("\n--- stdout ---")[0].splitlines():
                l = l.strip()
                if l and not self._is_noise(l) and (not tail or tail[-1] != l):
                    tail.append(l)
        return False, res, " | ".join(tail[-2:])

    def plain(self, *qp_args):
        cmd = self.argv(*qp_args)
        if self.dry:
            print("  DRY  %s" % " ".join(_q(c) for c in cmd))
            return 0, ""
        p = subprocess.run(cmd, env=self.env, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr


def _json_results(out):
    """qgis_process --json results. Plugins print log lines to stdout before the JSON, so parse
    from the first line that is just "{"."""
    out = out or ""
    for start in [0] + [m.start() + 1 for m in re.finditer(r"\n\{", out)]:
        try:
            return json.loads(out[start:]).get("results") or {}
        except (ValueError, AttributeError):
            continue
    return {}


def _q(s):
    s = str(s)
    return s if re.fullmatch(r"[\w@%+=:,./-]+", s) else "'" + s.replace("'", "'\\''") + "'"


def _paste(s):
    """A path for a line the user copies into THEIR shell: double quotes on Windows (cmd and
    PowerShell both read them), _q's single quotes elsewhere. _q stays for the POSIX wrappers."""
    if os.name == "nt":
        return subprocess.list2cmdline([str(s)])
    return _q(s)


def _heim_chat(prompt, timeout=1800):
    """Ask the local Ollama model once; return its text (thinking stripped). Raises on transport error."""
    payload = {"model": HEIM_MODEL, "messages": [{"role": "user", "content": prompt}],
               "stream": False, "think": True,
               "options": {"temperature": 0.6, "top_p": 0.95, "top_k": 20,
                           "num_ctx": HEIM_NUM_CTX, "num_predict": 4096}}
    def _post(pl):
        req = urllib.request.Request(HEIM_URL, data=json.dumps(pl).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    try:
        out = _post(payload)
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        payload.pop("think")                       # some models reject the think flag
        out = _post(payload)
    txt = (out.get("message") or {}).get("content") or ""
    return re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()


def triage_failure(step_name, err, log_path, out_dir):
    """Send a failed step's log tail to the local model and append an advisory note to TRIAGE.txt.
    Advisory only: the log is the fact. Never raises (a triage problem must not fail the run)."""
    tail = ""
    try:
        with open(log_path, encoding="utf-8", errors="replace") as fh:
            tail = "\n".join(fh.read().splitlines()[-150:])
    except Exception:                                                        # noqa
        tail = "(log not readable: %s)" % log_path
    prompt = ("A dam-suite step failed while running headless in QGIS (qgis_process). In a few lines, "
              "say (1) whether this is an ENVIRONMENT/DATA problem (no offline pack or chosen layers, "
              "missing DEM, DEM no-data at the flood edge, LISFLOOD-FP/ANUGA missing, wrong DEM units, "
              "network/proxy) or a CODE bug, (2) the most likely cause citing log lines, (3) the "
              "smallest next check or fix. Do not invent anything you cannot see in the log; say UNSURE "
              "when unsure.\n\nSTEP: %s\nERROR: %s\n\n=== LOG TAIL ===\n%s"
              % (step_name, err or "(none)", tail))
    print("   triage (%s): asking %s ..." % (step_name, HEIM_MODEL), flush=True)
    try:
        ans = _heim_chat(prompt)
    except Exception as e:                                                   # noqa
        ans = ("TRIAGE UNAVAILABLE: could not reach Ollama at %s (%s). Start Ollama and pull the "
               "model, or set OLLAMA_URL / HEIM_MODEL." % (HEIM_URL, e))
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "TRIAGE.txt")
    block = ["", "=" * 72, "%s  STEP: %s" % (_stamp(), step_name),
             "error: %s" % (err or "(none)"), "log:   %s" % log_path,
             "model: %s (advisory; the log is the fact)" % HEIM_MODEL, "-" * 72, ans]
    with open(path, "a", encoding="utf-8") as fh:
        fh.write("\n".join(block) + "\n")
    print("   triage -> %s" % path, flush=True)
    for ln in ans.splitlines()[:6]:
        print("      | " + ln, flush=True)
    return path


def parse_kv(items):
    out = {}
    for it in items or []:
        if "=" not in it:
            sys.exit("--param needs KEY=VALUE, got: %s" % it)
        k, v = it.split("=", 1)
        out[k.strip()] = v
    return out


def _env_kv(env_name):
    """KEY=VALUE defaults from an environment variable, split on whitespace.
    e.g.  export DAMCHAIN_BREACH_PARAM="CELL=10 MANNING=0.06"
    """
    raw = (os.environ.get(env_name) or "").strip()
    return [tok for tok in re.split(r"\s+", raw) if tok] if raw else []


def kv(items, env_name=None):
    """parse_kv with environment defaults applied first; a --flag value overrides the env."""
    out = {}
    if env_name:
        out.update(parse_kv(_env_kv(env_name)))
    out.update(parse_kv(items))
    return out


def read_ids(args):
    ids = [i.strip() for i in (args.ids or "").split(",") if i.strip()]
    if args.ids_csv:
        with open(os.path.expanduser(args.ids_csv), newline="", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                v = (row.get("dam_id") or "").strip()
                if v and v not in ids:
                    ids.append(v)
    return ids


def write_atomic(path, text):
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


# ---------------------------------------------------------------- commands
def cmd_setup(args):
    """~/local-ai/qgis-batch/<set>/profiles/default -> your real QGIS profile, plugins enabled."""
    for set_name, spec in SETS.items():
        prof = getattr(args, "%s_profile" % set_name, "") or spec["profile"]
        real = os.path.join(QGIS_PROFILES, prof)
        link_dir = os.path.join(BATCH_ROOT, set_name, "profiles")
        link = os.path.join(link_dir, "default")
        if not os.path.isdir(real):
            print("! %s: no QGIS profile '%s' at %s — install that set first (skipped)" % (set_name, prof, real))
            continue
        os.makedirs(link_dir, exist_ok=True)
        if os.path.islink(link):
            os.remove(link)
        elif os.path.exists(link):
            sys.exit("%s exists and is not a link; move it away first" % link)
        os.symlink(real, link)
        print("%s: batch profile -> %s" % (set_name, real))
        qp = QP(args, set_name)
        failed = []
        for p in spec["plugins"]:
            if os.path.isdir(os.path.join(real, "python", "plugins", p)):
                rc, out = qp.plain("plugins", "enable", p)
                # rc 1 also means "already enabled" or "no Processing provider" (damit_core); only a
                # qgis_process that could not start at all (126/127, a crash) is a failure here
                if rc not in (0, 1) and not args.dry_run:
                    failed.append(p)
        if failed:
            print("   ! qgis_process could not start to enable %s. Is QGIS installed in the conda "
                  "environment '%s'?" % (", ".join(failed), args.env))
        else:
            print("   plugins enabled for qgis_process; `dam_chain.py plugins --set %s` checks the tools"
                  % set_name)


def cmd_plugins(args):
    spec = SETS[args.set]
    qp = QP(args, args.set)
    rc, out = qp.plain("list")
    if not args.dry_run:
        have = set(re.findall(r"\b(\w+:\w+)\b", out))
        # v1.5: `qgis_process list` leaves out tools hidden from the toolbox (the DamSafety
        # self-tests, Screening's run-chain): ask for each one by id before calling it missing
        for alg in spec["needs"]:
            if alg not in have:
                rc_h, _ = qp.plain("help", alg)
                if rc_h == 0:
                    have.add(alg)
        for alg in spec["needs"]:
            print("  %-4s %s" % ("ok" if alg in have else "MISSING", alg))
        providers = sorted({a.split(":")[0] for a in have
                            if a.split(":")[0].startswith(("nd", "damit"))})
        print("  providers loaded: %s" % ", ".join(providers))
        missing = [a for a in spec["needs"] if a not in have]
        if missing:
            print("  -> run `dam_chain.py setup`, and check the plugins are installed in profile '%s'"
                  % spec["profile"])
    if args.selftest and args.set == "damit":
        # DamIT has no self-test tools; damit_run:check runs LISFLOOD-FP on a tiny channel and imports ANUGA.
        logs = os.path.join(os.path.expanduser(args.log_dir), "selftest_%s_%s" % (args.set, _stamp()))
        # checks the engine the DamIT Runner is set to use, unless --lisflood names another
        lis = os.path.expanduser(args.lisflood or "") if getattr(args, "lisflood_given", True) else ""
        p = {}
        if os.path.isfile(lis) or lis.strip().lower() in DAMIT_ENGINE_WORDS:
            p["LISFLOOD_EXE"] = lis
        if qp.anuga_py:
            p["ANUGA_PYTHON"] = qp.anuga_py
        ok, res, err = qp.run("damit_run:check", p, os.path.join(logs, "damit_run_check.log"), timeout=1800)
        result = res.get("RESULT") or ""
        # the check finishes (exit 0) even when LISFLOOD-FP is missing; its lines say OK or PROBLEM
        ok = ok and bool(result) and not any(ln.startswith("PROBLEM") for ln in result.splitlines())
        if not args.dry_run:
            print("  %-4s %s  %s" % ("PASS" if ok else "FAIL", "damit_run:check", result or err))
        if not args.dry_run:
            print("  logs: %s" % logs)
    elif args.selftest:
        logs = os.path.join(os.path.expanduser(args.log_dir), "selftest_%s_%s" % (args.set, _stamp()))
        lis = os.path.expanduser(args.lisflood)
        # ND Screening takes the step-7 cell in feet (CELL_FT), DamSafety Screening in metres (CELL).
        cell = {"CELL_FT": 100} if args.set == "nd" else {"CELL": 30}
        scr = dict(cell, ENGINE=2, SIMH=2, REPORT=os.path.join(logs, "nddam_selftest.txt"))
        run = {"RUN_MODEL": "true", "THREADS": args.threads}
        if qp.anuga_py:          # the Runner's saved provider setting beats the environment
            run["ANUGA_PYTHON"] = qp.anuga_py
        if os.path.isfile(lis):                  # test the real engine too, not only the built-in one
            scr.update(ENGINE=0, EXE=lis)        # both sets take EXE (DamSafety Screening from 0.18.5)
            run["LISFLOOD_EXE"] = lis
        for alg, params in (("ndbreach:selftest", run), ("nddam:selftest", scr)):
            ok, res, err = qp.run(alg, params, os.path.join(logs, alg.replace(":", "_") + ".log"),
                                  timeout=1800)
            print("  %-4s %s  %s" % ("PASS" if ok else "FAIL", alg,
                                     res.get("RESULT") or res.get("SUMMARY") or err))
        if not args.dry_run:
            print("  logs: %s" % logs)


def cmd_open(args):
    spec = SETS[args.set]
    conda = conda_exe()
    prefix = env_prefix(conda, args.env)
    app = os.path.join(prefix, "QGIS.app", "Contents", "MacOS", "QGIS")
    exe = app if os.path.isfile(app) else "qgis"
    cmd = [conda, "run", "-n", args.env, "env", "NDBREACH_ANUGA_MESHER=gmsh", exe,
           "--profile", getattr(args, "profile", None) or spec["profile"]]
    print(" ".join(_q(c) for c in cmd))
    if not args.dry_run:
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        subprocess.Popen(cmd, env=env, start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def cmd_pack(args):
    """Build / refresh the offline data pack with the ND Data Updater plugin, into the data folder.
    The pack build (structures, roads, rail, 3DHP, ABI barriers, NLCD, counties ...) is a statewide, multi-
    gigabyte download; it has no headless processing algorithm, so this opens QGIS to the Updater,
    which creates the pack in the folder you point it at and tells the dam plugins to read it there."""
    folder = os.path.expanduser(args.data_folder) if args.data_folder else "~/ND_Suite_Data"
    bar = "=" * 72
    print(bar)
    print("Build the offline pack into:  %s" % folder)
    print(bar)
    print("QGIS is opening with the '%s' profile. In QGIS:" % (getattr(args, "profile", None) or SETS[args.set]["profile"]))
    print("  1. Plugins menu > ND Data Updater > 'Settings and status...'.")
    print("  2. Local data > 'Choose...' > %s  (the three dam plugins follow it)." % folder)
    print("  3. Keep 'Offline pack for the ND dam plugins (all layers)' and")
    print("     'Make the ND dam plugins read this pack' ticked; 3DHP on 'auto'.")
    print("  4. Click 'Save and Check All Now'. Statewide, several GB, an hour or more the")
    print("     first time; 'Rebuild Only Missing Layers' resumes an interrupted build.")
    print("  The pack lands at %s/ND_Dam_Suite_Pack/; 'Offline pack and data folder...'" % folder)
    print("  in the same menu shows it layer by layer. Every later run reads it offline.")
    print(bar)
    if getattr(args, "print_only", False):
        return
    cmd_open(args)


def cmd_seed(args):
    """dam.json per CSV row. Columns: dam_id (required), name, lat, lon, height_ft, storage_acft,
    dam_length_ft, dwr_structure_id, nid_id, existing_hazard_class. Existing dam.json is kept."""
    dams = os.path.expanduser(args.dams_folder)
    num = {"lat", "lon", "height_ft", "storage_acft", "dam_length_ft"}
    made = kept = 0
    if not os.path.isfile(os.path.expanduser(args.csv)):
        sys.exit("No CSV at %s. Make one with a header line, e.g.\n"
                 "  dam_id,name,lat,lon,height_ft,storage_acft,dwr_structure_id,nid_id\n"
                 "  DWR-2801,Swan Buffalo 12,46.984382,-97.390918,27.5,1615.344,2801,ND00199"
                 % os.path.expanduser(args.csv))
    with open(os.path.expanduser(args.csv), newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            did = (row.get("dam_id") or "").strip()
            if not did:
                continue
            folder = os.path.join(dams, did)
            path = os.path.join(folder, "dam.json")
            if os.path.exists(path):
                kept += 1
                continue
            fields = {"dam_id": did}
            for k, v in row.items():
                if k == "dam_id" or v is None or not str(v).strip():
                    continue
                k = k.strip()
                try:
                    fields[k] = float(v) if k in num else str(v).strip()
                except ValueError:
                    sys.exit("%s: %s is not a number: %r" % (did, k, v))
            if "lat" not in fields or "lon" not in fields:
                print("! %s: no lat/lon — skipped" % did)
                continue
            rec = {"format": "nd_dam_suite/dam_record", "format_version": 1, "fields": fields,
                   "sources": {"_seed": {"tool": "dam_chain.py seed", "when": _stamp()[:8],
                                         "note": "from %s" % os.path.basename(args.csv)}},
                   "status": []}
            if args.dry_run:
                print("  DRY  %s" % path)
                continue
            os.makedirs(folder, exist_ok=True)
            write_atomic(path, json.dumps(rec, indent=1) + "\n")
            made += 1
    print("dam.json written: %d, already there (kept): %d" % (made, kept))


def run_nd(args):
    dams = os.path.abspath(os.path.expanduser(args.dams_folder))
    ids = read_ids(args) or sorted(d for d in os.listdir(dams)
                                   if os.path.isfile(os.path.join(dams, d, "dam.json")))
    if not ids:
        sys.exit("No dams: give --ids / --ids-csv, or seed dam folders first.")
    qp = QP(args, "nd")
    logs = os.path.join(dams, "_chain_logs", _stamp())
    summary = os.path.join(dams, "Chain_Summary_ND.csv")
    rows, not_tried = [], 0
    flags = {"SCREEN": str(not args.no_screen).lower(), "BREACH": str(not args.no_breach).lower(),
             "CLASSIFY": str(not args.no_classify).lower()}
    _env = {"SCREEN_PARAMETERS": "DAMCHAIN_SCREEN_PARAM",
            "BREACH_PARAMETERS": "DAMCHAIN_BREACH_PARAM",
            "CLASSIFY_PARAMETERS": "DAMCHAIN_CLASSIFY_PARAM"}
    for k, items in (("SCREEN_PARAMETERS", args.screen_param), ("BREACH_PARAMETERS", args.breach_param),
                     ("CLASSIFY_PARAMETERS", args.classify_param)):
        kvv = kv(items, _env[k])
        if k == "BREACH_PARAMETERS" and qp.anuga_py and "ANUGA_PYTHON" not in (kvv or {}):
            kvv = dict(kvv or {}, ANUGA_PYTHON=qp.anuga_py)
        if kvv:
            flags[k] = json.dumps(kvv)
    for n, did in enumerate(ids, 1):
        folder = os.path.join(dams, did)
        state_path = os.path.join(folder, "_chain_nd", "state.json")
        t0 = time.time()
        print("[%d/%d] %s" % (n, len(ids), did), flush=True)
        if not os.path.isfile(os.path.join(folder, "dam.json")):
            rows.append([did, "no dam.json", "", "0", "", "seed it first (dam_chain.py seed)"])
            print("   no dam.json — skipped")
            continue
        if not args.redo and os.path.isfile(state_path):
            with open(state_path, encoding="utf-8") as fh:
                st = json.load(fh)
            if st.get("status") == "done":
                rows.append([did, "done (earlier run)", st.get("nd_class", ""), "0", st.get("log", ""), ""])
                print("   done earlier (class %s) — skipped; --redo to run again" % st.get("nd_class", "?"))
                continue
        status, nd_class, err, log = "done", "", "", ""
        if not args.no_getdata:
            gp = {"DAM_FOLDER": folder}
            if args.data_folder:
                gp["DATA_FOLDER"] = os.path.expanduser(args.data_folder)
            gp.update(kv(args.getdata_param, "DAMCHAIN_GETDATA_PARAM"))
            if getattr(args, "hi_res", False) and "DEM_CELL_M" not in gp:
                gp["DEM_CELL_M"] = "1"
            log = os.path.join(logs, "%s_1_getdamdata.log" % did)
            ok, _r, err = qp.run("ndhazard:getdamdata", gp, log, timeout=args.timeout_min * 60,
                                  label="get data for %s" % did)
            print("   get data: %s" % ("ok" if ok else "FAILED " + err))
            if not ok:
                status = "failed: get data"
                if getattr(args, "triage", False):
                    triage_failure("get data (%s)" % did, err, log, logs)
        if status == "done":
            cp = dict(flags, DAM_FOLDER=folder)
            cp.update(parse_kv(args.param))
            log = os.path.join(logs, "%s_2_suitechain.log" % did)
            ok, res, err = qp.run("ndhazard:suitechain", cp, log, timeout=args.timeout_min * 60,
                                   label="screening/runner/hazard for %s" % did)
            nd_class = str(res.get("ND_CLASS") or "")
            print("   chain: %s" % (("ok, ND class %s" % (nd_class or "?")) if ok else "FAILED " + err))
            if not ok:
                status = "failed: chain"
                if getattr(args, "triage", False):
                    triage_failure("chain (%s)" % did, err, log, logs)
        mins = "%.1f" % ((time.time() - t0) / 60)
        rows.append([did, status, nd_class, mins, log, err])
        if not args.dry_run:
            os.makedirs(os.path.dirname(state_path), exist_ok=True)
            write_atomic(state_path, json.dumps({"status": "done" if status == "done" else "failed",
                                                 "nd_class": nd_class, "log": log, "error": err,
                                                 "when": _stamp()}, indent=1))
            _write_summary(summary, rows)
        if status != "done" and args.stop_on_error:
            not_tried = len(ids) - n
            break
    if args.dry_run:
        return
    print("\nSummary: %s" % summary)
    # v1.5.2: a failed dam has to reach the shell. This returned None whatever happened, so
    # `dam_chain.py run --set nd` exited 0 on a chain that failed every dam, and a script that
    # tested $? was told the run was fine -- run_lisflood_44.py and run_county.py both reported
    # "ok" for dams that had failed, and now read state.json to work around it. run_dwr has
    # always exited 1 on failure; this makes the two sets agree.
    bad = [r for r in rows if not r[1].startswith("done")]
    if bad:
        print("FAILED %d of %d dam(s): %s%s" % (
            len(bad), len(rows), ", ".join("%s [%s]" % (r[0], r[1]) for r in bad[:6]),
            ", ..." if len(bad) > 6 else ""))
        if not_tried:
            print("stopped on the first failure; %d dam(s) were not attempted" % not_tried)
    sys.exit(1 if bad else 0)


def _write_summary(path, rows):
    """One row per dam: this run's rows replace earlier rows of the same dam, others are kept."""
    import io
    head = ["dam_id", "status", "nd_class", "minutes", "log", "error"]
    merged = {}
    if os.path.isfile(path):
        with open(path, newline="", encoding="utf-8") as fh:
            for r in csv.reader(fh):
                if r and r[0] != "dam_id":
                    merged[r[0]] = r
    for r in rows:
        merged[r[0]] = r
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head)
    w.writerows(merged[k] for k in sorted(merged))
    write_atomic(path, buf.getvalue())


def run_dwr(args):
    if not args.dams:
        sys.exit("--set dwr needs --dams (a points layer: .gpkg, .shp, .geojson, or a 'path|layername=x')")
    p = {"DAMS": os.path.expanduser(args.dams), "OUT_FOLDER": os.path.expanduser(args.out or ""),
         "HEC_MODE": DWR_HEC[args.hec], "STOP_AFTER": DWR_STOP[args.stop_after],
         "RUNNER_MODELS": 1 if args.anuga else 0, "SCREENING": str(not args.no_screen).lower(),
         "KEEP_GOING": str(not args.stop_on_error).lower(), "SKIP_DONE": str(not args.redo).lower(),
         "CHECK_ONLY": str(args.check_only).lower()}
    if not p["OUT_FOLDER"]:
        sys.exit("--set dwr needs --out (the dams folder the chain writes into)")
    for key, val in (("DAM_ID_FIELD", args.id_field), ("DAM_IDS", args.ids),
                     ("IDS_CSV", args.ids_csv), ("DEM", args.dem), ("SCREEN_WORK", args.screen_work),
                     ("SETTINGS_FILE", args.settings_file), ("OVERRIDES_CSV", args.overrides_csv)):
        if val:
            p[key] = os.path.expanduser(val) if key not in ("DAM_IDS", "DAM_ID_FIELD") else val
    p.update(parse_kv(args.param))
    # Per-tool settings (e.g. the Runner's DEM units) reach chainbatch only through the
    # settings file or an overrides CSV; write the overrides CSV for the listed dams.
    runner_kv = runner_settings(args)
    if runner_kv and not args.dry_run:
        runner_kv = check_runner_params(QP(args, "dwr"), RUNNER_ALG["dwr"], runner_kv)
    tool_kv = {"ndbreach.batch.%s" % k: v for k, v in runner_kv.items()}
    tool_kv.update({"ndhazard.classify.%s" % k: v for k, v in parse_kv(args.classify_param).items()})
    if args.dem_units:
        tool_kv["ndbreach.batch.DEM_Z"] = DEM_UNITS[args.dem_units]
    if args.anuga and "ndbreach.batch.ANUGA_PYTHON" not in tool_kv:
        py = QP(args, "dwr").anuga_py if not args.dry_run else ""
        if py:
            tool_kv["ndbreach.batch.ANUGA_PYTHON"] = py
    logs = os.path.join(p["OUT_FOLDER"], "_chain_logs")
    if tool_kv:
        ids = read_ids(args)
        if not ids:
            sys.exit("--dem-units / --runner-param / --classify-param need the dams named (--ids or --ids-csv)")
        if args.overrides_csv:
            sys.exit("give either --overrides-csv or --dem-units/--runner-param/--classify-param, not both")
        ov = os.path.join(logs, "overrides_%s.csv" % _stamp())
        cols = sorted(tool_kv)
        lines = [",".join(["dam_id"] + cols)] + [",".join([i] + [str(tool_kv[c]) for c in cols]) for i in ids]
        if not args.dry_run:
            os.makedirs(logs, exist_ok=True)
            write_atomic(ov, "\n".join(lines) + "\n")
        p["OVERRIDES_CSV"] = ov
    qp = QP(args, "dwr")
    log = os.path.join(logs, "chainbatch_%s.log" % _stamp())
    ok, res, err = qp.run("ndbreach:chainbatch", p, log, label="DamSafety chain")
    if args.dry_run:
        return
    counts = str(res.get("COUNTS") or "")
    m = re.search(r"(\d+)\s+failed", counts)
    # "preflight: 0 error(s)" is a clean preflight: count the errors, don't look for the word
    errs = re.search(r"(\d+)\s+error", counts)
    if ok and (m and int(m.group(1)) > 0 or (errs and int(errs.group(1)) > 0)
               or ("error" in counts and not errs)):
        ok = False                       # the chain finished, but some dams (or the preflight) failed
    print("%s  %s" % ("OK" if ok else "FAILED", counts or err))
    print("log: %s" % log)
    if res.get("SUMMARY"):
        print("summary: %s" % res["SUMMARY"])
    if ok and not args.check_only:
        print("Read the results into Heim (then ask about them):  heim runs add %s" % _paste(p["OUT_FOLDER"]))
    if not ok and getattr(args, "triage", False):
        triage_failure("DamSafety chain", err or counts, log, os.path.dirname(log))
    sys.exit(0 if ok else 1)


def runner_settings(args):
    """--runner-param KEY=VALUE plus the named options (--cell, --solver, --manning), which win."""
    kv = parse_kv(getattr(args, "runner_param", None))
    if getattr(args, "cell", None) is not None:
        kv["CELL"] = _num_text(args.cell)
    if getattr(args, "manning", None) is not None:
        kv["MANNING"] = _num_text(args.manning)
    if getattr(args, "solver", ""):
        kv["SOLVER"] = args.solver
    return kv


def _num_text(x):
    return ("%.6f" % x).rstrip("0").rstrip(".") if isinstance(x, float) else str(x)


def tool_params(qp, alg):
    """{name: definition} of a Processing tool, from `qgis_process --json help` (QGIS 3.22+).
    None when it cannot be read (an older QGIS, or the tool is not installed)."""
    rc, out = qp.plain("--json", "help", alg)
    if rc != 0:
        return None
    m = re.search(r"^\{", out or "", re.M)          # warnings may come first
    if not m:
        return None
    try:
        return json.loads(out[m.start():]).get("parameters") or None
    except ValueError:
        try:                                          # anything after the JSON block
            return json.JSONDecoder().raw_decode(out[m.start():])[0].get("parameters") or None
        except ValueError:
            return None


def enum_value(name, value, options):
    """An enum option given by its number or by its text ('fv2' -> the 'FV2 ...' option's number).
    Returns (number text, None) or (None, the reason)."""
    opts = {str(k): str(v) for k, v in (options or {}).items()}
    v = str(value).strip()
    if v in opts:
        return v, None
    low = v.lower()
    exact = [k for k, t in opts.items() if t.lower() == low]
    if len(exact) == 1:
        return exact[0], None
    # the start of an option's text ('sunny' -> 'Sunny day: ...'), then a whole word anywhere in it
    # ('fv2' -> 'FV2 (finite volume)'); text that fits more than one option is refused, never guessed
    # A value with a digit (fv2, dg2) is a code: only the start of an option counts, so 'dg2' is not
    # read as the 'MWDG2 (... DG2 ...)' option the Runner offers instead of DG2.
    anywhere = [] if re.search(r"\d", low) and not re.search(r"\s", low) else [k for k, t in opts.items()
                                                  if re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(low),
                                                               t.lower())]
    for hits in ([k for k, t in opts.items() if re.match(r"%s(?![a-z0-9])" % re.escape(low), t.lower())],
                 anywhere):
        if len(hits) == 1:
            return hits[0], None
        if len(hits) > 1:
            break
    return None, "%s=%s is not one of its options: %s" % (
        name, value, "; ".join("%s = %s" % (k, t) for k, t in sorted(opts.items(), key=lambda x: int(x[0]))))


def check_runner_params(qp, alg, kv):
    """v1.6.0: every KEY must be a real parameter of the Runner tool, and an enum's text is turned
    into its number. A wrong name is refused here, before anything runs: the tool itself would
    ignore it and the run would quietly use the default. Exits with the reasons."""
    defs = tool_params(qp, alg)
    if defs is None:
        sys.exit("cannot read the options of %s (qgis_process --json help %s failed): is the set "
                 "installed and `dam_chain.py setup` done? Nothing was run." % (alg, alg))
    out, bad = {}, []
    for k, v in kv.items():
        d = defs.get(k)
        if d is None:
            near = [n for n in defs if k.lower() in n.lower() or n.lower() in k.lower()]
            bad.append("%s is not an option of %s%s" % (k, alg, (" (did you mean %s?)" % ", ".join(sorted(near)[:4]))
                                                       if near else ""))
            continue
        opts = d.get("available_options")
        if opts:
            n, why = enum_value(k, v, opts)
            if why:
                bad.append(why)
                continue
            out[k] = n
        else:
            out[k] = v
    if bad:
        sys.exit("Not run:\n  " + "\n  ".join(bad))
    return out


def layer_ids(path, field=""):
    """The dam ids in a dams layer, stdlib only: a GeoPackage (first feature table, or
    'file.gpkg|layername=x') or a CSV. Returns (field, set of ids), or (None, None) when the
    format cannot be read here (the Runner still reads it)."""
    src, _, rest = path.partition("|")
    key, _, layer = rest.partition("=")
    if rest and key.strip().lower() != "layername":
        return None, None              # e.g. |layerid=1: OGR's order is not read here; the Runner reads it
    src = os.path.expanduser(src)
    ext = os.path.splitext(src)[1].lower()
    try:
        if ext == ".gpkg":
            import sqlite3
            con = sqlite3.connect("file:%s?mode=ro&immutable=1" % src.replace("?", "%3f"), uri=True)
            try:
                tables = [r[0] for r in con.execute(
                    "SELECT table_name FROM gpkg_contents WHERE data_type = 'features'")]
                if layer:
                    table = next((t for t in tables if t.lower() == layer.strip().lower()), "")
                else:
                    table = tables[0] if len(tables) == 1 else ""      # several layers: name one
                if not table:
                    return None, None
                cols = [r[1] for r in con.execute('PRAGMA table_info("%s")' % table.replace('"', '""'))]
                col = _id_field(cols, field)
                if not col:
                    return None, None
                vals = {str(r[0]).strip() for r in con.execute('SELECT "%s" FROM "%s"' % (
                    col.replace('"', '""'), table.replace('"', '""'))) if r[0] is not None}
                return col, vals
            finally:
                con.close()
        if ext == ".csv":
            with open(src, newline="", encoding="utf-8-sig") as fh:
                rows = list(csv.DictReader(fh))
            col = _id_field(list(rows[0].keys()) if rows else [], field)
            if not col:
                return None, None
            return col, {(r.get(col) or "").strip() for r in rows if (r.get(col) or "").strip()}
    except Exception:        # noqa: BLE001 - an unreadable layer is reported, not fatal here
        return None, None
    return None, None


# The DamIT Runner's own id-field names, in its order (damit_runner/core/data_conventions.py
# FIELD_SYNONYMS["F_ID"]), matched the way it matches them (letters and digits only, any case), so
# the ids checked here are the ids the Runner reads. run_damit passes the field it found as F_ID.
ID_FIELD_SYNONYMS = ("nationalid", "nidid", "nid_id", "damid", "dam_id", "ndid", "structureid", "id",
                     "damnumber", "damno", "swcid", "nidfedid")


def _norm_field(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def _id_field(cols, field):
    norm = {}
    for c in cols:
        norm.setdefault(_norm_field(c), c)
    if field:
        for c in cols:
            if c.lower() == str(field).lower():
                return c
        return norm.get(_norm_field(field))
    for s in ID_FIELD_SYNONYMS:
        if _norm_field(s) in norm:
            return norm[_norm_field(s)]
    for s in ID_FIELD_SYNONYMS:                    # a name that contains one (e.g. 'NIDID_2024')
        ns = _norm_field(s)
        if len(ns) >= 5:
            cand = [c for k, c in norm.items() if ns in k]
            if cand:
                return sorted(cand, key=len)[0]
    return None


def damit_preflight(args, ids):
    """v1.6.0: what would make a DamIT batch fail or run the wrong dams, checked in a second.
    Returns a list of problems (empty = go)."""
    bad = []
    dams = os.path.expanduser((args.dams or "").partition("|")[0])
    if not args.dams:
        bad.append("--dams is missing (the dams points layer)")
    elif not os.path.exists(dams):
        bad.append("the dams layer is not there: %s" % dams)
    if not args.out:
        bad.append("--out is missing (the folder the runs are written to)")
    else:
        parent = os.path.dirname(os.path.abspath(os.path.expanduser(args.out))) or "."
        if not os.path.isdir(parent):
            bad.append("the folder above --out does not exist: %s" % parent)
    if not args.dem:
        bad.append("--dem is missing (DEM or VRT covering every dam; DamIT batch needs one)")
    elif not os.path.exists(os.path.expanduser(args.dem)):
        bad.append("the DEM is not there: %s" % os.path.expanduser(args.dem))
    args._id_col = None
    if args.dams and os.path.exists(dams):
        col, have = layer_ids(args.dams, args.id_field)
        args._id_col = col
        if have is None:
            if ids:
                print("  note: cannot read the dam ids of %s here; the Runner will match them" % args.dams)
        else:
            missing = [i for i in ids if i not in have]
            if missing:
                low = {h.lower(): h for h in have}
                bad.append("not in the dams layer (field %s): %s" % (col, ", ".join(
                    i + (" (did you mean %s?)" % low[i.lower()] if i.lower() in low else "") for i in missing)))
    return bad


def run_damit(args):
    """v1.6.0: DamIT Runner breach runs for a dams layer (damit_run:batch), one folder per dam
    under --out. Classification is not part of it: DamIT Hazard has no batch classifier yet."""
    ids = read_ids(args)
    bad = damit_preflight(args, ids)
    if bad:
        # v1.6.1: a wrong path is said before anything looks for conda or QGIS
        print("preflight: %d error(s)" % len(bad))
        for b in bad:
            print("  ERROR  " + b)
        sys.exit(1)
    qp = QP(args, "damit")
    # --param goes through the same name check as --runner-param here: the DamIT Runner is the one tool
    runner_kv = dict(parse_kv(args.param), **runner_settings(args))
    if not bad and not args.dry_run:
        runner_kv = check_runner_params(qp, RUNNER_ALG["damit"], runner_kv)
    elif runner_kv and args.dry_run:
        print("  note: --dry-run does not check option names or turn option text into numbers")
    print("preflight: %d error(s)" % len(bad))
    for b in bad:
        print("  ERROR  " + b)
    if bad:
        sys.exit(1)
    out = os.path.abspath(os.path.expanduser(args.out))
    p = {"DAMS": os.path.expanduser(args.dams), "DEM": os.path.expanduser(args.dem), "DAMS_FOLDER": out,
         "SKIP_DONE": str(not args.redo).lower(), "CLASSIFY": "false", "THREADS": args.threads,
         "WORKERS": max(1, args.workers)}
    if args.dem_units:
        p["DEM_Z"] = DEM_UNITS[args.dem_units]
    if args.id_field or getattr(args, "_id_col", None):
        p["F_ID"] = getattr(args, "_id_col", None) or args.id_field   # the field the ids were checked in
    if ids:
        p["ONLY_IDS"] = ",".join(ids)
        if args.workers > 1:
            print("  note: with --ids the Runner runs one dam after another (ONLY_IDS uses one worker)")
    # Only a --lisflood you typed is passed on; otherwise the DamIT Runner uses its own setting (and
    # finds ~/dam-suite/bin/lisflood itself when nothing is set), so an engine chosen in QGIS stays chosen.
    lis = os.path.expanduser(args.lisflood or "") if getattr(args, "lisflood_given", True) else ""
    if lis:
        if os.path.isfile(lis) or lis.strip().lower() in DAMIT_ENGINE_WORDS:
            p["LISFLOOD_EXE"] = lis      # a binary, or the DamIT Runner's own engines by name
        else:
            bad.append("--lisflood %s is not a file and not one of the Runner's engines (%s)"
                       % (lis, "builtin, gpu, gpu-sgc"))
            print("  ERROR  " + bad[-1])
            sys.exit(1)
    if args.anuga:
        p["TIER"] = 1
        if qp.anuga_py:
            p["ANUGA_PYTHON"] = qp.anuga_py
    p.update(runner_kv)
    if args.check_only:
        print("OK  checks passed; nothing was run (--check-only)")
        return
    if not args.dry_run and os.path.isfile(qp.qp):
        qp.env.setdefault("NDBREACH_QGIS_PROCESS", qp.qp)     # the batch's worker processes start qgis_process
    logs = os.path.join(out, "_chain_logs")
    log = os.path.join(logs, "damit_batch_%s.log" % _stamp())
    ok, res, err = qp.run(RUNNER_ALG["damit"], p, log, label="DamIT batch")
    if args.dry_run:
        return
    counts = str(res.get("COUNTS") or "")
    m = re.search(r"(\d+)\s+failed", counts)
    if ok and m and int(m.group(1)) > 0:
        ok = False                     # qgis_process exits 0 when dams fail; the counts say so
    if ok and not counts:
        ok, err = False, err or "the Runner reported no counts; see the log"
    done = sum(int(x) for x in re.findall(r"(\d+)\s+(?:run|failed|skipped|with no breach|flagged)\b", counts))
    want = len(set(ids))
    rows = []
    try:                              # distinct ids in the Runner's summary, when it wrote one
        with open(res.get("SUMMARY") or "", newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
        seen = {(r.get("Dam") or "").strip() for r in rows}
        done = len(set(ids) & seen) if seen else done
    except (OSError, ValueError):
        pass
    if ok and ids and done < want:
        # ONLY_IDS that match no dam are skipped by the Runner without a word ("0 run, 0 failed ...")
        where = p.get("F_ID") or "(its own choice)"
        ok, err = False, ("none of --ids %s was found by the Runner in field %s" % (",".join(ids), where)
                          if done == 0 else "the Runner found only %d of the %d --ids (%s) in field %s; see %s"
                          % (done, want, ",".join(ids), where, "the summary"))
        err, counts = "%s (%s)" % (err, counts), ""
    print("%s  %s" % ("OK" if ok else "FAILED", counts or err))
    print("log: %s" % log)
    if res.get("SUMMARY"):
        print("summary: %s" % res["SUMMARY"])
    print_results(rows, ids, out, ok)
    if not ok and getattr(args, "triage", False):
        triage_failure("DamIT batch", err or counts, log, os.path.dirname(log))
    sys.exit(0 if ok else 1)


def print_results(rows, ids, out, ok=True, most=20):
    """v1.6.1: where each dam's results are, and the one line that reads them into Heim."""
    want = set(ids)
    mine = [r for r in rows if not want or (r.get("Dam") or "").strip() in want]
    if mine:
        print("results:")
        for r in mine[:most]:
            print("  %-14s %-10s %s" % ((r.get("Dam") or "").strip(), (r.get("Status") or "").strip(),
                                        (r.get("Folder") or "").strip()))
        if len(mine) > most:
            print("  ... and %d more (see the summary)" % (len(mine) - most))
    # no summary rows: offer the folder only when the run itself said OK (a failed run's folder may be empty)
    if any((r.get("Status") or "").strip() == "done" for r in mine) or (ok and not rows and os.path.isdir(out)):
        print("Read the results into Heim (then ask about them):  heim runs add %s" % _paste(out))


def default_lisflood():
    """The suite's LISFLOOD-FP: install-all puts it in ~/dam-suite/bin, the older Mac installer in
    ~/nd-dam-suite/bin. The newer one first, so an old build left behind is not the one used."""
    for p in ("~/dam-suite/bin/lisflood", "~/nd-dam-suite/bin/lisflood"):
        if os.path.isfile(os.path.expanduser(p)):
            return p
    return "~/dam-suite/bin/lisflood"


def _stamp():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _wrapper(path, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("#!/bin/sh\n# written by dam_chain.py crest; safe to delete (it is rewritten)\n")
        fh.write("\n".join(lines) + "\n")
    os.chmod(path, 0o755)


def crest_env(args, set_name):
    """Wrapper scripts + environment that point the Crest desk at one plugin set.
    Crest calls `qgis_process` (QGIS_PROCESS) and the Runner's ndbreach_cli.py (CREST_NDBREACH_CLI,
    run with CREST_PYTHON); both wrappers run inside the conda env with that set's batch profile."""
    spec = SETS[set_name]
    qp = QP(args, set_name)
    base = qp.base
    real = os.path.realpath(os.path.join(base, "profiles", "default"))
    if not os.path.isdir(real):
        sys.exit("No batch profile for '%s' at %s: run `dam_chain.py setup` first." % (set_name, base))
    cli = os.path.join(real, "python", "plugins", spec["runner"], "scripts", "ndbreach_cli.py")
    if not os.path.isfile(cli):
        sys.exit("%s not found: is the %s set installed in profile '%s'?" % (cli, set_name, spec["profile"]))
    exports = ["export QGIS_CUSTOM_CONFIG_PATH=%s" % _q(base), "export QT_QPA_PLATFORM=offscreen",
               "export NDBREACH_ANUGA_MESHER=gmsh", "export OMP_NUM_THREADS=%d" % args.threads,
               "unset PYTHONPATH"]
    if qp.env.get("NDBREACH_LISFLOOD"):
        exports.append("export NDBREACH_LISFLOOD=%s" % _q(qp.env["NDBREACH_LISFLOOD"]))
    bindir = os.path.join(base, "bin")
    run = "exec %s run --no-capture-output -n %s" % (_q(qp.conda), _q(qp.envname))
    _wrapper(os.path.join(bindir, "qgis_process"), exports + ['%s %s "$@"' % (run, _q(qp.qp))])
    _wrapper(os.path.join(bindir, "python3"), exports + ['%s python "$@"' % run])
    work = os.path.expanduser(args.work or os.path.join("~/CrestDams", set_name))
    os.makedirs(work, exist_ok=True)
    env = {"QGIS_PROCESS": os.path.join(bindir, "qgis_process"),
           "CREST_PYTHON": os.path.join(bindir, "python3"),
           "CREST_NDBREACH_CLI": cli,
           "CREST_WORK": work,
           "CREST_WORK_ROOTS": os.pathsep.join([os.path.expanduser("~/CrestDams"), work])}
    if args.data_folder:
        env["NDSUITE_DATA"] = os.path.expanduser(args.data_folder)
    return env


def cmd_crest(args):
    env = crest_env(args, args.set)
    for k in sorted(env):
        print("export %s=%s" % (k, _q(env[k])))
    if args.print_env:
        return
    crest = os.path.expanduser(args.crest_dir)
    run_py = os.path.join(crest, "run.py")
    if not os.path.isfile(run_py):
        sys.exit("Crest desk not found at %s (run.py). Install it with install_all.zsh or pass --crest-dir." % crest)
    py = args.crest_python
    if not py:
        try:
            py = os.path.join(env_prefix(conda_exe(), "ndcrest"), "bin", "python")
        except SystemExit:
            py = sys.executable              # no ndcrest env: the desk opens in the browser instead
    full = dict(os.environ)
    full.pop("PYTHONPATH", None)
    full.update(env)
    print("Crest desk -> %s plugins (profile '%s'), work folder %s. Leave this Terminal open."
          % ("ND" if args.set == "nd" else "DamSafety", SETS[args.set]["profile"], env["CREST_WORK"]))
    if args.dry_run:
        print("  DRY  %s %s" % (_q(py), _q(run_py)))
        return
    sys.exit(subprocess.call([py, run_py], cwd=crest, env=full))


def vor_passthrough(argv):
    """`damchain vor ...` (or the older `damchain research ...`) -> the vor tool, with its own Python (ndvor env)."""
    tool = os.path.expanduser(os.environ.get("VOR_TOOL", "~/local-ai/vor/vor.py"))
    py = os.path.expanduser(os.environ.get("VOR_PY", "") or "~/local-ai/vor/python")
    if not os.path.isfile(tool):
        sys.exit("vor is not installed. Run: zsh setup-vor.zsh (from the vor folder)")
    if not os.path.exists(py):
        py = sys.executable
    os.execv(py, [py, tool] + argv)


def audit_passthrough(argv):
    """`damchain audit ...` -> repo_audit.py next to this file (or in ~/local-ai)."""
    here = os.path.dirname(os.path.abspath(__file__))
    for tool in (os.path.join(here, "repo_audit.py"), os.path.expanduser("~/local-ai/repo_audit.py")):
        if os.path.isfile(tool):
            os.execv(sys.executable, [sys.executable, tool] + argv)
    sys.exit("repo_audit.py is not installed next to dam_chain.py; rerun setup-local-heim.sh")


def main():
    # v1.5.3: the literature assistant is `vor`; `research` stays as an alias so anything
    # written before the rename keeps working.
    if len(sys.argv) > 1 and sys.argv[1] in ("vor", "research"):
        vor_passthrough(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "audit":
        audit_passthrough(sys.argv[2:])
    ap = argparse.ArgumentParser(prog="damchain", description="Run the ND, DamSafety and DamIT dam plugins headless. "
                                             "`vor ...` runs the literature assistant (`research` is an alias); "
                                             "`audit ...` the local repo audit (audit --help).")
    ap.add_argument("--env", default="ndqgis", help="conda env with QGIS (default ndqgis)")
    ap.add_argument("--qgis-process", default="", help="path to qgis_process (default: found in the env)")
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--lisflood", default=None,
                    help="LISFLOOD-FP binary (nd/dwr sets: default ~/dam-suite/bin/lisflood; damit set: "
                         "passed only when given, and may be builtin, gpu or gpu-sgc)")
    ap.add_argument("--dry-run", action="store_true", help="print the commands, run nothing")
    ap.add_argument("--quiet", action="store_true", help="don't stream each step's progress lines to the terminal (the full log is still written)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("setup")
    s.add_argument("--nd-profile", default="")
    s.add_argument("--dwr-profile", default="")
    s.add_argument("--damit-profile", default="")

    s = sub.add_parser("plugins")
    s.add_argument("--set", choices=SETS, required=True)
    s.add_argument("--selftest", action="store_true")
    s.add_argument("--log-dir", default="~/local-ai/reports")

    s = sub.add_parser("open")
    s.add_argument("--set", choices=SETS, required=True)
    s.add_argument("--profile", default="")

    s = sub.add_parser("pack", help="build/refresh the offline data pack into the data folder (opens the Updater)")
    s.add_argument("--set", choices=SETS, default="nd")
    s.add_argument("--data-folder", default="", help="where the pack is built (default ~/ND_Suite_Data)")
    s.add_argument("--profile", default="")
    s.add_argument("--print-only", action="store_true", help="print the steps, do not open QGIS")

    s = sub.add_parser("crest", help="open the Crest desk wired to one plugin set")
    s.add_argument("--set", choices=SETS, required=True)
    s.add_argument("--work", default="", help="Crest work folder (default ~/CrestDams/<set>)")
    s.add_argument("--data-folder", default="", help="ND offline pack / suite data folder (NDSUITE_DATA)")
    s.add_argument("--crest-dir", default=CREST_DIR, help="the crest-desktop folder (default ~/local-ai/crest-desktop)")
    s.add_argument("--crest-python", default="", help="Python for the desk (default: the ndcrest env)")
    s.add_argument("--print-env", action="store_true", help="write the wrappers, print the exports, do not open")

    s = sub.add_parser("seed")
    s.add_argument("--dams-folder", required=True)
    s.add_argument("--csv", required=True)

    s = sub.add_parser("run")
    s.add_argument("--set", choices=SETS, required=True)
    s.add_argument("--ids", default="", help="comma separated dam ids")
    s.add_argument("--ids-csv", default="", help="CSV with a dam_id column")
    s.add_argument("--no-screen", action="store_true")
    s.add_argument("--redo", action="store_true", help="run dams again that finished before")
    s.add_argument("--stop-on-error", action="store_true")
    s.add_argument("--param", action="append", help="extra KEY=VALUE for the chain algorithm")
    s.add_argument("--triage", action="store_true",
                   help="on a failed step, send the log tail to the local Ollama model and write "
                        "an advisory TRIAGE.txt next to the run log")
    s.add_argument("--heim-model", default="", help="Ollama model for --triage (default: $HEIM_MODEL or 'heim')")
    g = s.add_argument_group("nd set (ndhazard:suitechain per dam folder)")
    g.add_argument("--dams-folder", default="", help="folder of <dam_id>/dam.json folders")
    g.add_argument("--data-folder", default="", help="suite data folder / offline pack for Get data")
    g.add_argument("--no-getdata", action="store_true")
    g.add_argument("--hi-res", action="store_true",
                   help="download a 1 m 3DEP DEM (DEM_CELL_M=1) unless --getdata-param sets it; "
                        "pair with DEM_MI to bound the download")
    g.add_argument("--no-breach", action="store_true")
    g.add_argument("--no-classify", action="store_true")
    g.add_argument("--getdata-param", action="append",
                   help="KEY=VALUE for ndhazard:getdamdata, e.g. DEM_CELL_M=5, DEM_MI=10, OVERWRITE=true")
    g.add_argument("--screen-param", action="append", help="KEY=VALUE for nddam:runchain")
    g.add_argument("--breach-param", action="append", help="KEY=VALUE for ndbreach:rundam")
    g.add_argument("--classify-param", action="append", help="KEY=VALUE for ndhazard:classify")
    g.add_argument("--timeout-min", type=int, default=480)
    g = s.add_argument_group("dwr and damit sets (ndbreach:chainbatch / damit_run:batch)")
    g.add_argument("--dams", default="", help="dams points layer")
    g.add_argument("--id-field", default="", help="dam id field of the layer")
    g.add_argument("--out", default="", help="output folder, one folder per dam")
    g.add_argument("--dem", default="", help="DEM or VRT covering every dam")
    g.add_argument("--cell", type=float, default=None, help="model cell size, metres (the Runner's CELL)")
    g.add_argument("--solver", choices=SOLVER_WORDS, default="", help="LISFLOOD-FP solver (the Runner's SOLVER)")
    g.add_argument("--manning", type=float, default=None, help="Manning's n (the Runner's MANNING)")
    g.add_argument("--workers", type=int, default=1, help="damit: dams run side by side (WORKERS)")
    g.add_argument("--screen-work", default="", help="Screening work folder (statewide run + data package)")
    g.add_argument("--hec", choices=DWR_HEC, default="skip",
                   help="HEC-RAS 2D stage (default skip: it cannot run on a Mac)")
    g.add_argument("--anuga", action="store_true", help="LISFLOOD-FP then ANUGA")
    g.add_argument("--stop-after", choices=DWR_STOP, default="end")
    g.add_argument("--settings-file", default="")
    g.add_argument("--overrides-csv", default="")
    g.add_argument("--check-only", action="store_true", help="preflight only (damit: the checks, nothing run)")
    g.add_argument("--dem-units", choices=DEM_UNITS, default="",
                   help="the Runner's DEM elevation units (needed when the DEM records none, e.g. a VRT)")
    g.add_argument("--runner-param", action="append",
                   help="KEY=VALUE for the Runner (ndbreach:batch / damit_run:batch); names are checked")

    args = ap.parse_args()
    # v1.6.0: remember whether --lisflood was typed (the DamIT set then passes it on; otherwise the
    # DamIT Runner's own engine setting is used). The ND and DamSafety sets keep the suite default.
    args.lisflood_given = args.lisflood is not None
    if args.lisflood is None:
        args.lisflood = default_lisflood()
    if getattr(args, "heim_model", ""):
        globals()["HEIM_MODEL"] = args.heim_model
    if args.cmd == "setup":
        cmd_setup(args)
    elif args.cmd == "plugins":
        cmd_plugins(args)
    elif args.cmd == "open":
        cmd_open(args)
    elif args.cmd == "pack":
        cmd_pack(args)
    elif args.cmd == "seed":
        cmd_seed(args)
    elif args.cmd == "crest":
        cmd_crest(args)
    elif args.set == "nd":
        if not args.dams_folder:
            sys.exit("--set nd needs --dams-folder")
        run_nd(args)
    elif args.set == "damit":
        run_damit(args)
    else:
        run_dwr(args)


if __name__ == "__main__":
    main()
SCRIPT_EOF_CHAIN

  cat > "$LOCAL_AI/repo_audit.py" << 'SCRIPT_EOF_REPOAUDIT'
#!/usr/bin/env python3
# repo_audit.py v1.0 — one local audit report for a dam-suite repo (DWR_Plugins, nd_hazard, crest,
# damit). Standard library only; runs offline in a few minutes. Used by `damchain audit`.
#
#   repo_audit.py --repo ~/src/DWR_Plugins                       # checks 1-4
#   repo_audit.py --repo ~/src/DWR_Plugins --zips ~/dam-suites-mac-2026-11-10/plugins/dwr
#   repo_audit.py --repo ~/src/DWR_Plugins --heim                # + Heim reviews the diff vs main
#   repo_audit.py --golden-record --results ~/DamSafety/Dams --ids DWR-2801,DWR-2865,DWR-4031
#   repo_audit.py --golden        --results ~/DamSafety/Dams     # compare with that baseline
#
# Checks (each finding has a severity: HIGH fails the run, MED/LOW/INFO are listed):
#   1. release   the repo's own fast gate (tools/ci_checks.py, when the repo has one), then what it
#                does not cover: every plugin folder named in every release tool / installer list
#                that names most of them (the bug where DamSafety_Core was left out of the release
#                zips), and with --zips the built zips themselves (one top folder, version in the
#                file name = metadata.txt, no .pyc, every plugin present)
#   2. security  bandit + ruff when they are installed (never installed by this script), plus
#                built-in patterns: download-then-run in shell scripts, pickle/marshal loads,
#                eval/exec, shell=True / os.system, yaml.load without SafeLoader, tar extractall
#                without filter, TLS verification turned off, plain ftp://, hard-coded secrets,
#                downloads saved with no checksum anywhere in the file
#   3. network   every host the code names, with the files (an allowlist for IT; with
#                --allow-hosts FILE, hosts not on the list are MED)
#   4. heim      (--heim) the local model reviews the changed lines vs --base; TRIAGE ONLY: a
#                finding is real only when a failing test shows it
#   5. golden    (--golden-record / --golden) Runner results of dams you trust vs a later run:
#                peak breach cfs, flooded acres, max depth, max velocity, storage at failure,
#                latest arrival, LISFLOOD-FP volume error. Run the dams first, e.g.
#                damchain run --set dwr ... --out ~/DamSafety/Dams --ids 2801,2865,4031
#
# Report: ~/local-ai/reports/audit_<repo>_<time>.md and .json. Exit status 1 when anything is HIGH.
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time, urllib.request, zipfile
from datetime import datetime

REPORTS = os.path.expanduser(os.environ.get("DAMAUDIT_REPORTS", "~/local-ai/reports"))
GOLDEN_DIR = os.path.expanduser(os.environ.get("DAMAUDIT_GOLDEN", "~/local-ai/golden"))
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
HEIM_MODEL = os.environ.get("HEIM_MODEL", "heim")
SKIP_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".venv", "venv", ".mypy_cache",
             ".pytest_cache", ".ruff_cache", "offline", "lisflood-src"}
CODE_EXT = (".py", ".sh", ".zsh", ".command", ".bash")
WEB_EXT = (".ts", ".tsx", ".js", ".mjs", ".cjs")
SEV_ORDER = {"HIGH": 0, "MED": 1, "LOW": 2, "INFO": 3}


class Report:
    def __init__(self):
        self.items = []          # dicts: sev, check, where, msg
        self.notes = {}          # check -> list of lines (summary text)

    def add(self, sev, check, where, msg):
        self.items.append({"sev": sev, "check": check, "where": where, "msg": msg})

    def note(self, check, line):
        self.notes.setdefault(check, []).append(line)


def say(msg):
    print(msg, flush=True)


def walk_files(root, exts):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
        for f in files:
            if f.endswith(exts):
                yield os.path.join(d, f)


def rel(root, p):
    return os.path.relpath(p, root)


def read(p):
    try:
        with open(p, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def is_test(path):
    parts = path.replace("\\", "/").split("/")
    return any(x in ("tests", "test", "__tests__") for x in parts) or os.path.basename(path).startswith("test_") \
        or re.search(r"\.test\.(m?[jt]sx?)$", path) is not None


# ------------------------------------------------------------------ 1. release / packaging
def plugin_folders(root):
    out = []
    for name in sorted(os.listdir(root)):
        md = os.path.join(root, name, "metadata.txt")
        if os.path.isfile(md):
            out.append(name)
    return out


def metadata(path):
    vals = {}
    for line in read(path).splitlines():
        m = re.match(r"^(\w+)\s*=\s*(.*)$", line)
        if m and m.group(1) not in vals:
            vals[m.group(1)] = m.group(2).strip()
    return vals


RELEASE_FILE = re.compile(r"(?i)release|build|package|install|bundle|zip|dist|publish|deploy")


def check_release(root, rep, zips_dir=None, run_gate=True):
    plugins = plugin_folders(root)
    gate = os.path.join(root, "tools", "ci_checks.py")
    if run_gate and os.path.isfile(gate):
        say("  running the repo's own fast gate (tools/ci_checks.py) ...")
        t0 = time.time()
        r = subprocess.run([sys.executable, gate], cwd=root, capture_output=True, text=True, timeout=1800)
        tail = (r.stdout + r.stderr).strip().splitlines()[-15:]
        if r.returncode:
            rep.add("HIGH", "release", "tools/ci_checks.py", "the repo's fast gate failed:\n" + "\n".join(tail))
        else:
            rep.note("release", "tools/ci_checks.py passed (%.0f s)" % (time.time() - t0))
    if not plugins:
        rep.note("release", "no QGIS plugin folders (no */metadata.txt): plugin checks skipped")
        return
    rep.note("release", "plugins: " + ", ".join(plugins))
    names = {p: metadata(os.path.join(root, p, "metadata.txt")) for p in plugins}
    core = [p for p in plugins if p.endswith("_Core")]
    for p, md in names.items():
        for key in ("name", "version", "qgisMinimumVersion"):
            if not md.get(key):
                rep.add("HIGH", "release", p + "/metadata.txt", "no %s=" % key)
        if core and p not in core:
            core_name = names[core[0]].get("name", core[0])
            if core_name not in (md.get("plugin_dependencies") or ""):
                rep.add("HIGH", "release", p + "/metadata.txt",
                        "does not declare plugin_dependencies=%s" % core_name)
    # every list in tools/ / installers that names most plugins must name all of them
    lists = [f for f in walk_files(os.path.join(root, "tools"), CODE_EXT + (".yml", ".yaml", ".md"))] \
        if os.path.isdir(os.path.join(root, "tools")) else []
    lists += [os.path.join(root, ".github", "workflows", f)
              for f in (os.listdir(os.path.join(root, ".github", "workflows"))
                        if os.path.isdir(os.path.join(root, ".github", "workflows")) else [])]
    for f in lists:
        if is_test(f) or not RELEASE_FILE.search(os.path.basename(f)):
            continue
        text = read(f)
        named = [p for p in plugins if re.search(r"\b%s\b" % re.escape(p), text)]
        if len(plugins) >= 3 and len(named) >= max(3, (len(plugins) + 1) // 2) and len(named) < len(plugins):
            missing = [p for p in plugins if p not in named]
            rep.add("MED", "release", rel(root, f),
                    "names %d of %d plugins but not %s (a release/install list that misses a plugin?)"
                    % (len(named), len(plugins), ", ".join(missing)))
    if zips_dir:
        check_zips(os.path.expanduser(zips_dir), plugins, names, rep)


def check_zips(zdir, plugins, names, rep):
    zips = sorted(f for f in os.listdir(zdir) if f.endswith(".zip")) if os.path.isdir(zdir) else []
    if not zips:
        rep.add("HIGH", "release", zdir, "no .zip files")
        return
    seen = set()
    for z in zips:
        path = os.path.join(zdir, z)
        try:
            with zipfile.ZipFile(path) as zf:
                members = zf.namelist()
                tops = {m.split("/", 1)[0] for m in members if m.strip("/")}
                if len(tops) != 1:
                    rep.add("HIGH", "release", z, "has %d top folders (%s); QGIS needs exactly one"
                            % (len(tops), ", ".join(sorted(tops))[:120]))
                    continue
                top = tops.pop()
                seen.add(top)
                if top not in plugins:
                    rep.add("MED", "release", z, "top folder %s is not a plugin folder of this repo" % top)
                mdname = top + "/metadata.txt"
                if mdname not in members:
                    rep.add("HIGH", "release", z, "no metadata.txt in %s/" % top)
                    continue
                ver = ""
                for line in zf.read(mdname).decode("utf-8", "replace").splitlines():
                    if line.startswith("version="):
                        ver = line.split("=", 1)[1].strip()
                        break
                if ver and ver not in z:
                    rep.add("HIGH", "release", z, "file name does not carry metadata version %s" % ver)
                repo_ver = names.get(top, {}).get("version")
                if repo_ver and ver and repo_ver != ver:
                    rep.add("LOW", "release", z, "zip is %s, the repo checkout is %s (an older build?)" % (ver, repo_ver))
                pyc = [m for m in members if m.endswith(".pyc") or "/__pycache__/" in m]
                if pyc:
                    rep.add("LOW", "release", z, "%d compiled .pyc files inside (rebuild without them)" % len(pyc))
                comment = zf.comment.decode("utf-8", "replace").strip()
                if comment:
                    rep.note("release", "%s: built from %s" % (z, comment[:12]))
        except zipfile.BadZipFile:
            rep.add("HIGH", "release", z, "not a readable zip")
    for p in plugins:
        if p not in seen:
            rep.add("HIGH", "release", zdir, "no zip for plugin %s" % p)


# ------------------------------------------------------------------ 2. security
# repo_audit: off  (the pattern table itself; lines between off/on are not scanned)
PY_PATTERNS = [
    ("HIGH", r"\bverify\s*=\s*False\b|_create_unverified_context|CERT_NONE|check_hostname\s*=\s*False",
     "TLS certificate checking turned off"),
    ("MED", r"\b(pickle|cPickle|dill|marshal)\.loads?\s*\(|\bpd\.read_pickle\s*\(|np\.load\([^)]*allow_pickle\s*=\s*True",
     "unpickling: a doctored file runs code; only for files this tool wrote in a folder only you can write"),
    ("MED", r"(?<![\w.])(eval|exec)\s*\((?!\s*compile\()", "eval/exec of a string"),
    ("LOW", r"(?<![\w.])exec\s*\(\s*compile\(", "exec of compiled source (a loader/shim: check where the source comes from)"),
    ("MED", r"shell\s*=\s*True", "subprocess with shell=True (quote every value, or pass a list)"),
    ("MED", r"\bos\.system\s*\(|\bos\.popen\s*\(", "os.system/os.popen runs a shell"),
    ("MED", r"\byaml\.load\s*\((?![^)]*SafeLoader)", "yaml.load without SafeLoader"),
    # zipfile.extractall already drops ".." and absolute names; tarfile does not
    ("MED", r"\b(tf|tar\w*|\w*_tar|\w*tarball)\.extractall\s*\((?![^)]*filter\s*=)",
     "tar extractall without filter='data' (path traversal / links)"),
    ("MED", r"['\"]ftp://", "plain FTP (no encryption, no integrity check)"),
    ("HIGH", r"(?i)\b(api[_-]?key|secret|token|passw(or)?d)\s*=\s*['\"][A-Za-z0-9_\-/+]{12,}['\"]",
     "looks like a hard-coded secret"),
]
SH_PATTERNS = [
    ("HIGH", r"(curl|wget)\b[^|\n]*\|\s*(sudo\s+)?(ba|z)?sh\b", "download piped straight into a shell"),
    ("HIGH", r"(?i)--insecure\b|curl\s+(-\w*k\w*\s)", "curl without certificate checking"),
    ("MED", r"(^|[;&|(`]|\bthen|\bdo|\belse)\s*sudo\s+\S", "sudo in a script (the suite installs are meant to need none)"),
    ("MED", r"(curl|wget)\b[^\n]*\.(sh|command|pkg|dmg)\b", "downloads a program (check it is hash-checked before it runs)"),
    ("MED", r"['\"]?ftp://", "plain FTP"),
]
WEB_PATTERNS = [
    ("MED", r"(?<![\w.])eval\s*\(|new\s+Function\s*\(", "eval / new Function"),
    ("LOW", r"\.innerHTML\s*=|dangerouslySetInnerHTML", "HTML from a string (check it is escaped)"),
]
DOWNLOAD = re.compile(r"urlopen|urlretrieve|requests\.(get|post)|httpx\.|curl\b|wget\b")
WRITES = re.compile(r"open\([^)]*['\"]wb['\"]|\.write_bytes\(|urlretrieve|-o\s+\S+|--output")
HASHED = re.compile(r"sha256|sha512|hashlib|shasum|checksum|md5", re.I)
# repo_audit: on


def strip_py_comments(text):
    out = []
    for line in text.splitlines():
        s = line.lstrip()
        out.append("" if s.startswith("#") else line)
    return out


def scan_security(root, rep):
    n = 0
    for f in walk_files(root, CODE_EXT + WEB_EXT):
        n += 1
        r = rel(root, f)
        text = read(f)
        test = is_test(f)
        lines = strip_py_comments(text) if f.endswith(CODE_EXT) else text.splitlines()
        pats = PY_PATTERNS if f.endswith(".py") else SH_PATTERNS if f.endswith(CODE_EXT) else WEB_PATTERNS
        off, raw = False, text.splitlines()
        for i, line in enumerate(lines, 1):
            mark = raw[i - 1].strip() if i <= len(raw) else ""
            if mark.startswith("# repo_audit: off"):
                off = True
            elif mark.startswith("# repo_audit: on"):
                off = False
            if off or ("noqa" in line and "audit" in line):   # "# noqa: audit" accepts a reviewed line
                continue
            code = re.sub(r"'[^']*'|\"[^\"]*\"", "''", line) if pats is SH_PATTERNS else line
            for sev, pat, msg in pats:
                if re.search(pat, code if "sudo" in pat else line):
                    rep.add("LOW" if test else sev, "security", "%s:%d" % (r, i),
                            msg + ("  (test code)" if test else "") + "\n    " + line.strip()[:160])
        if not test and DOWNLOAD.search(text) and WRITES.search(text) and not HASHED.search(text):
            rep.add("LOW", "security", r, "downloads and saves files, with no checksum anywhere in the file")
    rep.note("security", "%d code files scanned with the built-in patterns" % n)
    run_linters(root, rep)


def find_tool(name):
    p = shutil.which(name)
    if p:
        return [p]
    for env in ("ndheim", "ndvor", "ndqgis"):
        for base in ("~/miniconda3", "~/miniforge3", "~/miniconda", "~/anaconda3"):
            cand = os.path.expanduser("%s/envs/%s/bin/%s" % (base, env, name))
            if os.path.isfile(cand):
                return [cand]
    return None


# ruff rules worth a look (the full S/B sets flag every try/except/pass and local SQL string)
RUFF_RULES = "F821,F811,E9,B006,B008,B023,S102,S301,S307,S324,S501,S506,S602,S604,S605,S113"


def run_linters(root, rep):
    bandit = find_tool("bandit")
    if bandit:
        r = subprocess.run(bandit + ["-q", "-r", "-f", "json", "-x", ",".join(
            os.path.join(root, d) for d in ("tests", "node_modules", ".git")), root],
            capture_output=True, text=True, timeout=1800)
        try:
            res = json.loads(r.stdout or "{}").get("results", [])
        except ValueError:
            res = []
        for x in res:
            sev = {"HIGH": "MED", "MEDIUM": "LOW"}.get(x.get("issue_severity"), "INFO")
            if is_test(x.get("filename", "")):
                continue
            rep.add(sev, "security", "%s:%s" % (rel(root, x.get("filename", "")), x.get("line_number")),
                    "bandit %s: %s" % (x.get("test_id"), x.get("issue_text")))
        rep.note("security", "bandit: %d findings (high -> MED, medium -> LOW, low -> INFO)" % len(res))
    else:
        rep.note("security", "bandit not installed (optional; e.g. into the ndheim env from the conda-forge "
                             "channel when you have one), built-in patterns only")
    ruff = find_tool("ruff")
    if ruff:
        r = subprocess.run(ruff + ["check", "--quiet", "--no-cache", "--select", RUFF_RULES,
                                   "--output-format", "json", root], capture_output=True, text=True, timeout=1800)
        try:
            res = json.loads(r.stdout or "[]")
        except ValueError:
            res = []
        res = [x for x in res if not is_test(x.get("filename", ""))]
        for x in res[:400]:
            code = x.get("code") or ""
            sev = "MED" if code.startswith(("F821", "E9")) else "LOW" if code.startswith(("B", "S")) else "INFO"
            rep.add(sev, "security" if code.startswith("S") else "lint",
                    "%s:%s" % (rel(root, x.get("filename", "")), (x.get("location") or {}).get("row")),
                    "ruff %s: %s" % (code, x.get("message")))
        rep.note("security", "ruff: %d findings (undefined names / syntax = MED)" % len(res))
    else:
        rep.note("security", "ruff not installed (optional), skipped")


# ------------------------------------------------------------------ 3. network inventory
URL = re.compile(r"\b(https?|ftp)://([A-Za-z0-9.-]+\.[A-Za-z]{2,})(:\d+)?")
NOT_HOSTS = {"example.com", "example.org", "localhost", "www.w3.org", "schemas.openxmlformats.org",
             "purl.org", "ns.adobe.com", "json-schema.org", "www.opengis.net", "www.qgis.org"}


def network_inventory(root, rep, allow_file=None, out_hosts=None):
    hosts = {}
    for f in walk_files(root, CODE_EXT + WEB_EXT + (".json", ".yml", ".yaml", ".txt")):
        if is_test(f) or os.path.getsize(f) > 3_000_000:
            continue
        for m in URL.finditer(read(f)):
            h = m.group(2).lower().rstrip(".")
            if h in NOT_HOSTS or h.endswith((".local", ".invalid")) or re.match(r"^\d+\.\d+\.\d+\.\d+$", h):
                continue
            e = hosts.setdefault(h, {"schemes": set(), "files": set()})
            e["schemes"].add(m.group(1))
            e["files"].add(rel(root, f))
    allowed = set()
    if allow_file:
        for line in read(os.path.expanduser(allow_file)).splitlines():
            line = line.split("#", 1)[0].strip().lower()
            if line:
                allowed.add(line)
    for h in sorted(hosts):
        e = hosts[h]
        files = sorted(e["files"])
        rep.note("network", "%-45s %-10s %3d file(s)  %s" % (h, "/".join(sorted(e["schemes"])), len(files),
                                                            ", ".join(files[:3]) + (" ..." if len(files) > 3 else "")))
        if allowed and not any(h == a or h.endswith("." + a) for a in allowed):
            rep.add("MED", "network", files[0], "host not on the allowlist: %s" % h)
        if "ftp" in e["schemes"]:
            rep.add("LOW", "network", files[0], "plain FTP host: %s" % h)
    if out_hosts:
        with open(out_hosts, "w", encoding="utf-8") as fh:
            fh.write("# hosts named in %s (one per line; use as --allow-hosts after review)\n" % root)
            fh.write("\n".join(sorted(hosts)) + "\n")
    return hosts


# ------------------------------------------------------------------ 4. heim diff review
def ollama_up():
    try:
        with urllib.request.urlopen(OLLAMA + "/api/version", timeout=3):
            return True
    except Exception:            # noqa: BLE001 - any failure = not reachable
        return False


def git(root, *args):
    r = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout


def heim_review(root, rep, base, max_files=25):
    rc, _ = git(root, "rev-parse", "--verify", base)
    if rc:
        base = "HEAD~1"
        rep.note("heim", "base not found; reviewing the last commit (HEAD~1..HEAD)")
    rc, names = git(root, "diff", "--name-only", "%s...HEAD" % base)
    if rc:
        rc, names = git(root, "diff", "--name-only", base)
    rc2, wt = git(root, "diff", "--name-only")
    files = [f for f in dict.fromkeys((names + wt).split()) if f.endswith((".py",) + WEB_EXT)
             and not is_test(f) and os.path.isfile(os.path.join(root, f))]
    if not files:
        rep.note("heim", "no changed source files vs %s" % base)
        return
    if not ollama_up():
        rep.note("heim", "Ollama is not running at %s (heim-start), review skipped" % OLLAMA)
        return
    for f in files[:max_files]:
        rc, diff = git(root, "diff", "-U12", base, "--", f)
        if not diff.strip():
            continue
        prompt = ("Review this change to %s from a QGIS dam-safety plugin suite. List only REAL bugs the "
                  "change introduces (wrong results, crashes, data loss, security). For each give: line, "
                  "the problem, and a unit test that would fail because of it. Reply as JSON: "
                  "{\"findings\":[{\"line\":N,\"problem\":\"...\",\"test\":\"...\"}]}. If nothing is wrong "
                  "reply {\"findings\":[]}. Do not invent code that is not in the diff.\n\n%s"
                  % (f, diff[:14000]))
        body = json.dumps({"model": HEIM_MODEL, "messages": [{"role": "user", "content": prompt}],
                           "stream": False, "think": False, "format": "json",
                           "options": {"num_ctx": int(os.environ.get("HEIM_NUM_CTX", "16384"))}}).encode()
        try:
            req = urllib.request.Request(OLLAMA + "/api/chat", data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=600) as r:
                txt = json.load(r).get("message", {}).get("content", "")
            found = json.loads(re.sub(r"<think>.*?</think>", "", txt, flags=re.S)).get("findings", [])
        except Exception as e:   # noqa: BLE001
            rep.note("heim", "%s: model call failed (%s)" % (f, e))
            continue
        for x in found[:8]:
            rep.add("INFO", "heim", "%s:%s" % (f, x.get("line", "?")),
                    "UNVERIFIED (model): %s\n    test that would show it: %s"
                    % (str(x.get("problem", ""))[:400], str(x.get("test", ""))[:300]))
        rep.note("heim", "%s: %d finding(s)" % (f, len(found)))
    if len(files) > max_files:
        rep.note("heim", "%d more changed files not reviewed (--heim-max)" % (len(files) - max_files))


# ------------------------------------------------------------------ 5. golden runs
METRICS = {  # key in run_report summary: (relative tolerance, absolute tolerance)
    "peak_breach_cfs": (0.05, 50.0),
    "flooded_acres": (0.05, 5.0),
    "max_depth_ft": (0.05, 0.5),
    "max_velocity_fps": (0.10, 0.5),
    "storage_at_failure_acft": (0.02, 1.0),
    "latest_arrival_hr": (0.10, 0.25),
}


def find_values(obj, key):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from find_values(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from find_values(v, key)


def dam_metrics(results, dam):
    """The newest run_report.json under <results>/<dam>/ -> metrics dict (or None)."""
    folder = os.path.join(results, dam)
    reps = []
    for d, _dirs, files in os.walk(folder):
        if "run_report.json" in files:
            p = os.path.join(d, "run_report.json")
            reps.append((os.path.getmtime(p), p))
    if not reps:
        return None
    path = max(reps)[1]
    try:
        r = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return None
    s = r.get("summary") or {}
    m = {k: s.get(k) for k in METRICS if isinstance(s.get(k), (int, float))}
    for k, v in s.items():
        if "class" in k.lower() and isinstance(v, str):
            m[k] = v
    errs = [abs(float(v)) for v in find_values(r, "max_volume_error_pct") if isinstance(v, (int, float))]
    if errs:
        m["max_volume_error_pct"] = max(errs)
    m["_report"] = path
    m["_when"] = datetime.fromtimestamp(os.path.getmtime(path)).isoformat(timespec="seconds")
    with open(path, "rb") as fh:
        m["_sha256"] = hashlib.sha256(fh.read()).hexdigest()
    return m


def golden(results, ids, baseline, record, rep):
    results = os.path.expanduser(results)
    if record:
        if not ids:
            ids = sorted(d for d in os.listdir(results) if os.path.isdir(os.path.join(results, d))
                         and not d.startswith(("_", ".")))
        data = {"recorded": datetime.now().isoformat(timespec="seconds"), "results": results, "dams": {}}
        for d in ids:
            m = dam_metrics(results, d)
            if m:
                data["dams"][d] = m
                rep.note("golden", "%s: recorded %s" % (d, ", ".join("%s=%s" % (k, v) for k, v in m.items()
                                                                       if not k.startswith("_"))))
            else:
                rep.add("MED", "golden", d, "no run_report.json under %s/%s (run the dam first)" % (results, d))
        os.makedirs(os.path.dirname(baseline), exist_ok=True)
        with open(baseline, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1)
        rep.note("golden", "baseline written: %s (%d dams)" % (baseline, len(data["dams"])))
        return
    if not os.path.isfile(baseline):
        rep.add("HIGH", "golden", baseline, "no baseline; record one first with --golden-record")
        return
    base = json.load(open(baseline, encoding="utf-8"))
    rep.note("golden", "baseline %s (recorded %s)" % (baseline, base.get("recorded")))
    for d, want in sorted(base.get("dams", {}).items()):
        if ids and d not in ids:
            continue
        got = dam_metrics(results, d)
        if not got:
            rep.add("MED", "golden", d, "no run_report.json for this dam under %s" % results)
            continue
        if got.get("_sha256") and got.get("_sha256") == want.get("_sha256"):
            rep.add("LOW", "golden", d, "same report as the baseline (the dam was not run again)")
        bad = []
        for k, (rtol, atol) in METRICS.items():
            a, b = want.get(k), got.get(k)
            if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                if abs(b - a) > max(atol, rtol * abs(a)):
                    bad.append("%s %s -> %s (%+.1f%%)" % (k, a, b, 100.0 * (b - a) / a if a else 0.0))
            elif isinstance(a, (int, float)) and b is None:
                bad.append("%s missing (was %s)" % (k, a))
        for k in [k for k in want if "class" in k.lower() and not k.startswith("_")]:
            if want.get(k) != got.get(k):
                bad.append("%s %s -> %s" % (k, want.get(k), got.get(k)))
        ve = got.get("max_volume_error_pct")
        if isinstance(ve, (int, float)) and ve > 1.0:
            rep.add("HIGH", "golden", d, "LISFLOOD-FP volume error %.1f %% (over 1 %%)" % ve)
        if bad:
            rep.add("HIGH", "golden", d, "differs from the baseline: " + "; ".join(bad))
        else:
            rep.note("golden", "%s: matches the baseline" % d)


# ------------------------------------------------------------------ report
def write_report(rep, root, args, started):
    os.makedirs(REPORTS, exist_ok=True)
    name = os.path.basename(os.path.abspath(root)) if root else "golden"
    stem = os.path.join(REPORTS, "audit_%s_%s" % (re.sub(r"[^\w.-]+", "_", name),
                                                    datetime.now().strftime("%Y-%m-%d_%H%M")))
    items = sorted(rep.items, key=lambda x: (SEV_ORDER[x["sev"]], x["check"], x["where"]))
    count = {s: sum(1 for x in items if x["sev"] == s) for s in SEV_ORDER}
    head = ""
    if root:
        rc, sha = git(root, "rev-parse", "--short", "HEAD")
        rc2, br = git(root, "rev-parse", "--abbrev-ref", "HEAD")
        head = "%s @ %s (%s)" % (root, sha.strip(), br.strip()) if not rc else root
    L = ["# Repo audit: %s" % name, "",
         "%s. %s. HIGH %d, MED %d, LOW %d, INFO %d. %.1f min." % (
             datetime.now().strftime("%Y-%m-%d %H:%M"), head or "golden runs", count["HIGH"], count["MED"],
             count["LOW"], count["INFO"], (time.time() - started) / 60), "",
         "HIGH fails the audit. Heim findings are UNVERIFIED until a failing test shows them.", ""]
    for check in ("release", "security", "lint", "network", "heim", "golden"):
        sel = [x for x in items if x["check"] == check]
        if not sel and check not in rep.notes:
            continue
        L += ["## %s" % check, ""]
        for n in rep.notes.get(check, [])[:400] if check != "network" else []:
            L.append("- " + n)
        if check == "network" and rep.notes.get("network"):
            L += ["```"] + rep.notes["network"] + ["```"]
        if sel:
            L.append("")
            for x in sel[:600]:
                L.append("- **%s** `%s` %s" % (x["sev"], x["where"], x["msg"].replace("\n", "\n  ")))
            if len(sel) > 600:
                L.append("- ... %d more in the .json" % (len(sel) - 600))
        L.append("")
    with open(stem + ".md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    with open(stem + ".json", "w", encoding="utf-8") as fh:
        json.dump({"repo": root, "head": head, "when": datetime.now().isoformat(timespec="seconds"),
                   "counts": count, "notes": rep.notes, "findings": items}, fh, indent=1)
    return stem, count


def main(argv=None):
    ap = argparse.ArgumentParser(description="Local audit report for a dam-suite repo.")
    ap.add_argument("--repo", default="", help="the repo checkout to audit")
    ap.add_argument("--only", default="", help="comma list of release,security,network,heim")
    ap.add_argument("--zips", default="", help="folder of built plugin zips to check against the repo")
    ap.add_argument("--no-gate", action="store_true", help="do not run the repo's tools/ci_checks.py")
    ap.add_argument("--allow-hosts", default="", help="file of allowed hosts (one per line)")
    ap.add_argument("--heim", action="store_true", help="have the local model review the diff (triage only)")
    ap.add_argument("--base", default="origin/main", help="diff base for --heim (default origin/main)")
    ap.add_argument("--heim-max", type=int, default=25, help="most changed files to send the model")
    g = ap.add_argument_group("golden runs")
    g.add_argument("--golden-record", action="store_true", help="record the results under --results as the baseline")
    g.add_argument("--golden", action="store_true", help="compare the results under --results with the baseline")
    g.add_argument("--results", default="", help="results folder, one folder per dam (e.g. ~/DamSafety/Dams)")
    g.add_argument("--ids", default="", help="comma list of dam folders (default: all in the baseline)")
    g.add_argument("--baseline", default="", help="baseline file (default ~/local-ai/golden/<results folder>.json)")
    a = ap.parse_args(argv)
    if not a.repo and not (a.golden or a.golden_record):
        ap.error("give --repo, or --golden / --golden-record with --results")
    started = time.time()
    rep = Report()
    root = os.path.abspath(os.path.expanduser(a.repo)) if a.repo else ""
    only = set(x.strip() for x in a.only.split(",") if x.strip()) or {"release", "security", "network"}
    if a.heim:
        only.add("heim")
    if root:
        if not os.path.isdir(root):
            sys.exit("no such folder: %s" % root)
        if "release" in only:
            say("1/4 release and packaging ...")
            check_release(root, rep, a.zips or None, run_gate=not a.no_gate)
        if "security" in only:
            say("2/4 security patterns%s ..." % (" + bandit/ruff" if find_tool("bandit") or find_tool("ruff") else ""))
            scan_security(root, rep)
        if "network" in only:
            say("3/4 network inventory ...")
            os.makedirs(REPORTS, exist_ok=True)
            hosts_file = os.path.join(REPORTS, "hosts_%s.txt" % os.path.basename(root))
            hosts = network_inventory(root, rep, a.allow_hosts or None, hosts_file)
            rep.note("release", "network: %d hosts named; list for IT: %s" % (len(hosts), hosts_file))
        if "heim" in only:
            say("4/4 Heim review of the changes vs %s ..." % a.base)
            heim_review(root, rep, a.base, a.heim_max)
    if a.golden or a.golden_record:
        if not a.results:
            ap.error("--golden/--golden-record need --results")
        base = a.baseline or os.path.join(GOLDEN_DIR, re.sub(r"[^\w.-]+", "_",
                                          os.path.basename(os.path.normpath(os.path.expanduser(a.results)))) + ".json")
        ids = [x.strip() for x in a.ids.split(",") if x.strip()]
        say("golden runs: %s ..." % ("recording the baseline" if a.golden_record else "comparing with the baseline"))
        golden(a.results, ids, base, a.golden_record, rep)
    stem, count = write_report(rep, root, a, started)
    say("\nHIGH %d  MED %d  LOW %d  INFO %d" % (count["HIGH"], count["MED"], count["LOW"], count["INFO"]))
    for x in sorted(rep.items, key=lambda x: SEV_ORDER[x["sev"]])[:12]:
        if x["sev"] in ("HIGH", "MED"):
            say("  %-4s %-8s %s  %s" % (x["sev"], x["check"], x["where"], x["msg"].splitlines()[0][:110]))
    say("Report: %s.md" % stem)
    return 1 if count["HIGH"] else 0


if __name__ == "__main__":
    sys.exit(main())
SCRIPT_EOF_REPOAUDIT

  chmod +x "$LOCAL_AI"/rag_index.py "$LOCAL_AI"/rag_query.py "$LOCAL_AI"/audit_plugin.py "$LOCAL_AI"/suite_check.py "$LOCAL_AI"/dam_chain.py "$LOCAL_AI"/repo_audit.py
  for f in rag_index rag_query audit_plugin suite_check dam_chain repo_audit; do
    "$HEIM_PY" -m py_compile "$LOCAL_AI/$f.py" || die "$f.py did not compile"
  done
  ok "rag_index 2.9.1, rag_query 2.9, audit_plugin 1.3, suite_check 1.0, dam_chain 1.6.1, repo_audit 1.0 written and compiled"
  # v3.7/v3.8: the run watcher (deterministic digest + the small explainer) is copied, not generated
  for f in run_digest heim_watch run_results true_hole ai_doctor ai_ui ai_score heim_run; do
    if [[ -f "${0:A:h}/tools/$f.py" ]]; then
      cp "${0:A:h}/tools/$f.py" "$LOCAL_AI/$f.py" && "$HEIM_PY" -m py_compile "$LOCAL_AI/$f.py" || die "$f.py did not compile"
    else
      warn "tools/$f.py not found next to this script: the run watcher was not installed"
    fi
  done
  ok "run_digest, heim_watch, run_results, true_hole (heim runs), ai_doctor, ai_ui, ai_score, heim_run (heim run) copied and compiled"
  # the code-triage eval, like install-local-ai-linux.sh: the scorer plus the question set it
  # reads from ../eval/questions.json. Without both, `python3 ~/local-ai/eval_heim.py` is missing.
  if [[ -f "${0:A:h}/tools/eval_heim.py" ]]; then
    cp "${0:A:h}/tools/eval_heim.py" "$LOCAL_AI/eval_heim.py"
    "$HEIM_PY" -m py_compile "$LOCAL_AI/eval_heim.py" || die "eval_heim.py did not compile"
    [[ -d "${0:A:h}/eval" ]] && { rm -rf "$LOCAL_AI/eval"; cp -R "${0:A:h}/eval" "$LOCAL_AI/eval"; }
    ok "eval_heim copied (run: python3 $LOCAL_AI/eval_heim.py)"
  else
    warn "tools/eval_heim.py not found next to this script: the code-triage eval was not installed"
  fi
else
  ok "script rewrite skipped (--skip-scripts)"
fi

# ===========================================================================
# Without this step the RAG database has no 'heim_knowledge' collection, so
# `heim`/rag_query cite nothing and eval_heim.py skips every question with
# "Index is empty". install-local-ai-linux.sh (Step: Indexing the Heim
# knowledge pack) and install-local-ai-windows.ps1 both do this; the Mac path
# did not, which is the bug this step fixes.
say "Step 7/10 — Knowledge pack (RAG index)"
KN_DIR="${0:A:h}/knowledge"
if (( ! INDEX_KN )); then
  ok "knowledge index skipped (--no-index-knowledge)"
elif [[ ! -f "$LOCAL_AI/rag_index.py" ]]; then
  warn "rag_index.py is not in $LOCAL_AI: run without --skip-scripts, then 'heim-index -c heim_knowledge $KN_DIR'"
elif [[ ! -d "$KN_DIR" ]]; then
  warn "no knowledge pack next to this script ($KN_DIR): nothing to index"
else
  # mirror the alias: pylibs only matters when we fell back to the system python
  if (( USE_PYLIBS )); then
    RAG_RUN=(env "PYTHONPATH=$PYLIBS_DIR" "$HEIM_PY")
  else
    RAG_RUN=("$HEIM_PY")
  fi
  if "${RAG_RUN[@]}" "$LOCAL_AI/rag_index.py" -c heim_knowledge "$KN_DIR"; then
    ok "knowledge pack indexed -> collection 'heim_knowledge'"
  else
    warn "knowledge index failed; retry by hand: heim-index -c heim_knowledge $KN_DIR"
  fi
  # the vor engine docs, if that library has been downloaded already. It may still be under
  # its pre-rename name (~/DamResearch) when Vor's own installer has not been re-run yet.
  EDOCS=""
  for d in "${VOR_HOME:-$HOME/Vor}" "${DAMRESEARCH_HOME:-$HOME/DamResearch}"; do
    if [[ -d "$d/library/references/software" ]]; then
      EDOCS="$d/library/references/software"
      break
    fi
  done
  if [[ -n "$EDOCS" ]]; then
    if "${RAG_RUN[@]}" "$LOCAL_AI/rag_index.py" -c engine_docs "$EDOCS"; then
      ok "engine docs indexed from $EDOCS -> collection 'engine_docs'"
    else
      warn "engine-docs index failed (the knowledge pack above is still indexed)"
    fi
  fi
fi

# ===========================================================================
say "Step 8/10 — Shell config (~/.zshrc)"
if grep -qF "$MARKER" "$ZSHRC" 2>/dev/null; then
  cp "$ZSHRC" "$ZSHRC.bak-heim"
  /usr/bin/sed -i '' "/^$MARKER\$/,/^# ---- end local AI ----\$/d" "$ZSHRC"
fi
PYRUN="$HEIM_PY"
(( USE_PYLIBS )) && PYRUN="env PYTHONPATH=\$HOME/local-ai/pylibs $HEIM_PY"
cat >> "$ZSHRC" << EOF
$MARKER
# Edit these four paths to where your clones and PDFs really are.
export ND_REPO="\$HOME/Documents/DSHazard/nd_hazard"
export DWR_REPO="\$HOME/Documents/DWR_Plugins"
export CREST_REPO="\$HOME/Documents/DSHazard/crest"
export STD_PDFS="\$HOME/Documents/Standards_PDFs"
export OLLAMA_MODELS="\$HOME/local-ai/models"
export HEIM_NUM_CTX=$NUM_CTX
export HEIM_WATCH_MODEL="${WATCH_MODEL:-qwen3:4b}"
alias heim-start="OLLAMA_FLASH_ATTENTION=1 OLLAMA_KV_CACHE_TYPE=q8_0 \$HOME/local-ai/bin/Ollama.app/Contents/Resources/ollama serve"
unalias heim-chat 2>/dev/null
function heim-chat {
  [[ -t 1 && -z "\$NO_COLOR" ]] && printf '\033[1;38;2;48;196;200mD\033[1;38;2;250;250;240ma\033[1;38;2;48;196;200mM\033[1;38;2;244;158;24miT\033[0m  \033[2mHeim - local triage. It watches and explains; the code sets the verdict.\033[0m\n \033[38;2;31;188;188m~\033[0m\n'
  # --bare is the model on its own, with no document lookup (what heim-chat used to be)
  if [[ "\$1" == "--bare" ]]; then
    shift
    \$HOME/local-ai/bin/Ollama.app/Contents/Resources/ollama run heim "\$@"
  else
    $PYRUN \$HOME/local-ai/rag_query.py --chat "\$@"
  fi
}
alias heim-ps="\$HOME/local-ai/bin/Ollama.app/Contents/Resources/ollama ps"
alias heim-index="$PYRUN \$HOME/local-ai/rag_index.py"
alias heim-add="$PYRUN \$HOME/local-ai/rag_index.py --add"
alias heim-doctor="$PYRUN \$HOME/local-ai/rag_index.py --doctor"
alias heim="$PYRUN \$HOME/local-ai/rag_query.py"
alias heim-query="$PYRUN \$HOME/local-ai/rag_query.py"
alias heim-audit="$PYRUN \$HOME/local-ai/audit_plugin.py"
alias heim-test="$PYRUN \$HOME/local-ai/suite_check.py"
alias damchain="$PYRUN \$HOME/local-ai/dam_chain.py"
alias heim-digest="$PYRUN \$HOME/local-ai/run_digest.py"
alias heim-watch="$PYRUN \$HOME/local-ai/heim_watch.py"
alias heim-runs="$PYRUN \$HOME/local-ai/run_results.py"
alias ai-doctor="$PYRUN \$HOME/local-ai/ai_doctor.py"
alias ai="$PYRUN \$HOME/local-ai/ai_ui.py"
alias ai-score="$PYRUN \$HOME/local-ai/ai_score.py"
alias heim-std="$PYRUN \$HOME/local-ai/rag_query.py -c standards"
alias heim-hazard="$PYRUN \$HOME/local-ai/rag_query.py -c nd_hazard"
alias heim-reindex-all='heim-index -c nd_hazard "\$ND_REPO" && heim-index -c dwr_plugins "\$DWR_REPO" && heim-index -c crest "\$CREST_REPO" && heim-index -c standards "\$STD_PDFS"'
# ---- end local AI ----
EOF
ok "aliases written (run: source ~/.zshrc, then edit ND_REPO/DWR_REPO/CREST_REPO/STD_PDFS)"

# The Local AI icon (ai_ui 1.2.0): ~/Applications/Local AI.app opens the `ai` page in a window of its own.
# It is made here, on this Mac, so macOS does not ask about it (only downloaded apps are checked), and it
# lives in your own Applications folder: no sudo. It is a launcher only: a short zsh script that reads
# the assistants' settings (the export lines this installer and Vor's write to ~/.zshrc) and runs
# ai_ui.py --app, which starts the page's server in the background when it is not running.
APP="$HOME/Applications/Local AI.app"
if mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" 2>/dev/null; then
  cat > "$APP/Contents/Info.plist" << 'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Local AI</string>
  <key>CFBundleDisplayName</key><string>Local AI</string>
  <key>CFBundleIdentifier</key><string>org.damit.local-ai</string>
  <key>CFBundleExecutable</key><string>local-ai</string>
  <key>CFBundleIconFile</key><string>local-ai</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.2.0</string>
  <key>LSUIElement</key><true/>
</dict></plist>
PLIST
  cat > "$APP/Contents/MacOS/local-ai" << LAUNCH
#!/bin/zsh
eval "\$(/usr/bin/grep -E '^export (VOR|HEIM|OLLAMA|DAMCHAIN|DAMAUDIT|LOCAL_AI)_[A-Za-z0-9_]*=|^export (ND_REPO|DWR_REPO|CREST_REPO|STD_PDFS)=' "\$HOME/.zshrc" 2>/dev/null)"
mkdir -p "\$HOME/local-ai/logs"
exec $PYRUN "\$HOME/local-ai/ai_ui.py" --app >> "\$HOME/local-ai/logs/ai-ui.log" 2>&1
LAUNCH
  chmod +x "$APP/Contents/MacOS/local-ai"
  [[ -f "${0:A:h}/icons/local-ai.icns" ]] && cp "${0:A:h}/icons/local-ai.icns" "$APP/Contents/Resources/local-ai.icns"
  touch "$APP"
  ok "Local AI icon -> $APP (Launchpad and Spotlight find it; drag it to the Dock to keep it there)"
else
  warn "could not make $APP: open the page with  ai  instead"
fi

# ===========================================================================
say "Step 9/10 — Housekeeping"
rm -rf "$TMPDIR_L"
if [[ -n "${SERVE_PID:-}" ]]; then
  warn "the setup-time server is still running (PID $SERVE_PID, log $SERVE_LOG)."
  warn "'kill $SERVE_PID' when done, then use 'heim-start' in its own terminal tab."
fi

# ===========================================================================
say "Step 10/10 — Verification"
PASS=0; TOTAL=0
check(){ TOTAL=$((TOTAL+1)); if eval "$2" >/dev/null 2>&1; then PASS=$((PASS+1)); ok "$1"; else fail "$1"; fi }
check "Ollama binary"              "[[ -x '$OLLAMA_EXE' ]]"
check "Server responding"          "curl -sf http://127.0.0.1:11434/api/version"
check "Chat model pulled"          "'$OLLAMA' list | grep -q '^$CHAT_MODEL'"
check "nomic-embed-text pulled"    "'$OLLAMA' list | grep -q '^nomic-embed-text'"
check "'heim' persona"             "'$OLLAMA' list | grep -q '^heim'"
check "rag_index.py on disk"       "[[ -f '$LOCAL_AI/rag_index.py' ]]"
check "rag_query.py on disk"       "[[ -f '$LOCAL_AI/rag_query.py' ]]"
check "audit_plugin.py on disk"    "[[ -f '$LOCAL_AI/audit_plugin.py' ]]"
check "suite_check.py on disk"     "[[ -f '$LOCAL_AI/suite_check.py' ]]"
check "dam_chain.py on disk"       "[[ -f '$LOCAL_AI/dam_chain.py' ]]"
check "zshrc block"                "grep -qF '$MARKER' '$ZSHRC'"
# An empty 'heim_knowledge' is why eval_heim.py reports "0/0 passed (16 skipped)".
if (( INDEX_KN )); then
  check "knowledge pack indexed"   "'$HEIM_PY' '$LOCAL_AI/rag_index.py' --list-collections | grep -q heim_knowledge"
fi
# PDF support is optional: report it, don't fail on it.
if PYTHONPATH="$PYLIBS_DIR" "$HEIM_PY" -c 'import pymupdf' 2>/dev/null; then ok "PDF text: PyMuPDF"
elif PYTHONPATH="$PYLIBS_DIR" "$HEIM_PY" -c 'import pypdf' 2>/dev/null; then ok "PDF text: pypdf (slower, fine)"
else warn "PDF text: none — PDFs will be skipped when indexing"; fi
echo ""
if [[ $PASS -eq $TOTAL ]]; then
  printf '\033[1;32mALL %s CHECKS PASSED — fully operational.\033[0m\n' "$TOTAL"
  cat << 'NEXT'

TRY IT NOW: open Local AI (in your Applications folder, or Spotlight: Local AI), or in a new Terminal window:
  heim "what does REFINE_NEAR do?"      the suite's tools and known behaviours, cited
  ai                                    Heim and Vor on one page in your browser
  heim help                             the short list of commands
  ai-doctor                             check everything again any time
  Vor (the publications) is installed by its own script:  zsh vor/setup-vor.zsh --ocr

FOR DEVELOPERS (set ND_REPO etc. in ~/.zshrc first):
  heim-audit -p "$ND_REPO" --static-only                 # exact checks, seconds
  heim-audit -p "$ND_REPO" --changed origin/main         # model review of what you changed
  heim-test nd --repo "$ND_REPO" --triage                # plugin tests in ndqgis + failure notes
NEXT
else
  printf '\033[1;33m%s/%s passed — fix failures, re-run (completed steps auto-skip).\033[0m\n' "$PASS" "$TOTAL"
  exit 1      # Install-Mac.command and install-all.sh read this: a failed check is not "Done"
fi
