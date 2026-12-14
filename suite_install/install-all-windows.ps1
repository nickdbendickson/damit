<#
=============================================================================
install-all-windows.ps1  -  the whole dam suite on Windows 10/11 (x64), in one go
=============================================================================
Double-click install-all-windows.cmd, or in PowerShell:
    powershell -ExecutionPolicy Bypass -File .\install-all-windows.ps1 [options]

Installs, for you only (no admin, no pip, no system packages):
  * DamSafety plugins (Core FIRST, then Setup, Data, Screening, Runner, Hazard,
    Hazard Lite, PMP)                                  -> QGIS profile "damsafety"
  * DamIT plugins (Core, Catalog, Setup, Data, Screener, Runner, Hazard, Hazard Lite,
    PMP)                                               -> QGIS profile "damit"
  * QGIS 3.34 (conda env ndqgis), ANUGA 4.1 + gmsh 4.15 (env ndanuga)
  * LISFLOOD-FP 8.3 with the Runner patch (lisflood\windows-x64\lisflood.exe, no DLLs)
  * the local AIs from damit_ai: Heim and vor (Ollama, env, models, library)
  * DamIT Desk (damit_desk, from the damit-desk repository), the one desk with a United States and a
    North Dakota profile (it replaces DamIT Crest and the North Dakota Crest desk); it runs on the ndqgis
    env, opens in the browser, and has one launcher per profile
  * a launcher per profile (in %USERPROFILE%\dam-suite and on the Desktop), and
    build-offline-pack.cmd (the DamSafety offline pack without opening QGIS)

OFFLINE: if offline\ is filled (an offline set unzipped here, or download-all run on any
networked machine), NOTHING is downloaded. Otherwise the missing files are fetched first
by download-all-windows.ps1, each checked against the sha256 pinned in locks\.

Options: -Offline (refuse to download)  -Check  -NoDamSafety  -NoDamIT  -NoAI  -NoHeim
         -NoVor  -SkipLisflood  -NoShortcuts
ANUGA (the ndanuga env, the biggest after QGIS) can be left out and added later:
         -SkipAnuga  everything as usual but no ndanuga env (none of its packages downloaded, nothing
                     built); the Runners' ANUGA tier is off, as with -QgisEnv and no -AnugaEnv
         -OnlyAnuga  only build ndanuga in the Miniforge of an install already made with the same
                     -Prefix / -Sandbox / -Root / -QgisProfilesPath / profile options, and point that
                     install's Runner settings and QGIS launchers at it; nothing else is installed.
                     Stops if that install (its conda, ndqgis env and a Runner plugin) is not there.
                     -Offline works as usual. Not with -SkipAnuga, nor with -QgisEnv / -AnugaEnv.
Somewhere other than your normal QGIS profiles and home folder (a test install):
         -Prefix DIR  (the suite folder; default %USERPROFILE%\dam-suite, env DAMSUITE_PREFIX)
         -QgisProfilesPath DIR  (profiles in DIR\profiles, QGIS's own layout; the launchers
                                 pass --profiles-path DIR; env DAMSUITE_QGIS_PROFILES_PATH)
         -DamSafetyProfile NAME  -DamitProfile NAME  (default damsafety / damit)
         -Root DIR  (all of these under DIR, Miniforge in DIR\miniforge3 when it is not
                     installed yet; the local AIs always use your home folder, so -Root
                     turns them off unless -AI is given too)
EVERYTHING in one folder (a sandbox: nothing outside DIR is written; remove it by deleting DIR):
         -Sandbox DIR  launchers, LISFLOOD-FP, logs, desks, the Absaraka run, env.cmd / env.ps1
                       in DIR; QGIS profiles in DIR\qgis_profile\profiles\<damsafety|damit> (the
                       launchers set QGIS_CUSTOM_CONFIG_PATH=DIR\qgis_profile); Miniforge and the
                       conda envs in DIR\miniforge3 (no Start-menu entries, no registry); the local
                       AIs in DIR\local-ai and DIR\Vor with their own Ollama on port 11435; no
                       Desktop shortcuts, no user environment variables, no PowerShell profile edits.
                       qgis_process for one profile: DIR\qgis-process-damsafety.cmd / -damit.cmd.
                       Not combined with -Prefix, -QgisProfilesPath or -Root.
         -OllamaPort N  the sandbox Ollama's port (default 11435; env DAMSUITE_OLLAMA_PORT)
         -QgisEnv DIR  use this existing QGIS 3.34 conda env (by path) as it is: no conda env
                       is built and no conda package is needed (ANUGA off unless -AnugaEnv DIR)
-Prefix / DAMSUITE_PREFIX keep their meaning (the suite folder only); only -Sandbox moves everything.
It never touches your data folders, offline packs, or other QGIS profiles.

Miniforge (conda, with the ndqgis / ndanuga envs inside it) needs a folder with no space and none of
~ ' & # @ $ { } [ ] ; ` ^ % ! = , ( ): its installer refuses them, so the short 8.3 name (C:\Users\FIRST~1)
does not help. When your user folder has one (C:\Users\First Last, C:\Users\O'Brien), the installer stops
before downloading anything and says what to do:
         set DAMSUITE_MINIFORGE=C:\dsuite\miniforge3   (Miniforge there, everything else as usual), or
         -Sandbox C:\dsuite-sb                          (everything in that one folder)
=============================================================================
#>
param(
  [switch]$Offline, [switch]$Check, [switch]$NoDamSafety, [switch]$NoDamIT, [switch]$NoCrest,
  [switch]$NoAI, [switch]$NoHeim, [switch]$NoVor, [switch]$SkipLisflood, [switch]$NoShortcuts,
  [string]$Prefix = '', [string]$QgisProfilesPath = '', [string]$DamSafetyProfile = 'damsafety',
  [string]$DamitProfile = 'damit', [string]$Root = '', [switch]$AI,
  [string]$Sandbox = '', [int]$OllamaPort = 0, [string]$QgisEnv = '', [string]$AnugaEnv = '',
  [switch]$SkipAnuga, [switch]$OnlyAnuga
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$P = 'win-64'
$Ver = if (Test-Path (Join-Path $Here 'VERSION')) { (Get-Content (Join-Path $Here 'VERSION') -TotalCount 1) } else { 'dev' }
$Stamp = "dam-suite install-all $Ver"
# the options that say where an install is, as given: -SkipAnuga's summary repeats them in the -OnlyAnuga command
# that adds ANUGA to that same install later
$PlaceArgs = @(foreach ($k in 'Sandbox','Root','Prefix','QgisProfilesPath','DamSafetyProfile','DamitProfile') {
                 if ($PSBoundParameters.ContainsKey($k)) { "-$k `"$($PSBoundParameters[$k])`"" } }) +
             @(foreach ($k in 'NoDamSafety','NoDamIT','Offline') { if ($PSBoundParameters.ContainsKey($k)) { "-$k" } })
$OnlyAnugaCmd = (@('install-all-windows.cmd -OnlyAnuga') + $PlaceArgs) -join ' '
$MiniforgeDir = if ($env:DAMSUITE_MINIFORGE) { $env:DAMSUITE_MINIFORGE } else { Join-Path $env:USERPROFILE 'miniforge3' }
if (-not $OllamaPort -and $env:DAMSUITE_OLLAMA_PORT) { $OllamaPort = [int]$env:DAMSUITE_OLLAMA_PORT }
if ($Sandbox) {
  # -Sandbox: one folder for everything; it places the suite folder, the profiles and Miniforge itself
  if ($Prefix -or $QgisProfilesPath -or $Root) { throw '-Sandbox puts everything in its folder; it cannot be combined with -Prefix, -QgisProfilesPath or -Root' }
  $Sandbox = [IO.Path]::GetFullPath($Sandbox).TrimEnd('\')
  if ($Sandbox -eq $env:USERPROFILE -or $Sandbox.Length -le 3) { throw '-Sandbox needs its own folder (not a drive root or your home folder)' }
  $Prefix = $Sandbox; $QgisProfilesPath = Join-Path $Sandbox 'qgis_profile'
  if (-not $env:DAMSUITE_MINIFORGE) { $MiniforgeDir = Join-Path $Sandbox 'miniforge3' }
  if (-not $OllamaPort) { $OllamaPort = 11435 }
  $NoShortcuts = $true                  # the Desktop is outside the sandbox
  # conda's package cache and env registry, and pip's cache, would otherwise land outside it
  $env:CONDA_PKGS_DIRS = Join-Path $Sandbox 'conda-pkgs'; $env:CONDA_REGISTER_ENVS = 'false'; $env:PIP_NO_CACHE_DIR = '1'
}
if ($AnugaEnv -and -not $QgisEnv) { throw '-AnugaEnv is only used with -QgisEnv' }
if ($QgisEnv) { $QgisEnv = [IO.Path]::GetFullPath($QgisEnv).TrimEnd('\'); if (-not (Test-Path (Join-Path $QgisEnv 'conda-meta'))) { throw "-QgisEnv: $QgisEnv is not a conda env (no conda-meta)" } }
if ($AnugaEnv) { $AnugaEnv = [IO.Path]::GetFullPath($AnugaEnv).TrimEnd('\'); if (-not (Test-Path (Join-Path $AnugaEnv 'conda-meta'))) { throw "-AnugaEnv: $AnugaEnv is not a conda env (no conda-meta)" } }
# -SkipAnuga / -OnlyAnuga (2026-12-02): ndanuga is the biggest env after QGIS and some machines never run the ANUGA
# tier, so it can be left out of an install and added to that install later. The pairs below each ask for two
# different things, so they stop here, before anything is looked at or written.
if ($SkipAnuga -and $OnlyAnuga) { throw '-SkipAnuga and -OnlyAnuga cannot be given together: -SkipAnuga installs everything but ANUGA, -OnlyAnuga adds only ANUGA to a suite installed before. Give one of them.' }
if ($SkipAnuga -and $AnugaEnv) { throw '-SkipAnuga leaves ANUGA out, and -AnugaEnv names an ANUGA env to use: give one of them' }
# -QgisEnv builds no conda env and takes the ANUGA env, if any, from -AnugaEnv as it is. -OnlyAnuga with it would have
# to guess between building ndanuga (in which conda?) and only pointing the profiles at a given env, so it refuses:
# for an install made with -QgisEnv, run that install again with -AnugaEnv DIR.
if ($OnlyAnuga -and $QgisEnv) { throw '-OnlyAnuga builds the ndanuga env in the Miniforge of a suite installed before; it is not combined with -QgisEnv / -AnugaEnv. For an install made with -QgisEnv, run it again with the same options and -AnugaEnv DIR (an ANUGA env you already have).' }
if ($Root) {
  if (-not $Prefix) { $Prefix = Join-Path $Root 'dam-suite' }
  if (-not $QgisProfilesPath) { $QgisProfilesPath = Join-Path $Root 'qgis' }
  if (-not (Test-Path (Join-Path $MiniforgeDir 'Scripts\conda.exe'))) { $MiniforgeDir = Join-Path $Root 'miniforge3' }
  if (-not $AI) { $NoAI = $true }
}
if (-not $Prefix) { $Prefix = if ($env:DAMSUITE_PREFIX) { $env:DAMSUITE_PREFIX } else { Join-Path $env:USERPROFILE 'dam-suite' } }
$Prefix = [IO.Path]::GetFullPath($Prefix)
if (-not $QgisProfilesPath -and $env:DAMSUITE_QGIS_PROFILES_PATH) { $QgisProfilesPath = $env:DAMSUITE_QGIS_PROFILES_PATH }
$ProfilesArg = ''
if ($QgisProfilesPath) {
  $QgisProfilesPath = [IO.Path]::GetFullPath($QgisProfilesPath)
  # QGIS keeps the profiles in <path>\profiles for --profiles-path <path> and QGIS_CUSTOM_CONFIG_PATH
  # (QgsUserProfileManager::resolveProfilesFolder); up to 2026-11-19 this wrote <path>\QGIS3\profiles,
  # which QGIS opened from the launchers never read
  $Profiles = Join-Path $QgisProfilesPath 'profiles'; $ProfilesArg = " --profiles-path `"$QgisProfilesPath`""
} else { $Profiles = Join-Path $env:APPDATA 'QGIS\QGIS3\profiles' }
$DsProfile = $DamSafetyProfile; $DiProfile = $DamitProfile
foreach ($n in @($DsProfile, $DiProfile)) {
  if (-not $n -or $n -match '[\\/:]' -or $n -eq '.' -or $n -eq '..') { throw "profile name '$n' is not a plain folder name" }
}
if ($DsProfile -eq $DiProfile) { throw "the DamSafety and DamIT sets need different profiles (both are '$DsProfile'): their Processing ids clash" }
$DsDir = Join-Path $Profiles $DsProfile; $DiDir = Join-Path $Profiles $DiProfile
$DsPlugins = @('DamSafety_Core','DamSafety_Setup','DamSafety_Data','DamSafety_Screening','DamSafety_Runner','DamSafety_Hazard','DamSafety_HazardLite','DamSafety_PMP','DamSafety_Finder')
$DiPlugins = @('damit_core','damit_catalog','damit_setup','damit_data','damit_screener','damit_runner','damit_hazard','damit_hazardlite','damit_pmp','damit_finder')
$DoDs = -not $NoDamSafety; $DoDi = -not $NoDamIT; $DoCrest = -not $NoCrest
$DoHeim = -not ($NoAI -or $NoHeim); $DoVor = -not ($NoAI -or $NoVor)
$Threads = if ($env:DAMSUITE_THREADS) { $env:DAMSUITE_THREADS } else { [Environment]::ProcessorCount }
$CondaPkgs = Join-Path $Here "offline\conda\$P"

function Say($m)  { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Ok($m)   { Write-Host "  OK  $m" }
function Warn($m) { Write-Host "WARNING: $m" -ForegroundColor Yellow }
function Die($m)  { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }
function Sha($f)  { (Get-FileHash -Algorithm SHA256 -LiteralPath $f).Hash.ToLower() }
function VerOf($d) { $m = Join-Path $d 'metadata.txt'; if (Test-Path $m) { ((Select-String -LiteralPath $m -Pattern '^version=' | Select-Object -First 1).Line -replace '^version=','').Trim() } else { '' } }
function HasText($f, $t) { [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($f)).Contains($t) }
function PkgPath($url) { $parts = $url -split '/'; Join-Path $CondaPkgs "$($parts[-2])\$($parts[-1])" }
function LockLines($f) { Get-Content -LiteralPath $f | Where-Object { $_ -and -not $_.StartsWith('#') } | ForEach-Object { ,($_ -split '\s+') } }
function ExtraLines { LockLines (Join-Path $Here 'locks\extra.lock') | Where-Object { $_[0] -eq $P -and $_[1] -ne 'ollama-pull' } }
# Install test 2026-11-30 (Windows 11, user folder C:\Users\<first> <last>): Miniforge 26.9.4-2's silent installer
# refused %USERPROFILE%\...\miniforge3 ("'Destination Folder' contains 1 space ... Please remove the space", exit 2)
# and the same folder's 8.3 name ("contains the following invalid character: '~'"). The run downloaded all 380
# packages first, then stopped with only "Miniforge did not install to ...". Its folder is now checked first, for
# what the installer refuses: a space or any of ^ % ! = , ( ) (conda/constructor nsis/main.nsi.tmpl) and, after the
# drive letter, any of $ ! & % ^ | { } [ ] < > ~ ` " ' ; ? @ * # : (its UnicodePathTest::SpecialCharPathTest, which
# also catches the ~ of an 8.3 name). Anything else it refuses still stops the install, with its exit code and message.
$CondaDirRefused = "a space, or any of ~ ' & # @ `$ { } [ ] ; `` ^ % ! = , ( )"
function CondaDirProblem($p) {
  if ($p.Contains(' ')) { return 'it has a space' }
  $rest = if ($p -match '^[A-Za-z]:') { $p.Substring(2) } else { $p }
  $bad = @($p.ToCharArray() | Where-Object { '^%!=,()'.Contains([string]$_) }) +
         @($rest.ToCharArray() | Where-Object { '$!&%^|{}[]<>~`"'';?@*#:'.Contains([string]$_) })
  $bad = @($bad | Select-Object -Unique)
  if ($bad.Count) { return ("it has the character(s) {0}" -f (($bad | ForEach-Object { "'$_'" }) -join ' ')) }
  return ''
}
# what to do when Miniforge's folder is refused: the option that decided the folder is the one to change
function MiniforgeHow {
  if ($Sandbox -and -not $env:DAMSUITE_MINIFORGE) { return 'run it again with a sandbox folder that has none, e.g.  install-all-windows.cmd -Sandbox C:\dsuite-sb' }
  if ($Root) { return 'run it again with a -Root folder that has none, e.g.  -Root C:\dsuite-root' }
  if ($env:DAMSUITE_MINIFORGE) { return 'set DAMSUITE_MINIFORGE to a folder that has none, e.g.  set DAMSUITE_MINIFORGE=C:\dsuite\miniforge3  and run it again from that same window' }
  return "in a Command Prompt, run  set DAMSUITE_MINIFORGE=C:\dsuite\miniforge3  and then this installer again from that same window (Miniforge goes there, everything else stays in $Prefix), or install everything in one folder with  install-all-windows.cmd -Sandbox C:\dsuite-sb"
}

if (-not [Environment]::Is64BitOperatingSystem) { Die 'This needs 64-bit Windows.' }

function Find-Conda {
  # -Sandbox builds its envs in its own Miniforge, never in a conda you already have (with -QgisEnv
  # nothing is built, so any conda will do: it only runs the given env)
  if ($Sandbox -and -not $QgisEnv) {
    foreach ($c in @($env:DAMSUITE_CONDA, (Join-Path $MiniforgeDir 'Scripts\conda.exe'))) { if ($c -and (Test-Path $c)) { return $c } }
    return $null
  }
  foreach ($c in @($env:DAMSUITE_CONDA, (Join-Path $MiniforgeDir 'Scripts\conda.exe'),
                   (Join-Path $env:USERPROFILE 'Miniforge3\Scripts\conda.exe'),
                   (Join-Path $env:USERPROFILE 'miniconda3\Scripts\conda.exe'))) {
    if ($c -and (Test-Path $c)) { return $c }
  }
  $g = Get-Command conda.exe -ErrorAction SilentlyContinue
  if ($g) { return $g.Source }
  return $null
}
$Conda = Find-Conda

# ---------------------------------------------------------------------------
if ($Check) {
  Say "dam suite on $P"
  if ($Conda) { $base = (& $Conda info --base).Trim(); Write-Host "  conda: $Conda"
    foreach ($e in 'ndqgis','ndanuga','ndvor','ndheim') { Write-Host ("    env {0}: {1}" -f $e, $(if (Test-Path "$base\envs\$e\conda-meta") {'present'} else {'missing'})) } }
  else { Write-Host '  conda: not found' }
  $lf = Join-Path $Prefix 'bin\lisflood.exe'
  Write-Host ("  LISFLOOD-FP: $lf " + $(if (Test-Path $lf) { if (-not (HasText $lf 'inittm_depth')) {'UNPATCHED'} elseif (HasText $lf 'nd-breach-runner: SGC arrival depth') {'OK (Runner patch with sub-grid channels)'} else {'OK (Runner patch present; no sub-grid channels in this build)'} } else {'missing'}))
  Write-Host "  DamSafety profile ($DsProfile):"; foreach ($p in $DsPlugins) { $d = Join-Path $DsDir "python\plugins\$p"; Write-Host ("    $p " + $(if (Test-Path $d) { VerOf $d } else { 'missing' })) }
  Write-Host "  DamIT profile ($DiProfile):";     foreach ($p in $DiPlugins) { $d = Join-Path $DiDir "python\plugins\$p"; Write-Host ("    $p " + $(if (Test-Path $d) { VerOf $d } else { 'missing' })) }
  $inst = Join-Path $Prefix 'INSTALLED.txt'; if (Test-Path $inst) { Write-Host ''; Get-Content $inst }
  exit 0
}

# -OnlyAnuga adds ANUGA to a suite installed here before (e.g. with -SkipAnuga), found by the same -Prefix / -Sandbox
# / -Root / -QgisProfilesPath / profile options. It installs nothing else (no Miniforge, no ndqgis, no plugins), so
# without that install there is nothing to add ANUGA to: it stops here, before anything is downloaded or written
# (not even the log folder). $AnugaTargets: the profiles whose Runner gets the ANUGA setting, with their launcher.
$AnugaTargets = @()
if ($OnlyAnuga) {
  $again = "Install the suite there first (the same options without -OnlyAnuga; add -SkipAnuga to leave ANUGA out), then run -OnlyAnuga again with the same options."
  if (-not $Conda) { Die "-OnlyAnuga adds ANUGA to an installed dam suite, and no conda (Miniforge) was found$(if ($Sandbox -and -not $env:DAMSUITE_CONDA) { " in $MiniforgeDir" }). $again" }
  $base0 = (& $Conda info --base).Trim()
  if (-not (Test-Path (Join-Path $base0 'envs\ndqgis\conda-meta'))) {
    Die "-OnlyAnuga: the conda $Conda has no ndqgis env ($base0\envs\ndqgis), so the dam suite is not installed with it (ndanuga goes next to ndqgis, and the QGIS settings are written with it). $again" }
  foreach ($t in @(@($DoDs, 'damsafety', $DsProfile, $DsDir, 'DamSafety_Runner', 'open-damsafety-qgis.cmd'),
                   @($DoDi, 'damit', $DiProfile, $DiDir, 'damit_runner', 'open-damit-qgis.cmd'))) {
    if ($t[0] -and (Test-Path (Join-Path $t[3] "python\plugins\$($t[4])"))) { $AnugaTargets += ,$t }
  }
  if ($AnugaTargets.Count -eq 0) {
    Die "-OnlyAnuga: no Runner plugin is installed in profile '$DsProfile' or '$DiProfile' under $Profiles, so there is no ANUGA setting to point. $again" }
}

New-Item -ItemType Directory -Force -Path (Join-Path $Prefix 'logs') | Out-Null
$Log =Join-Path $Prefix ("logs\install_{0}.log" -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
Start-Transcript -Path $Log | Out-Null
Say "$Stamp on $P.  Log: $Log"

# Install test 2026-11-21 (install-all.sh, the same here): run from a git checkout of damit, which has no plugins\
# folder, every plugin was "no zip for ..." and the install still ended "Done, with warnings". A set with no zips now
# stops here, before anything is installed.
function Assert-Zips($zipDir, $what, $hint) {
  $z = @(Get-ChildItem -LiteralPath $zipDir -Filter '*_*.zip' -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '_[0-9]' })
  if ($z.Count -eq 0) { Die "no $what plugin zips in $zipDir, so nothing would be installed. $hint" }
}
$IsCheckout = (Test-Path (Join-Path $Here '..\scripts\package_plugins.py')) -and (Test-Path (Join-Path $Here '..\damit_core'))
# (-OnlyAnuga installs no plugin, so it needs no zips)
if ($DoDs -and -not $OnlyAnuga) { Assert-Zips (Join-Path $Here 'plugins\damsafety') 'DamSafety' ("They come only in a package made by tools/make_package.sh (from DWR_Plugins)$(if ($IsCheckout) {'; this is a git checkout of damit'}). To install the DamIT plugins only, add -NoDamSafety.") }
if ($DoDi -and -not $OnlyAnuga) { Assert-Zips (Join-Path $Here 'plugins\damit') 'DamIT' 'Use a package made by tools/make_package.sh, or from a git checkout of damit run:  python scripts\package_plugins.py suite_install\plugins\damit' }

# Miniforge's folder, before the download (see CondaDirProblem): only when it is to be installed here
if (-not $Conda -and -not $QgisEnv) {
  $why = CondaDirProblem $MiniforgeDir
  if ($why) {
    Die "Miniforge (conda) cannot be installed to $MiniforgeDir because $why. Its installer refuses a folder with $CondaDirRefused (so the short 8.3 name, with its ~, does not help). Nothing has been downloaded or installed. To go on, $(MiniforgeHow)."
  }
}

# ---------------------------------------------------------------------------
# 1. offline files: use them, or fetch what is missing (pinned + sha256-checked)
# ---------------------------------------------------------------------------
$Roles = @('ndqgis','ndanuga'); if ($DoHeim -or $DoVor) { $Roles += 'ndvor' }
if ($SkipAnuga) { $Roles = @($Roles | Where-Object { $_ -ne 'ndanuga' }) }   # -SkipAnuga: none of its packages
if ($OnlyAnuga) { $Roles = @('ndanuga') }  # -OnlyAnuga: its packages only (Miniforge and the rest are there already)
if ($QgisEnv) { $Roles = @() }          # -QgisEnv: no conda env is built, so no package is needed
# 2026-11-18: name the missing files, not only count them (the local AIs' Ollama installer is in
# damit_ai\offline\, so a copy of offline\ alone from an older package folder leaves it behind)
$missing = @()
foreach ($r in $Roles) {
  foreach ($l in (LockLines (Join-Path $Here "locks\$P\$r.lock"))) {
    $f = PkgPath $l[0]
    if (-not (Test-Path $f)) { $missing += $f.Substring($Here.Length).TrimStart('\') } } }
foreach ($l in ExtraLines) {
  if ($OnlyAnuga) { continue }          # Miniforge, Ollama: not used to add ANUGA
  if ($QgisEnv -and ($l[1] -eq 'miniforge' -or ($l[1] -eq 'ollama' -and -not ($DoHeim -or $DoVor)))) { continue }
  if (-not (Test-Path (Join-Path $Here $l[2]))) { $missing += $l[2] } }
$miss = $missing.Count
if ($miss -gt 0) {
  Say "Missing ($miss):"
  $missing | Select-Object -First 20 | ForEach-Object { Write-Host "  $_" }
  if ($miss -gt 20) { Write-Host "  ... and $($miss - 20) more" }
  if ($Offline) { Die "$miss file(s) are missing (listed above) and -Offline was given. Unzip offline-$P.zip here, copy them (offline\ AND damit_ai\offline\) from an older package folder, or run download-all-windows.cmd (it fetches only what is missing)" }
  Say "$miss file(s) not in offline\ yet: fetching them (pinned, sha256-checked)."
  $dl = @{ Platform = $P; NoModels = $true }; if (-not $DoVor) { $dl.NoLibrary = $true }
  # -SkipAnuga / -OnlyAnuga: download-all fetches only the envs in $Roles (so never ndanuga's packages with
  # -SkipAnuga), and with -OnlyAnuga none of the other installers or the library either
  if ($SkipAnuga -or $OnlyAnuga) { $dl.Envs = $Roles }
  if ($OnlyAnuga) { $dl.NoExtras = $true; $dl.NoLibrary = $true }
  & (Join-Path $Here 'download-all-windows.ps1') @dl
  if (-not $?) { Warn 'download-all reported problems (continuing; checked below)' }
} else { Ok 'every installer file is in offline\ (nothing will be downloaded)' }

# ---------------------------------------------------------------------------
# 2. conda (Miniforge 26.9.4-2 from offline\miniforge, sha256-checked, just for you)
# ---------------------------------------------------------------------------
if ($QgisEnv -and -not $Conda) { Die '-QgisEnv needs a conda (Miniforge) for the launchers, and none was found (set DAMSUITE_CONDA to its conda.exe)' }
if (-not $Conda) {
  $mf = ExtraLines | Where-Object { $_[1] -eq 'miniforge' } | Select-Object -First 1
  $exe = Join-Path $Here $mf[2]
  if (-not (Test-Path $exe)) { Die "No conda found and no Miniforge installer at $exe" }
  if ((Sha $exe) -ne $mf[4]) { Die "Miniforge installer failed its sha256 check: $exe" }
  Say "Installing Miniforge (checked) to $MiniforgeDir (just for you, not on PATH)"
  $mfArgs = @('/InstallationType=JustMe','/RegisterPython=0','/AddToPath=0','/S')
  if ($Sandbox) { $mfArgs += @('/NoRegistry=1','/NoShortcuts=1') }   # no uninstall entry or Start-menu items outside it
  # 2026-11-30: in this window, so its own error lines show here, and its exit code is read (it was only the folder)
  $mfp = Start-Process -FilePath $exe -ArgumentList ($mfArgs + "/D=$MiniforgeDir") -NoNewWindow -PassThru
  $null = $mfp.Handle; $mfp.WaitForExit()
  $Conda = Join-Path $MiniforgeDir 'Scripts\conda.exe'
  if ($mfp.ExitCode -ne 0 -or -not (Test-Path $Conda)) {
    Die "Miniforge's installer ended with exit code $($mfp.ExitCode) and did not install to $MiniforgeDir (its own message, if it gave one, is above in this window). It refuses a folder with $CondaDirRefused. To go on, $(MiniforgeHow)." }
} else { Ok "conda: $Conda" }
$CondaBase = (& $Conda info --base).Trim()
# envs are built with mamba (in every Miniforge): it installs the locked file:/// packages offline,
# which conda 26 itself refuses
$Mamba = @("$CondaBase\Library\bin\mamba.exe", "$CondaBase\Scripts\mamba.exe", "$CondaBase\condabin\mamba.bat") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Mamba) { Die "no mamba in $CondaBase (install Miniforge, or set DAMSUITE_CONDA to a Miniforge conda.exe)" }
$CondaBat = Join-Path $CondaBase 'condabin\conda.bat'
function EnvPrefix($n) {
  # -Sandbox: the local AIs' envs live with the AIs, in DIR\local-ai\envs (the AI installer looks there)
  if ($Sandbox -and ($n -eq 'ndvor' -or $n -eq 'ndheim')) { return (Join-Path $Sandbox "local-ai\envs\$n") }
  if ($n -eq 'ndqgis' -and $QgisEnv) { return $QgisEnv }
  Join-Path $CondaBase "envs\$n" }

# Install test 2026-11-30 (Windows 11, long paths off): mamba unpacks a package given as a file:/// URL into
# <package cache>\file\<the package file's whole folder path>\<name-version-build>\..., so the cache folder and the
# offline folder are both inside every unpacked file's path. With the cache in C:\dsuite-test-20261130\sb2\conda-pkgs
# and the offline folder under C:\dsuite-test-20261130\pkg\dam-suite-desk-2026-11-30, draco and qt-main headers
# reached 283 characters; Windows stops at 260, mamba said only "Package cache error", and the install stopped after
# 38 minutes (then crashed on the missing ndanuga python.exe). A package's own part (its name-version-build folder
# and longest file inside) is up to about $PkgOwnMax characters. When that route would pass $PkgPathMax, the packages
# are put in the cache under their own file names instead and installed by their conda-forge URLs (--offline: nothing
# is downloaded), which mamba unpacks into <package cache>\<name-version-build>, as for any conda-forge install.
# DAMSUITE_PKG_ROUTE=file or cache picks one route.
$PkgOwnMax = 160; $PkgPathMax = 250
function LongPathsOn {
  try { (Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name LongPathsEnabled -ErrorAction Stop).LongPathsEnabled -eq 1 }
  catch { $false }
}
function PkgCacheDir { if ($env:CONDA_PKGS_DIRS) { ($env:CONDA_PKGS_DIRS -split ';')[0].TrimEnd('\') } else { Join-Path $CondaBase 'pkgs' } }
# the longest unpacked path each route makes: <cache>\file\<offline folder>\noarch\<package>, or <cache>\<package>
function FileRouteLength($cache, $offline) { $cache.TrimEnd('\').Length + '\file\'.Length + $offline.TrimEnd('\').Length + '\noarch\'.Length + $PkgOwnMax }
function CacheRouteLength($cache) { $cache.TrimEnd('\').Length + 1 + $PkgOwnMax }
function PkgRoute($cache, $offline, $longOn) {
  if ($env:DAMSUITE_PKG_ROUTE -eq 'file' -or $env:DAMSUITE_PKG_ROUTE -eq 'cache') { return $env:DAMSUITE_PKG_ROUTE }
  if ($longOn -or (FileRouteLength $cache $offline) -le $PkgPathMax) { return 'file' }
  return 'cache'
}
function SeedPkg($src, $dst) {
  # the package under its own file name in the cache: a hard link (same drive, no copy), else a copy
  if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
  try { $null = New-Item -ItemType HardLink -Path $dst -Value $src -ErrorAction Stop }
  catch { Copy-Item -LiteralPath $src -Destination $dst -Force }
}

function Make-Env($name, $role) {
  if (Test-Path (Join-Path (EnvPrefix $name) 'conda-meta')) { Ok "conda env $name already exists (kept)"; return $true }
  if ($QgisEnv) { Warn "-QgisEnv: conda env $name is not built (no env is built with -QgisEnv)"; return $false }
  $lock = Join-Path $Here "locks\$P\$role.lock"
  if (-not (Test-Path $lock)) { Warn "no lock for $role"; return $false }
  $spec = New-Object System.Collections.Generic.List[string]; $spec.Add('@EXPLICIT')
  if ($PkgRoute -eq 'cache') { $null = New-Item -ItemType Directory -Force -Path $PkgCache }
  foreach ($l in (LockLines $lock)) {
    $f = PkgPath $l[0]
    if (-not (Test-Path $f) -or (Sha $f) -ne $l[1]) { Warn "package missing or bad sha256: $(Split-Path $f -Leaf)"; return $false }
    if ($PkgRoute -eq 'cache') {
      $c = Join-Path $PkgCache (Split-Path $f -Leaf)
      if (-not (Test-Path -LiteralPath $c) -or (Sha $c) -ne $l[1]) { SeedPkg $f $c }
      $spec.Add("$($l[0])#$($l[2])")  # the conda-forge URL: mamba finds the file in its cache and downloads nothing
    } else {
      $u = ([Uri]$f).AbsoluteUri       # file:///C:/Users/... (spaces encoded)
      $spec.Add("$u#$($l[2])")
    }
  }
  $tmp = Join-Path $env:TEMP "damsuite-$name.txt"
  [IO.File]::WriteAllLines($tmp, $spec)
  Say "Creating conda env $name from $($spec.Count - 1) local packages (no download)"
  # -Sandbox: mamba's home is the sandbox while it runs (it rewrites ~\.conda\environments.txt otherwise)
  $keep = @{ USERPROFILE = $env:USERPROFILE; HOME = $env:HOME }
  if ($Sandbox) { $env:USERPROFILE = Join-Path $Sandbox '.home'; $env:HOME = $env:USERPROFILE }
  # mamba's output goes to the window, not into this function's result: a PowerShell function returns everything its
  # commands write, so the result held mamba's lines too and `-not (Make-Env ...)` was false even when mamba
  # failed (install test 2026-11-30: no stop at ndqgis, a crash later at ndanuga's missing python.exe)
  try { & $Mamba create -y --offline -p (EnvPrefix $name) --file $tmp | Out-Host; $code = $LASTEXITCODE }
  finally { $env:USERPROFILE = $keep.USERPROFILE; $env:HOME = $keep.HOME }
  Remove-Item $tmp -ErrorAction SilentlyContinue
  if ($code -eq 0) { return $true }
  Warn "mamba could not build conda env $name (exit code $code; its own message is above)"
  # a half-built env would be kept as 'already exists' by the next run: this call made it, so it goes
  if (Test-Path (EnvPrefix $name)) { Remove-Item -Recurse -Force (EnvPrefix $name) -ErrorAction SilentlyContinue }
  return $false
}

Say 'Conda environments'
$PkgCache = PkgCacheDir; $LongOn = LongPathsOn
$PkgRoute = PkgRoute $PkgCache $CondaPkgs $LongOn
if ($PkgRoute -eq 'cache' -and -not $LongOn -and (CacheRouteLength $PkgCache) -gt 258) {
  Die "the conda package cache $PkgCache is too long a path: unpacked files would pass Windows' 260-character limit (long paths are off). Nothing was built. Run it again with a shorter folder, e.g.  install-all-windows.cmd -Sandbox C:\ds\s, or turn on Windows long paths (an administrator: LongPathsEnabled = 1)." }
if ($PkgRoute -eq 'cache') {
  Ok "packages go into $PkgCache under their own names ($((FileRouteLength $PkgCache $CondaPkgs)) characters by the file route; Windows long paths are off)"
} else { Ok "packages are installed from $CondaPkgs" }
if ($OnlyAnuga) { Ok "conda env ndqgis: $(EnvPrefix 'ndqgis') (-OnlyAnuga: kept as it is)" }
elseif (-not (Make-Env 'ndqgis' 'ndqgis')) { Die 'the QGIS env could not be built' }
if ($QgisEnv) { Ok "QGIS env: $QgisEnv (-QgisEnv: used as it is, nothing built)" }
if ($SkipAnuga) {
  # -SkipAnuga: no ndanuga env (none of its packages were fetched in step 1), and no ANUGA python goes into the
  # profiles or launchers, the same as -QgisEnv without -AnugaEnv: the Runners' ANUGA tier is off until -OnlyAnuga
  $AnugaPy = ''; Ok 'ANUGA skipped (-SkipAnuga): no ndanuga env is built; add it later with -OnlyAnuga'
} elseif ($QgisEnv) {
  $AnugaPy = if ($AnugaEnv) { Join-Path $AnugaEnv 'python.exe' } else { Warn '-QgisEnv without -AnugaEnv: ANUGA tier off'; '' }
} else {
$AnugaPy = Join-Path (EnvPrefix 'ndanuga') 'python.exe'
if (-not (Make-Env 'ndanuga' 'ndanuga')) {
  # -OnlyAnuga is here for this env alone: its failure is the run's failure (nothing has been changed yet)
  if ($OnlyAnuga) { Die 'the ANUGA env could not be built (see above); the installed suite was not changed' }
  Warn 'the ANUGA env could not be built: the ANUGA tier will be off'; $AnugaPy = '' }
}
if ($AnugaPy) {
  & $AnugaPy -c "import anuga, gmsh" *> $null
  if ($LASTEXITCODE -ne 0) {
    if ($OnlyAnuga) { Die "anuga/gmsh do not import in $AnugaPy; the installed suite was not changed" }
    Warn 'anuga/gmsh do not import: ANUGA tier off'; $AnugaPy = '' }
}
# the ndqgis python with what its activation sets (not `conda run`: it mangles paths with spaces)
$QP = EnvPrefix 'ndqgis'
function QPy {
  $save = @{}; foreach ($k in 'PATH','PYTHONPATH','QGIS_PREFIX_PATH','QT_PLUGIN_PATH','PROJ_DATA','GDAL_DATA','QT_QPA_PLATFORM') { $save[$k] = [Environment]::GetEnvironmentVariable($k) }
  $env:PATH = "$QP;$QP\Library\mingw-w64\bin;$QP\Library\usr\bin;$QP\Library\bin;$QP\Scripts;$QP\bin;$env:PATH"
  $env:PYTHONPATH = "$QP\Library\python;$QP\Library\python\plugins"
  $env:QGIS_PREFIX_PATH = "$QP\Library"; $env:QT_PLUGIN_PATH = "$QP\Library\plugins;$QP\Library\qtplugins"
  $env:PROJ_DATA = "$QP\Library\share\proj"; $env:GDAL_DATA = "$QP\Library\share\gdal"; $env:QT_QPA_PLATFORM = 'offscreen'
  try { & (Join-Path $QP 'python.exe') @args } finally { foreach ($k in $save.Keys) { [Environment]::SetEnvironmentVariable($k, $save[$k]) } }
}
QPy -c "import qgis.core" | Out-Null
if ($LASTEXITCODE -ne 0) { Die 'QGIS does not import in env ndqgis (see the log)' }

# ---------------------------------------------------------------------------
# -OnlyAnuga: point the installed suite at the new env, as a full install would, and stop
# ---------------------------------------------------------------------------
# Only the ANUGA keys a full install writes (Write-Settings below) are set; the plugins, LISFLOOD-FP path, threads and
# everything else in the profiles stay as they are. The launchers get their NDBREACH_ANUGA_PYTHON line rewritten in
# place (an install with ANUGA off wrote it empty), and INSTALLED.txt's ANUGA entry is updated.
if ($OnlyAnuga) {
  Say "ANUGA -> the installed suite ($AnugaPy)"
  $AnugaSettingsPy = Join-Path $env:TEMP 'damsuite_anuga_settings.py'
  @'
import sys
from qgis.PyQt.QtCore import QSettings
ini, which, anuga = sys.argv[1:4]
s = QSettings(ini, QSettings.IniFormat)
s.setValue("Processing/Configuration/NDBREACH_ANUGA_PYTHON", anuga)
if which == "damsafety":
    s.setValue("ndsuite/anuga_python", anuga)
s.sync()
print("  wrote", ini)
'@ | Set-Content -LiteralPath $AnugaSettingsPy -Encoding ASCII
  foreach ($t in $AnugaTargets) {
    $ini = Join-Path $t[3] 'QGIS\QGIS3.ini'
    New-Item -ItemType Directory -Force -Path (Split-Path $ini) | Out-Null
    QPy $AnugaSettingsPy $ini $t[1] "$AnugaPy"
    if ($LASTEXITCODE -ne 0) { Die "could not write the ANUGA setting to $ini (see above)" }
    $lf = Join-Path $Prefix $t[5]
    if (Test-Path -LiteralPath $lf) {
      $lines = foreach ($x in [IO.File]::ReadAllLines($lf)) { if ($x -like 'set "NDBREACH_ANUGA_PYTHON=*') { "set `"NDBREACH_ANUGA_PYTHON=$AnugaPy`"" } else { $x } }
      [IO.File]::WriteAllLines($lf, [string[]]$lines); Ok "$lf (NDBREACH_ANUGA_PYTHON)"
    } else { Warn "no launcher ${lf}: profile '$($t[2])' has the ANUGA setting, but QGIS opened another way gets no NDBREACH_ANUGA_PYTHON" }
  }
  Remove-Item $AnugaSettingsPy -ErrorAction SilentlyContinue
  $av = (& $AnugaPy -c "import anuga,gmsh;print(anuga.__version__,'| gmsh',gmsh.__version__)" 2>$null | Select-Object -Last 1)
  $inst = Join-Path $Prefix 'INSTALLED.txt'
  if (Test-Path -LiteralPath $inst) {
    $rec = @(Get-Content -LiteralPath $inst | Where-Object { $_ -notmatch '^  ANUGA skipped \(-SkipAnuga\)' } |
             ForEach-Object { $_ -replace '\| ANUGA python [^|]*\|', "| ANUGA python $AnugaPy |" })
    $rec += "  ANUGA added by $Stamp (-OnlyAnuga) on $(Get-Date): $AnugaPy"
    $rec | Set-Content -LiteralPath $inst
  }
  Say "Done: ANUGA $av added to profile(s) $(($AnugaTargets | ForEach-Object { "'$($_[2])'" }) -join ' and ')."
  Write-Host "  ANUGA python: $AnugaPy"
  Write-Host '  Close QGIS if it is open, and open it again with its launcher so the Runner picks up the setting.'
  Write-Host "  Check later:  install-all-windows.cmd -Check"
  Stop-Transcript | Out-Null
  exit 0
}

# ---------------------------------------------------------------------------
# 3. plugins (Core first)
# ---------------------------------------------------------------------------
function Install-Set($profileDir, $zipDir, $names) {
  $dest = Join-Path $profileDir 'python\plugins'; New-Item -ItemType Directory -Force -Path $dest | Out-Null
  foreach ($p in $names) {
    $z = Get-ChildItem -LiteralPath $zipDir -Filter "$($p)_*.zip" | Where-Object { $_.Name -match "^$([regex]::Escape($p))_[0-9]" } | Select-Object -First 1
    if (-not $z) { Warn "no zip for $p in $zipDir"; continue }
    $t = Join-Path $dest $p; if (Test-Path $t) { Remove-Item -Recurse -Force $t }
    Expand-Archive -LiteralPath $z.FullName -DestinationPath $dest -Force
    Write-Host ("    {0,-22} {1}" -f $p, (VerOf $t))
  }
}
if ($DoDs) { Say "DamSafety plugins -> profile '$DsProfile' (DamSafety Core first)"; Install-Set $DsDir (Join-Path $Here 'plugins\damsafety') $DsPlugins }
if ($DoDi) { Say "DamIT plugins -> profile '$DiProfile' (DamIT Core and Catalog first)"; Install-Set $DiDir (Join-Path $Here 'plugins\damit') $DiPlugins }

# ---------------------------------------------------------------------------
# 4. LISFLOOD-FP 8.3 + Runner patch (static build, no DLLs)
# ---------------------------------------------------------------------------
$Lisflood = ''
if ($SkipLisflood) { Warn 'LISFLOOD-FP skipped (-SkipLisflood): the Runners use their built-in engine' }
else {
  $src = Join-Path $Here 'lisflood\windows-x64\lisflood.exe'
  $dst = Join-Path $Prefix 'bin\lisflood.exe'
  New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
  if (Test-Path $src) { Copy-Item -Force $src $dst }
  if ((Test-Path $dst) -and (HasText $dst 'inittm_depth')) {
    $banner = (& $dst -version 2>&1 | Out-String)
    if ($banner -match 'LISFLOOD') { $Lisflood = $dst; Ok "LISFLOOD-FP: $dst (Runner patch present)" }
    else { Warn "lisflood.exe does not run here: $banner" }
  } else { Warn 'no patched lisflood.exe in this package: the Runners use their built-in engine' }
}

# ---------------------------------------------------------------------------
# 5. Absaraka folder, settings, launchers
# ---------------------------------------------------------------------------
$Run = Join-Path $Prefix 'absaraka-run'
$abs = Join-Path $Here 'absaraka'
if (Test-Path $abs) {
  Get-ChildItem -LiteralPath $abs -Recurse -File | ForEach-Object {
    $rel = $_.FullName.Substring($abs.Length).TrimStart('\')
    $t = Join-Path $Run $rel
    if (-not (Test-Path $t)) { New-Item -ItemType Directory -Force -Path (Split-Path $t) | Out-Null; Copy-Item $_.FullName $t }
  }
  New-Item -ItemType Directory -Force -Path (Join-Path $Run 'work') | Out-Null
}

# The DamSafety Dams folder (results) is DamSafety's own default ~\DamSafety\Dams (with -Sandbox, the
# sandbox's DamSafety\Dams), not the Absaraka sample folder above. DAMSUITE_DAMS_FOLDER overrides it
# (~ and relative paths are made absolute, as QGIS needs).
if ($env:DAMSUITE_DAMS_FOLDER) {
  $DamsFolder = $env:DAMSUITE_DAMS_FOLDER -replace '^~(?=$|[\\/])', $env:USERPROFILE
  $DamsFolder = [IO.Path]::GetFullPath($DamsFolder)
} elseif ($Sandbox) { $DamsFolder = Join-Path (Join-Path $Sandbox 'DamSafety') 'Dams' }
else { $DamsFolder = Join-Path (Join-Path $env:USERPROFILE 'DamSafety') 'Dams' }
New-Item -ItemType Directory -Force -Path $DamsFolder | Out-Null

$SettingsPy = Join-Path $env:TEMP 'damsuite_settings.py'
@'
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
'@ | Set-Content -LiteralPath $SettingsPy -Encoding ASCII

function Write-Settings($profileDir, $which, $names) {
  # Windows: Qt names the folder after the organisation name (QGIS); only macOS uses qgis.org
  $ini = Join-Path $profileDir 'QGIS\QGIS3.ini'
  New-Item -ItemType Directory -Force -Path (Split-Path $ini) | Out-Null
  QPy $SettingsPy $ini $which "$AnugaPy" "$Lisflood" "$Threads" $DamsFolder $Stamp @names
}
function Make-Launcher($file, $profile) {
  $lines = @(
    '@echo off',
    "rem QGIS 3.34 (conda env ndqgis) in profile '$profile'. Written by $Stamp.",
    "call `"$CondaBat`" activate `"$QP`"",
    'set NDBREACH_ANUGA_MESHER=gmsh',
    "set `"NDBREACH_ANUGA_PYTHON=$AnugaPy`"",
    "set `"NDBREACH_LISFLOOD=$Lisflood`"")
  # -Sandbox: anything QGIS starts (a plugin's qgis_process, DamIT Desk) stays in the sandbox's profiles too
  if ($Sandbox) { $lines += "set `"QGIS_CUSTOM_CONFIG_PATH=$QgisProfilesPath`"" }
  $lines += @(
    "start `"`" `"%CONDA_PREFIX%\Library\bin\qgis.exe`" --profile $profile$ProfilesArg %*")
  [IO.File]::WriteAllLines($file, $lines)
  if (-not $NoShortcuts) {
    try {
      $ws = New-Object -ComObject WScript.Shell
      $lnk = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) "QGIS $profile.lnk"))
      $lnk.TargetPath = $file; $lnk.WorkingDirectory = $Prefix; $lnk.WindowStyle = 7
      $ico = Join-Path (EnvPrefix 'ndqgis') 'Library\icons\qgis.ico'; if (Test-Path $ico) { $lnk.IconLocation = $ico }
      $lnk.Save()
    } catch { Warn "could not make the Desktop shortcut for $profile" }
  }
}
# build-offline-pack.cmd [folder]: the DamSafety offline pack without opening QGIS (default folder
# %USERPROFILE%\ND_Suite_Data). A stopped build picks up where it left off; when it finishes the
# folder becomes the suite data folder (~\.ndsuite\config.json, read when the profile has none).
function Make-PackBuilder($file) {
  $lines = @(
    '@echo off',
    "rem DamSafety offline pack (conda env ndqgis, profile '$DsProfile'). Written by $Stamp.",
    "call `"$CondaBat`" activate `"$QP`" || exit /b 1",
    $(if ($Sandbox) { "set `"OUT=$Sandbox\ND_Suite_Data`"" } else { 'set "OUT=%USERPROFILE%\ND_Suite_Data"' }),
    'if not "%~1"=="" set "OUT=%~f1"',
    'if "%OUT:~-1%"=="\" set "OUT=%OUT%."',
    "pushd `"$DsDir\python\plugins`" || exit /b 1",
    'set PYTHONUNBUFFERED=1',
    'echo Building the offline pack in %OUT% (a stopped build picks up where it left off)',
    'python -m DamSafety_Data.pack_build --out "%OUT%" || exit /b 1',
    # adopt_folder writes ~\.ndsuite\config.json, outside a sandbox: there the folder is only reported
    $(if ($Sandbox) { 'echo Pack built in %OUT%. Sandbox: pick it as the data folder in DamSafety Setup.' }
      else { 'python -c "import sys, DamSafety_Core.damsuite.suitedata as S; S._qsettings = lambda: None; print(S.adopt_folder(sys.argv[1]))" "%OUT%"' }))
  [IO.File]::WriteAllLines($file, $lines)
}
Say 'Settings and launchers'
if ($DoDs) { Write-Settings $DsDir 'damsafety' $DsPlugins; Make-Launcher (Join-Path $Prefix 'open-damsafety-qgis.cmd') $DsProfile
             Make-PackBuilder (Join-Path $Prefix 'build-offline-pack.cmd') }
if ($DoDi) { Write-Settings $DiDir 'damit' $DiPlugins;     Make-Launcher (Join-Path $Prefix 'open-damit-qgis.cmd') $DiProfile }

# QgisProcessProfile <profile> <profile dir>: the line a qgis_process launcher needs so DamIT Desk's Report
# step finds that profile's plugins. qgis_process (3.34) has no profile option and always loads the
# profile named "default" under QGIS_CUSTOM_CONFIG_PATH, so the launcher points that at
# <prefix>\qgis-process\<profile>, whose profiles\default is a junction to the real profile (a
# junction needs no admin rights; `rmdir` removes only the junction, never the profile).
function QgisProcessProfile($profile, $dir) {
  if (-not (Test-Path $dir)) { return 'rem (no QGIS profile folder yet for ' + $profile + ')' }
  $root = Join-Path $Prefix "qgis-process\$profile"
  $link = Join-Path $root 'profiles\default'
  New-Item -ItemType Directory -Force -Path (Join-Path $root 'profiles') | Out-Null
  $old = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
  if ($old) {
    # A real folder there is a profile qgis_process made itself when the junction was missing: keep it.
    if ($old.Attributes -band [IO.FileAttributes]::ReparsePoint) { cmd /c rmdir "`"$link`"" | Out-Null }
    else { Rename-Item -LiteralPath $link -NewName ('default.bak-' + (Get-Date -Format 'yyyyMMddHHmmss')) }
  }
  cmd /c mklink /J "`"$link`"" "`"$dir`"" | Out-Null
  $made = Get-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue
  if (-not $made -or -not ($made.Attributes -band [IO.FileAttributes]::ReparsePoint) -or -not (Test-Path (Join-Path $link 'python'))) {
    Warn "could not link ${link} -> ${dir}: DamIT Desk's Report step will not find the $profile plugins"
    return "rem QGIS_CUSTOM_CONFIG_PATH not set: the junction $link was not made"
  }
  return "set `"QGIS_CUSTOM_CONFIG_PATH=$root`""
}
# DamIT Desk (nickdbendickson/damit-desk; PierreD, 2026-11-22: the one desk, with a United States and a North Dakota
# profile; DamIT Crest and the North Dakota Crest desk retire into it). It runs on the ndqgis env and opens in the
# browser. Each profile hands off to its own plugin set in its own QGIS profile: US -> the DamIT plugins through
# qgis-process-damit.cmd, ND -> the DWR DamSafety plugins through qgis-process-damsafety.cmd. Both are written here
# (outside -Sandbox too) and the desk is told where they are (DAMSUITE_PREFIX, DAMIT_ND_QGIS_PROCESS), so the desk
# process sets no QGIS_CUSTOM_CONFIG_PATH and can switch profiles in Settings. open-damit-desk.cmd opens it in the
# US profile, open-damit-desk-nd.cmd in ND. damit_catalog\handoff.py (the US profile's NID-ID rule) is refreshed from
# the Catalog plugin zip we just installed, so the rule always matches the plugin.
$DeskSrc = Join-Path $Here 'damit_desk'
if ($DoCrest -and (Test-Path (Join-Path $DeskSrc 'app\desktop\run.py'))) {
  Say "DamIT Desk -> $Prefix\damit_desk"
  $DeskDir = Join-Path $Prefix 'damit_desk'
  if (Test-Path $DeskDir) { Remove-Item -Recurse -Force $DeskDir }
  New-Item -ItemType Directory -Force -Path $DeskDir | Out-Null
  Copy-Item -Recurse -Force (Join-Path $DeskSrc '*') $DeskDir
  $CatZip = Get-ChildItem (Join-Path $Here 'plugins\damit') -Filter 'damit_catalog_*.zip' -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($CatZip) {
    $ho = Join-Path $DeskDir 'damit_catalog\handoff.py'
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zf = [System.IO.Compression.ZipFile]::OpenRead($CatZip.FullName)
    try {
      $ent = $zf.Entries | Where-Object { $_.FullName -eq 'damit_catalog/handoff.py' } | Select-Object -First 1
      if ($ent) { [System.IO.Compression.ZipFileExtensions]::ExtractToFile($ent, $ho, $true) }
    } finally { $zf.Dispose() }
  }
  foreach ($s in @(@($DoDs, 'damsafety', $DsProfile, $DsDir), @($DoDi, 'damit', $DiProfile, $DiDir))) {
    if (-not $s[0]) { continue }
    $f = Join-Path $Prefix "qgis-process-$($s[1]).cmd"
    @('@echo off', "call `"$CondaBat`" activate `"$QP`" || exit /b 1",
      (QgisProcessProfile $s[2] $s[3]),
      "set `"NDBREACH_LISFLOOD=$Lisflood`"", "qgis_process %*") | Set-Content $f -Encoding ASCII
  }
  foreach ($deskP in @('us', 'nd')) {
    $cl = Join-Path $Prefix ($(if ($deskP -eq 'nd') { 'open-damit-desk-nd.cmd' } else { 'open-damit-desk.cmd' }))
    @("@echo off", "rem DamIT Desk, $deskP profile (conda env ndqgis). Written by $Stamp.",
      "call `"$CondaBat`" activate `"$QP`" || exit /b 1",
      "set `"DAMSUITE_PREFIX=$Prefix`"", "set `"DAMIT_ND_QGIS_PROCESS=$Prefix\qgis-process-damsafety.cmd`"",
      "set `"DAMIT_DESK_PROFILE=$deskP`"",
      "cd /d `"$DeskDir\app\desktop`"", "python run.py %*") | Set-Content $cl -Encoding ASCII
  }
  # the two desks it replaces: their launchers go, so an old desk is not opened by mistake
  foreach ($old in @('open-damit-crest.cmd', 'open-nd-crest.cmd')) { Remove-Item (Join-Path $Prefix $old) -ErrorAction SilentlyContinue }
  foreach ($old in @('damit_crest', 'nd_crest')) {
    if (Test-Path (Join-Path $Prefix $old)) { Warn "$Prefix\$old is the retired desk it replaces; delete it when you no longer need it" }
  }
  Ok "DamIT Desk (open: $Prefix\open-damit-desk.cmd, North Dakota: $Prefix\open-damit-desk-nd.cmd)"
} elseif ($DoCrest) {
  Warn "no damit_desk\ in the package (make_package.sh --desk <damit-desk checkout>): no desk installed"
}
Remove-Item $SettingsPy -ErrorAction SilentlyContinue

# -Sandbox: qgis_process for one profile (it loads the profile "default" under QGIS_CUSTOM_CONFIG_PATH,
# here the qgis-process\<profile> junction folder), and env.cmd / env.ps1
if ($Sandbox) {
  Say 'Sandbox: qgis_process launchers and env files'
  foreach ($s in @(@($DoDs, 'damsafety', $DsProfile, $DsDir), @($DoDi, 'damit', $DiProfile, $DiDir))) {
    if (-not $s[0]) { continue }
    $f = Join-Path $Sandbox "qgis-process-$($s[1]).cmd"
    @('@echo off', "call `"$CondaBat`" activate `"$QP`" || exit /b 1",
      (QgisProcessProfile $s[2] $s[3]),
      "set `"NDBREACH_LISFLOOD=$Lisflood`"", "qgis_process %*") | Set-Content $f -Encoding ASCII
    Ok $f
  }
  $aiEnv = Join-Path $Sandbox 'local-ai\env.ps1'
  @("# dam suite sandbox: dot-source this file ( . '$Sandbox\env.ps1' ). Written by $Stamp.",
    "# Everything this install made is in $Sandbox; to remove it, stop its Ollama and delete the folder.",
    "`$env:DAMSUITE_SANDBOX = '$Sandbox'", "`$env:QGIS_CUSTOM_CONFIG_PATH = '$QgisProfilesPath'",
    "`$env:Path = '$Sandbox\bin;' + `$env:Path", "`$env:NDBREACH_LISFLOOD = '$Lisflood'",
    "if (Test-Path '$aiEnv') { . '$aiEnv' }") | Set-Content (Join-Path $Sandbox 'env.ps1') -Encoding UTF8
  @('@echo off', "rem dam suite sandbox: run this in cmd.exe first. Written by $Stamp.",
    "set `"DAMSUITE_SANDBOX=$Sandbox`"", "set `"QGIS_CUSTOM_CONFIG_PATH=$QgisProfilesPath`"",
    "set `"PATH=$Sandbox\bin;%PATH%`"", "set `"NDBREACH_LISFLOOD=$Lisflood`"",
    "if exist `"$Sandbox\local-ai\env.cmd`" call `"$Sandbox\local-ai\env.cmd`"") | Set-Content (Join-Path $Sandbox 'env.cmd') -Encoding ASCII
  Ok "$Sandbox\env.ps1 and env.cmd"
}

# ---------------------------------------------------------------------------
# 6. the local AIs (damit_ai's own installer; envs, Ollama and models from offline\)
# ---------------------------------------------------------------------------
$AiOk = $true
$AiHome = if ($Sandbox) { Join-Path $Sandbox 'local-ai' } else { Join-Path $env:USERPROFILE 'local-ai' }
$VorLib = if ($Sandbox) { Join-Path $Sandbox 'Vor\library' } else { Join-Path $env:USERPROFILE 'Vor\library' }
if ($DoHeim -or $DoVor) {
  Say "Local AIs (Heim $(if ($DoHeim) {'on'} else {'off'}), vor $(if ($DoVor) {'on'} else {'off'}))"
  if ($DoVor -and -not (Make-Env 'ndvor' 'ndvor')) { Warn 'ndvor env not built from offline\ (the AI installer will try conda-forge)' }
  if ($DoHeim -and -not (Make-Env 'ndheim' 'ndvor')) { Warn 'ndheim env not built from offline\ (the AI installer will try conda-forge)' }
  $om = Join-Path $Here 'damit_ai\offline\models'
  if (Test-Path (Join-Path $om 'manifests')) {
    $md = Join-Path $AiHome 'models'; New-Item -ItemType Directory -Force -Path $md | Out-Null
    robocopy $om $md /E /XC /XN /XO /NFL /NDL /NJH /NJS /NP | Out-Null; Ok "models copied to $md (no pull needed)"
  }
  $ol = Join-Path $Here 'damit_ai\offline\Vor\library'
  if ($DoVor -and (Test-Path $ol)) {
    $ld = $VorLib; New-Item -ItemType Directory -Force -Path $ld | Out-Null
    robocopy $ol $ld /E /XC /XN /XO /NFL /NDL /NJH /NJS /NP | Out-Null; Ok "reference library copied to $ld"
  }
  $ai = @{}; if (-not $DoHeim) { $ai.NoHeim = $true }; if (-not $DoVor) { $ai.NoVor = $true }
  if ($Sandbox) { $ai.Prefix = $Sandbox }
  if ($OllamaPort) { $ai.OllamaPort = $OllamaPort }
  $env:Path = "$CondaBase\Scripts;$CondaBase\condabin;$env:Path"
  # the AI installer ends with `exit 0`, and a stop inside it is caught by its own trap and ends it with
  # `exit 1` (which ends only that script here): read its exit code, not only a thrown error
  $global:LASTEXITCODE = 0
  try { & (Join-Path $Here 'damit_ai\install-local-ai-windows.ps1') @ai
        if ($LASTEXITCODE -ne 0) { $AiOk = $false; Warn "local AI setup stopped (exit $LASTEXITCODE; see its ERROR above). The plugin sets are installed anyway. Re-run: damit_ai\install-local-ai-windows.ps1" } }
  catch { $AiOk = $false; Warn "local AI setup failed ($_); the plugin sets are installed anyway. Re-run: damit_ai\install-local-ai-windows.ps1" }
  $global:LASTEXITCODE = 0
}

# ---------------------------------------------------------------------------
# 7. self-check + record
# ---------------------------------------------------------------------------
Say 'Self-check'
$Fail = $false
$MissingPlugins = @()
$qv = (QPy -c "import qgis.core as q, numpy; print(q.Qgis.QGIS_VERSION, '| numpy', numpy.__version__)" | Select-Object -Last 1)
if ("$qv" -match '^3\.34') { Ok "QGIS $qv" } else { Warn 'QGIS 3.34 does not import'; $Fail = $true }
if ($AnugaPy) { Ok ("ANUGA " + (& $AnugaPy -c "import anuga,gmsh;print(anuga.__version__,'| gmsh',gmsh.__version__)" 2>$null | Select-Object -Last 1)) }
elseif ($SkipAnuga) { Ok 'ANUGA skipped (-SkipAnuga)' }    # asked for, so not a warning
else { $Fail = $true }
if (-not $Lisflood -and -not $SkipLisflood) { $Fail = $true }
foreach ($pair in @(@($DoDs, $DsDir, $DsPlugins), @($DoDi, $DiDir, $DiPlugins))) {
  if (-not $pair[0]) { continue }
  # Not $p: PowerShell names ignore case, so a $p loop would overwrite the platform $P printed in INSTALLED.txt below.
  foreach ($plug in $pair[2]) { $d = Join-Path $pair[1] "python\plugins\$plug"
    if (Test-Path (Join-Path $d 'metadata.txt')) { Ok "$plug $(VerOf $d)" } else { Warn "$plug missing"; $Fail = $true; $MissingPlugins += $plug } } }
if (($DoHeim -or $DoVor) -and -not $AiOk) { $Fail = $true }

$rec = @("Installed by $Stamp on $(Get-Date)",
         "  platform $P | QGIS $qv | ANUGA python $(if ($AnugaPy) {$AnugaPy} elseif ($SkipAnuga) {'none (skipped)'} else {'none'}) | LISFLOOD-FP $(if ($Lisflood) {$Lisflood} else {'built-in engine'})")
# -OnlyAnuga drops this line again when it adds ANUGA
if ($SkipAnuga) { $rec += "  ANUGA skipped (-SkipAnuga); add it later with:  $OnlyAnugaCmd" }
if ($DoDs) { $rec += "  DamSafety -> profile $DsProfile  (open: $Prefix\open-damsafety-qgis.cmd)" }
if ($DoDi) { $rec += "  DamIT     -> profile $DiProfile  (open: $Prefix\open-damit-qgis.cmd)" }
if (Test-Path (Join-Path $Prefix 'open-damit-desk.cmd')) { $rec += "  DamIT Desk, United States     (open: $Prefix\open-damit-desk.cmd)" }
if (Test-Path (Join-Path $Prefix 'open-damit-desk-nd.cmd')) { $rec += "  DamIT Desk, North Dakota      (open: $Prefix\open-damit-desk-nd.cmd)" }
if (Test-Path (Join-Path $Prefix 'build-offline-pack.cmd')) { $rec += "  DamSafety offline pack        (build: $Prefix\build-offline-pack.cmd)" }
if ($Sandbox) {
  $rec += "  SANDBOX: everything is in $Sandbox (QGIS profiles in $Profiles)"
  $rec += "    use it:    . $Sandbox\env.ps1  (PowerShell) or  $Sandbox\env.cmd  (cmd.exe), or the launchers above"
  $rec += "    remove it: stop its Ollama (Stop-Process -Id (Get-Content $Sandbox\local-ai\ollama-serve.pid)), then delete $Sandbox"
}
$rec | Set-Content (Join-Path $Prefix 'INSTALLED.txt')
if ($MissingPlugins.Count) {
  $rec | ForEach-Object { Write-Host $_ }
  Write-Host "ERROR: not installed: $($MissingPlugins -join ' '). The install is NOT complete (see above and $Log)." -ForegroundColor Red
  Stop-Transcript | Out-Null
  exit 1
}
Say $(if ($Fail) { "Done, with warnings (see above and $Log)." } else { 'Done: all checks passed.' })
$rec | ForEach-Object { Write-Host $_ }
Write-Host "`n  Open one profile at a time with its launcher$(if (-not $NoShortcuts) {" (Desktop shortcuts 'QGIS damsafety' / 'QGIS damit')"})." 
Write-Host "  Absaraka run folder: $Run     Check later:  install-all-windows.cmd -Check"
if ($SkipAnuga) {
  Write-Host "`n  ANUGA was skipped (-SkipAnuga): no ndanuga env, and the Runners' ANUGA tier is off (LISFLOOD-FP and the"
  Write-Host '  built-in engine work as usual). To add it later, to this same install, run:'
  Write-Host "    $OnlyAnugaCmd"
}
Stop-Transcript | Out-Null
