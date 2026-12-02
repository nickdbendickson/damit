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
  * the shortcuts "DamIT Desk" and "DamIT Desk (North Dakota)" on the Desktop and in the Start menu, each
    starting the suite's own desk launcher
  * installed.json (what was installed and where, for DamIT Desk and other tools) and kit\ (a copy of the
    locks, VERSION and the shipped LISFLOOD-FP)

OFFLINE: if offline\ is filled (an offline set unzipped here, or download-all run on any
networked machine), NOTHING is downloaded. Otherwise the missing files are fetched first
by download-all-windows.ps1, each checked against the sha256 pinned in locks\.

Options: -Offline (refuse to download)  -Check  -NoDamSafety  -NoDamIT  -NoAI  -NoHeim
         -NoVor  -SkipLisflood  -NoShortcuts  -SkipAnuga  -OnlyAnuga
ANUGA now or later (2026-12-01):
         -SkipAnuga  do not build the ndanuga env (about 1.7 GB on disk) and do not ask for its packages in
                     offline\: the ANUGA tier is off, and that is not a failed check. An ndanuga env that is
                     already there is still used as it is. It skips the build, not always the download: when
                     other files are missing and are fetched, download-all-windows.ps1 (which has no such
                     option) fetches the ANUGA packages too.
         -OnlyAnuga  add ANUGA to an install that is already there and change NOTHING else: it builds (or
                     reuses) the ndanuga env from offline\conda, checks "import anuga, gmsh", then writes that
                     python into the QGIS settings and the .cmd launchers that exist, INSTALLED.txt and
                     installed.json. Plugins, DamIT Desk, LISFLOOD-FP, the local AIs, the other settings and
                     the shortcuts are not touched. It needs the conda of that install (it never installs
                     Miniforge: with none it stops and says to run the full install first) and the ndanuga
                     packages in offline\ (it never downloads: missing ones are named and it stops). Give it
                     the same -Prefix / -Sandbox / -QgisProfilesPath / -Root / profile-name options as the
                     install: with no QGIS settings file of that install where the options point, or with the
                     profiles of another install there, it stops and changes nothing. A conda placed with
                     DAMSUITE_MINIFORGE / DAMSUITE_CONDA is found again from installed.json. Not combined with
                     -QgisEnv, -SkipAnuga or -Check. Exit code 0 only when ANUGA imports and its python is in
                     the QGIS settings. A tool that reads the exit code calls the script itself, because
                     install-all-windows.cmd ends with "pause" and does not pass the code on:
                       powershell -NoProfile -ExecutionPolicy Bypass -File install-all-windows.ps1 -OnlyAnuga
         -NoShortcuts  no Desktop or Start-menu shortcut (QGIS or DamIT Desk); with -Sandbox the DamIT Desk
                     shortcuts are put in the sandbox folder only, and with -Root in the suite folder only
Somewhere other than your normal QGIS profiles and home folder (a test install):
         -Prefix DIR  (the suite folder; default %USERPROFILE%\dam-suite, env DAMSUITE_PREFIX)
         -QgisProfilesPath DIR  (profiles in DIR\profiles, QGIS's own layout; the launchers
                                 pass --profiles-path DIR; env DAMSUITE_QGIS_PROFILES_PATH)
         -DamSafetyProfile NAME  -DamitProfile NAME  (default damsafety / damit)
         -Root DIR  (all of these under DIR, Miniforge in DIR\miniforge3 when it is not
                     installed yet; the local AIs always use your home folder, so -Root
                     turns them off unless -AI is given too; the DamIT Desk shortcuts go into
                     DIR\dam-suite, not on the Desktop or in the Start menu, so a test install
                     never takes over the ones of your normal install)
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
# -OnlyAnuga (2026-12-01) adds ANUGA to an install that is already there: with -QgisEnv no conda env is built,
# -SkipAnuga asks for the opposite, and -Check changes nothing
if ($OnlyAnuga -and $QgisEnv) { throw '-OnlyAnuga cannot be combined with -QgisEnv (no conda env is built with -QgisEnv; give that install its ANUGA with -AnugaEnv)' }
if ($OnlyAnuga -and $SkipAnuga) { throw '-OnlyAnuga cannot be combined with -SkipAnuga (one adds ANUGA, the other leaves it out)' }
if ($OnlyAnuga -and $Check) { throw '-OnlyAnuga cannot be combined with -Check (-Check only reports)' }
if ($AnugaEnv -and -not $QgisEnv) { throw '-AnugaEnv is only used with -QgisEnv' }
if ($QgisEnv) { $QgisEnv = [IO.Path]::GetFullPath($QgisEnv).TrimEnd('\'); if (-not (Test-Path (Join-Path $QgisEnv 'conda-meta'))) { throw "-QgisEnv: $QgisEnv is not a conda env (no conda-meta)" } }
if ($AnugaEnv) { $AnugaEnv = [IO.Path]::GetFullPath($AnugaEnv).TrimEnd('\'); if (-not (Test-Path (Join-Path $AnugaEnv 'conda-meta'))) { throw "-AnugaEnv: $AnugaEnv is not a conda env (no conda-meta)" } }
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
# What each Runner really does with no LISFLOOD-FP (2026-12-01). Up to then the installer said that both then
# run on a built-in engine. That is true of the DamIT Runner only: the DamSafety Runner stops a LISFLOOD-FP run
# (LISFLOOD-FP is its default flood model) with "Set the LISFLOOD-FP executable ... none was found on this
# computer" (its numpy engine is opt-in). Only its Boann models (Boann comes inside DamSafety Core) and
# "Recommended (auto)" run without it, and only where Boann itself can run: on a Mac's GPU, with the Boann CPU
# libraries (a package ships them for Windows only when it was built with MinGW), or with a C++ compiler on the
# computer. With none of those "Recommended (auto)" finds no flood engine.
$LfNone = 'a DamSafety Runner run whose flood model is LISFLOOD-FP (the default) stops and asks for the executable (its Boann models and "Recommended (auto)" need no LISFLOOD-FP where Boann can run: a Mac GPU, the Boann CPU libraries shipped for Windows, or a C++ compiler); the DamIT Runner falls back to its slow built-in engine, with a warning'
$LfWhy = ''
# $LfKept (2026-12-01): with -SkipLisflood, a patched lisflood.exe an earlier install left in the suite folder
$LfKept = ''

function Say($m)  { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Ok($m)   { Write-Host "  OK  $m" }
function Warn($m) { Write-Host "WARNING: $m" -ForegroundColor Yellow }
function Die($m)  { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }
function Sha($f)  { (Get-FileHash -Algorithm SHA256 -LiteralPath $f).Hash.ToLower() }
function VerOf($d) { $m = Join-Path $d 'metadata.txt'; if (Test-Path $m) { ((Select-String -LiteralPath $m -Pattern '^version=' | Select-Object -First 1).Line -replace '^version=','').Trim() } else { '' } }
function HasText($f, $t) { [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($f)).Contains($t) }
function IfThere($f) { if (Test-Path -LiteralPath $f) { return "$f" }; return '' }   # the path when it is on disk, else ''
# Put-File <new file> <file>: the content of <new file> becomes the content of <file>, and <new file> is removed
# (2026-12-01). The new text is on disk before <file> is touched, which proves there is room (a full disk is the
# likely failure right after a 1.7 GB env was built); if the copy still fails the old bytes are put back, so a
# failed write never leaves an emptied launcher. It throws when <file> was not changed.
function Put-File($new, $file) {
  $old = [IO.File]::ReadAllBytes($file)
  try {
    try { [IO.File]::Copy($new, $file, $true) }
    catch { [IO.File]::WriteAllBytes($file, $old); throw }
  } finally {
    if (Test-Path -LiteralPath $new) { Remove-Item -LiteralPath $new -Force -ErrorAction SilentlyContinue }
  }
}
# Set-CmdVar <file.cmd> <NAME> <value>: the line  set "NAME=..."  of a launcher this installer wrote gets the new
# value and every other line stays. The line is built here: the value is never used as a regex replacement, where
# $ has a meaning. Returns $true when the file was changed, $false when it has no such line (it is not written).
function Set-CmdVar($file, $name, $value) {
  $lines = [IO.File]::ReadAllLines($file)
  $hit = $false
  for ($i = 0; $i -lt $lines.Length; $i++) {
    if ($lines[$i] -match ('^\s*set "' + [regex]::Escape($name) + '=')) { $lines[$i] = "set `"$name=$value`""; $hit = $true }
  }
  if (-not $hit) { return $false }
  $new = "$file.new"
  try { [IO.File]::WriteAllLines($new, $lines); Put-File $new $file }
  finally { if (Test-Path -LiteralPath $new) { Remove-Item -LiteralPath $new -Force -ErrorAction SilentlyContinue } }
  return $true
}
# Set-InstalledAnuga <INSTALLED.txt> <value>: the "ANUGA python ..." part of its platform line, nothing else
function Set-InstalledAnuga($file, $value) {
  $rec = @(Get-Content -LiteralPath $file)
  $hit = $false
  for ($i = 0; $i -lt $rec.Count; $i++) {
    $line = "$($rec[$i])"
    $at = $line.IndexOf(' | ANUGA python '); $lf = $line.IndexOf(' | LISFLOOD-FP ')
    if ($at -ge 0 -and $lf -gt $at) { $rec[$i] = $line.Substring(0, $at) + ' | ANUGA python ' + $value + $line.Substring($lf); $hit = $true }
  }
  if (-not $hit) { $rec += "  ANUGA python $value" }
  $new = "$file.new"
  try { $rec | Set-Content -LiteralPath $new; Put-File $new $file }
  finally { if (Test-Path -LiteralPath $new) { Remove-Item -LiteralPath $new -Force -ErrorAction SilentlyContinue } }
}
# Set-JsonAnuga <installed.json> <value>: anuga_python gets the value and anuga_skipped becomes false; every other
# key stays as it is. UTF-8 without a BOM, through a new file (Put-File). PowerShell 7 reads the text of
# installed_at as a date (5.1 leaves it a text), so there it is made the same text again.
function Set-JsonAnuga($file, $value) {
  $obj = [IO.File]::ReadAllText($file) | ConvertFrom-Json
  if ($obj.PSObject.Properties['anuga_python']) { $obj.anuga_python = "$value" } else { $obj | Add-Member -NotePropertyName 'anuga_python' -NotePropertyValue "$value" }
  if ($obj.PSObject.Properties['anuga_skipped']) { $obj.anuga_skipped = $false } else { $obj | Add-Member -NotePropertyName 'anuga_skipped' -NotePropertyValue $false }
  if ($obj.PSObject.Properties['installed_at'] -and $obj.installed_at -is [datetime]) { $obj.installed_at = $obj.installed_at.ToString('o') }
  $new = "$file.new"
  try { [IO.File]::WriteAllText($new, ($obj | ConvertTo-Json -Depth 8), (New-Object System.Text.UTF8Encoding($false))); Put-File $new $file }
  finally { if (Test-Path -LiteralPath $new) { Remove-Item -LiteralPath $new -Force -ErrorAction SilentlyContinue } }
}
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
  # 2026-12-01: installed.json is what DamIT Desk and other tools read to find this install
  Write-Host ("  installed.json: " + $(if (Test-Path (Join-Path $Prefix 'installed.json')) { Join-Path $Prefix 'installed.json' } else { 'not there (a full install writes it)' }))
  $inst = Join-Path $Prefix 'INSTALLED.txt'; if (Test-Path $inst) { Write-Host ''; Get-Content $inst }
  exit 0
}

# ---------------------------------------------------------------------------
# -OnlyAnuga (2026-12-01): add ANUGA to an install that is already there, and change nothing else. Checked
# here, before anything is written (not even the log): it needs that install, its conda (it never installs
# Miniforge) and its QGIS env, whose python writes the settings. The mode then passes through steps 1 and 2
# with every other part turned off, and does its work in step 2b.
# ---------------------------------------------------------------------------
$OaBase = ''
if ($OnlyAnuga) {
  $FullFirst = 'Run the full install first (install-all-windows.cmd, with the same -Prefix / -Sandbox / -Root options if you use any), then this again.'
  # what that install recorded (installed.json), when it is there and readable
  $OaRec = $null
  try {
    $oaRecFile = Join-Path $Prefix 'installed.json'
    if (Test-Path -LiteralPath $oaRecFile) { $OaRec = [IO.File]::ReadAllText($oaRecFile) | ConvertFrom-Json }
  } catch { $OaRec = $null }
  # The conda that install recorded. An install whose Miniforge was placed with DAMSUITE_MINIFORGE (the way out
  # for a user folder with a space: the variable lives in that one Command Prompt, and Miniforge is not put on
  # PATH) is not found by a call that has no such variable (a new window, DamIT Desk's Install ANUGA button), and a
  # conda on PATH that is not that install's (no ndqgis env in it) may be found instead.
  try {
    $oaConda = ''
    if ($OaRec -and $OaRec.conda_exe) { $oaConda = "$($OaRec.conda_exe)" }
    if ($oaConda -and (Test-Path -LiteralPath $oaConda) -and ($oaConda -ne "$Conda")) {
      $oaUse = -not $Conda
      if (-not $oaUse) {
        $oaFound = ''
        try { $oaFound = (& $Conda info --base).Trim() } catch { $oaFound = '' }
        if (-not $oaFound -or -not (Test-Path (Join-Path $oaFound 'envs\ndqgis\conda-meta'))) { $oaUse = $true }
      }
      if ($oaUse) { $Conda = $oaConda }
    }
  } catch { }
  if (-not $Conda) { Die "-OnlyAnuga needs the conda (Miniforge) of the install it adds ANUGA to, and none was found. It never installs Miniforge. If that install's Miniforge was placed with DAMSUITE_MINIFORGE or DAMSUITE_CONDA, set it again as it was (in this window). Otherwise: $FullFirst" }
  if (-not (Test-Path (Join-Path $Prefix 'INSTALLED.txt'))) { Die "-OnlyAnuga: there is no dam suite install in $Prefix (no INSTALLED.txt). $FullFirst" }
  try { $OaBase = (& $Conda info --base).Trim() } catch { $OaBase = '' }
  if (-not $OaBase -or -not (Test-Path (Join-Path $OaBase 'envs\ndqgis\conda-meta'))) {
    Die "-OnlyAnuga: the QGIS env of that install is not at $OaBase\envs\ndqgis (its python writes the QGIS settings). An install made with -QgisEnv gets ANUGA from a full install with -AnugaEnv DIR; otherwise: $FullFirst" }
  # The Runners read the ANUGA python from the QGIS settings. With no settings file where the options point (a
  # forgotten -QgisProfilesPath, -Root or profile name) the launchers and the record would be changed and the
  # settings not, and that would still end as a success: stop here, before anything is written.
  $OaIniDs = Join-Path $DsDir 'QGIS\QGIS3.ini'; $OaIniDi = Join-Path $DiDir 'QGIS\QGIS3.ini'
  $OaSame = 'Give the same -QgisProfilesPath / -Root / -Sandbox and profile-name options as the install.'
  if (-not (Test-Path -LiteralPath $OaIniDs) -and -not (Test-Path -LiteralPath $OaIniDi)) {
    $oaSays = ''
    try { if ($OaRec -and $OaRec.qgis_profiles -and ("$($OaRec.qgis_profiles)" -ne "$Profiles")) { $oaSays = " $Prefix\installed.json says that install's profiles are in $($OaRec.qgis_profiles)." } } catch { $oaSays = '' }
    Die "-OnlyAnuga: no QGIS settings file of that install is in $Profiles (looked for $DsProfile\QGIS\QGIS3.ini and $DiProfile\QGIS\QGIS3.ini), so the ANUGA python cannot be written where the Runners read it. Nothing was changed.$oaSays $OaSame"
  }
  # Two installs on one computer (a normal one and one made with -Prefix): the same call without the second one's
  # -QgisProfilesPath or profile names would put its ANUGA python into the first one's QGIS settings.
  # installed.json records where this install's settings are, so that is checked before anything is built.
  $oaOther = @()
  try {
    if ($OaRec -and $OaRec.profiles) {
      foreach ($oaPair in @(@($OaRec.profiles.damsafety.settings, $OaIniDs), @($OaRec.profiles.damit.settings, $OaIniDi))) {
        if ($oaPair[0] -and ("$($oaPair[0])" -ne "$($oaPair[1])")) { $oaOther += "$($oaPair[0])" }
      }
    }
  } catch { $oaOther = @() }
  if ($oaOther.Count) { Die "-OnlyAnuga: the options point at the QGIS settings $OaIniDs and $OaIniDi, but $Prefix\installed.json says this install's are: $($oaOther -join ' '). Nothing was changed. $OaSame" }
  # nothing of these is installed in this mode; off, so the steps below ask for no plugin zip and no other file
  $DoDs = $false; $DoDi = $false; $DoCrest = $false; $DoHeim = $false; $DoVor = $false
}

New-Item -ItemType Directory -Force -Path (Join-Path $Prefix 'logs') | Out-Null
$Log = Join-Path $Prefix ("logs\install_{0}.log" -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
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
if ($DoDs) { Assert-Zips (Join-Path $Here 'plugins\damsafety') 'DamSafety' ("They come only in a package made by tools/make_package.sh (from DWR_Plugins)$(if ($IsCheckout) {'; this is a git checkout of damit'}). To install the DamIT plugins only, add -NoDamSafety.") }
if ($DoDi) { Assert-Zips (Join-Path $Here 'plugins\damit') 'DamIT' 'Use a package made by tools/make_package.sh, or from a git checkout of damit run:  python scripts\package_plugins.py suite_install\plugins\damit' }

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
# 2026-12-01: -SkipAnuga does not ask for the ndanuga packages; -OnlyAnuga asks for nothing else, and for none
# when that env is already there
if ($SkipAnuga) { $Roles = @($Roles | Where-Object { $_ -ne 'ndanuga' }) }
if ($OnlyAnuga) { $Roles = @('ndanuga'); if (Test-Path (Join-Path $OaBase 'envs\ndanuga\conda-meta')) { $Roles = @() } }
if ($QgisEnv) { $Roles = @() }          # -QgisEnv: no conda env is built, so no package is needed
# 2026-11-18: name the missing files, not only count them (the local AIs' Ollama installer is in
# damit_ai\offline\, so a copy of offline\ alone from an older package folder leaves it behind)
$missing = @()
foreach ($r in $Roles) {
  foreach ($l in (LockLines (Join-Path $Here "locks\$P\$r.lock"))) {
    $f = PkgPath $l[0]
    if (-not (Test-Path $f)) { $missing += $f.Substring($Here.Length).TrimStart('\') } } }
foreach ($l in ExtraLines) {
  if ($OnlyAnuga) { continue }          # -OnlyAnuga: Miniforge and Ollama are not needed to add ANUGA
  if ($QgisEnv -and ($l[1] -eq 'miniforge' -or ($l[1] -eq 'ollama' -and -not ($DoHeim -or $DoVor)))) { continue }
  if (-not (Test-Path (Join-Path $Here $l[2]))) { $missing += $l[2] } }
$miss = $missing.Count
if ($miss -gt 0) {
  Say "Missing ($miss):"
  $missing | Select-Object -First 20 | ForEach-Object { Write-Host "  $_" }
  if ($miss -gt 20) { Write-Host "  ... and $($miss - 20) more" }
  # -OnlyAnuga never fetches (2026-12-01): download-all would get every missing file of every part
  if ($OnlyAnuga) { Die "$miss ANUGA package(s) are missing from offline\conda\$P (listed above), so the ndanuga env cannot be built. Nothing was changed. Put them there (unzip offline-$P.zip in this folder, copy offline\conda\$P from the package folder the suite was installed from, or run  download-all-windows.cmd -NoModels -NoLibrary  on this or any networked PC: it fetches every installer file and conda package that is missing, the ANUGA packages among them), then run this again." }
  if ($Offline) { Die "$miss file(s) are missing (listed above) and -Offline was given. Unzip offline-$P.zip here, copy them (offline\ AND damit_ai\offline\) from an older package folder, or run download-all-windows.cmd (it fetches only what is missing)" }
  Say "$miss file(s) not in offline\ yet: fetching them (pinned, sha256-checked)."
  # 2026-12-01: download-all-windows.ps1 takes every lock of the platform and has no option to leave one out
  if ($SkipAnuga) { Write-Host '  (-SkipAnuga skips the build of the ndanuga env; download-all still fetches its packages with the rest)' }
  $dl = @{ Platform = $P; NoModels = $true }; if (-not $DoVor) { $dl.NoLibrary = $true }
  & (Join-Path $Here 'download-all-windows.ps1') @dl
  if (-not $?) { Warn 'download-all reported problems (continuing; checked below)' }
} elseif ($OnlyAnuga) { Ok 'every ANUGA package that is needed is in offline\ (nothing will be downloaded)'
} else { Ok 'every installer file is in offline\ (nothing will be downloaded)' }

# ---------------------------------------------------------------------------
# 2. conda (Miniforge 26.9.4-2 from offline\miniforge, sha256-checked, just for you)
# ---------------------------------------------------------------------------
if ($QgisEnv -and -not $Conda) { Die '-QgisEnv needs a conda (Miniforge) for the launchers, and none was found (set DAMSUITE_CONDA to its conda.exe)' }
if (-not $Conda) {
  # -OnlyAnuga never installs Miniforge (checked before the log as well; kept here so nothing can let it through)
  if ($OnlyAnuga) { Die '-OnlyAnuga: no conda was found, and it never installs Miniforge. Run the full install first.' }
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
if (-not (Make-Env 'ndqgis' 'ndqgis')) { Die 'the QGIS env could not be built' }
# $AnugaSkipped (2026-12-01): true only when ANUGA is left out on purpose and no env was tried. An ndanuga env
# that is there and does not import is a failed check, not a skipped one, -SkipAnuga or not.
$AnugaSkipped = $false
if ($QgisEnv) {
  Ok "QGIS env: $QgisEnv (-QgisEnv: used as it is, nothing built)"
  $AnugaPy = if ($AnugaEnv) { Join-Path $AnugaEnv 'python.exe' } else { Warn '-QgisEnv without -AnugaEnv: ANUGA tier off'; '' }
  if ($SkipAnuga -and -not $AnugaEnv) { $AnugaSkipped = $true }
} elseif ($SkipAnuga -and -not (Test-Path (Join-Path (EnvPrefix 'ndanuga') 'conda-meta'))) {
  # 2026-12-01 -SkipAnuga: the ndanuga env is not built; one that is already there is still used as it is
  Warn 'ANUGA skipped (-SkipAnuga): the ANUGA tier is off'; $AnugaPy = ''; $AnugaSkipped = $true
} else {
$AnugaPy = Join-Path (EnvPrefix 'ndanuga') 'python.exe'
if (-not (Make-Env 'ndanuga' 'ndanuga')) {
  if ($OnlyAnuga) { Warn 'the ANUGA env could not be built' } else { Warn 'the ANUGA env could not be built: the ANUGA tier will be off' }
  $AnugaPy = '' }
}
$OaNoImport = $false
if ($AnugaPy) {
  & $AnugaPy -c "import anuga, gmsh" *> $null
  if ($LASTEXITCODE -ne 0) { Warn "anuga/gmsh do not import in $(Split-Path $AnugaPy): ANUGA tier off (if that env is left from a build that was stopped, remove the folder and run this again)"; $AnugaPy = ''; $OaNoImport = $true }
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
# 2b. -OnlyAnuga (2026-12-01): the ANUGA python into what is already there, then stop
# ---------------------------------------------------------------------------
# A full install would also replace the plugins (Install-Set removes each plugin folder), remove and copy DamIT
# Desk again, rewrite every setting (ndsuite/dams_folder among them), copy LISFLOOD-FP and run the local-AI
# installer. Adding one engine must do none of that, so this mode writes only: the ANUGA python in each QGIS
# settings file that exists, the NDBREACH_ANUGA_PYTHON line of each .cmd launcher that has one, and the ANUGA
# part of INSTALLED.txt and installed.json.
if ($OnlyAnuga) {
  if (-not $AnugaPy) {
    $oaEnv = EnvPrefix 'ndanuga'
    if ($OaNoImport) { Die "anuga and gmsh do not import in $oaEnv, so ANUGA was not added and nothing else was changed. If that env is left from a build that was stopped, remove the folder and run this again to build it fresh." }
    Die "ANUGA was not added: the ndanuga env could not be built in $oaEnv (the reason is above). Nothing else was changed."
  }
  $oaWarn = $false; $oaFail = @(); $oaSet = 0
  try { Ok ("ANUGA " + (& $AnugaPy -c "import anuga,gmsh;print(anuga.__version__,'| gmsh',gmsh.__version__)" 2>$null | Select-Object -Last 1) + " ($AnugaPy)") } catch { }
  Say 'ANUGA python -> the QGIS settings and launchers that are already there'
  # only the ANUGA python, and no other key (Write-Settings, the full install's, also sets the plugins, the threads,
  # LISFLOOD-FP and the dams folder)
  $oaPy = Join-Path $env:TEMP 'damsuite_anuga_setting.py'
  @'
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
'@ | Set-Content -LiteralPath $oaPy -Encoding ASCII
  # the settings first: when none can be written nothing else is touched (the gate before the log already stopped
  # a call that found no settings file at all)
  foreach ($oaPair in @(@('damsafety', $DsDir), @('damit', $DiDir))) {
    $oaIni = Join-Path $oaPair[1] 'QGIS\QGIS3.ini'
    if (-not (Test-Path -LiteralPath $oaIni)) { Write-Host "  (no settings file ${oaIni}: that profile is not installed here, nothing written for it)"; continue }
    try {
      QPy $oaPy $oaIni $oaPair[0] "$AnugaPy"
      if ($LASTEXITCODE -ne 0) { throw "python ended with exit code $LASTEXITCODE" }
      $oaSet = $oaSet + 1
    } catch { Warn "could not write the ANUGA python in ${oaIni}: $_"; $oaFail += $oaPair[0] }
  }
  Remove-Item $oaPy -ErrorAction SilentlyContinue
  if ($oaSet -eq 0) { Die "ANUGA is built and imports ($AnugaPy), but that python was written into no QGIS settings file in $Profiles (see above and $Log), so the Runners would not find it. The launchers and the record were not changed. Run this again with the same -QgisProfilesPath / -Root / -Sandbox and profile-name options as the install, or set it in QGIS: Settings > Options > Processing > Providers." }
  # the launchers: only the line  set "NDBREACH_ANUGA_PYTHON=..."  is replaced (Set-CmdVar); a file without that
  # line is not written, and a write that fails leaves the file as it was (Put-File)
  $oaCmds = @(Get-ChildItem -LiteralPath $Prefix -Filter '*.cmd' -ErrorAction SilentlyContinue | Where-Object { $_.Name -like 'open-*-qgis.cmd' -or $_.Name -like 'qgis-process-*.cmd' })
  foreach ($oaCmd in $oaCmds) {
    try { if (Set-CmdVar $oaCmd.FullName 'NDBREACH_ANUGA_PYTHON' "$AnugaPy") { Ok $oaCmd.FullName } }
    catch { Warn "$($oaCmd.FullName) was not changed (it cannot be written): $_"; $oaWarn = $true }
  }
  # INSTALLED.txt: the "ANUGA python ..." part of its platform line, nothing else
  try { Set-InstalledAnuga (Join-Path $Prefix 'INSTALLED.txt') "$AnugaPy" }
  catch { Warn "could not write the ANUGA python in $Prefix\INSTALLED.txt (it is as it was): $_"; $oaWarn = $true }
  # installed.json: anuga_python and anuga_skipped; every other key stays as it is
  $oaJson = Join-Path $Prefix 'installed.json'
  if (Test-Path -LiteralPath $oaJson) {
    try { Set-JsonAnuga $oaJson "$AnugaPy"; Ok $oaJson }
    catch { Warn "could not write the ANUGA python in ${oaJson} (it is as it was): $_"; $oaWarn = $true }
  } else { Warn "no $oaJson (the install is from before 2026-12-01): not written; the next full install writes it" }
  # the Runners read the ANUGA python from the QGIS settings: one that could not be written there is an error
  if ($oaFail.Count) { Die "ANUGA is built and imports ($AnugaPy), but that python could not be written into the QGIS settings of: $($oaFail -join ' ') (see above and $Log). Run this again, or set it in QGIS: Settings > Options > Processing > Providers." }
  Say $(if ($oaWarn) { "ANUGA is installed, with warnings (see above): $AnugaPy" } else { "ANUGA is installed: $AnugaPy" })
  Write-Host '  Nothing else was changed. Close QGIS and DamIT Desk if they are open, and open them again with their launchers.'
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
if ($SkipLisflood) {
  # 2026-12-01: both Runners look in <DAMSUITE_PREFIX or the user's dam-suite folder>\bin when no path is set, so a
  # patched lisflood.exe an earlier install left there is still found: the record must not say "not installed"
  try {
    $lfOld = Join-Path $Prefix 'bin\lisflood.exe'
    if ((Test-Path -LiteralPath $lfOld) -and (HasText $lfOld 'inittm_depth')) { $LfKept = $lfOld }
  } catch { $LfKept = '' }
  if ($LfKept) { Warn "LISFLOOD-FP skipped (-SkipLisflood): nothing was copied, and no path is written into the settings. The one an earlier install left at $LfKept is still there, and the Runners find it when this is their suite folder (%USERPROFILE%\dam-suite or DAMSUITE_PREFIX)" }
  else { Warn "LISFLOOD-FP skipped (-SkipLisflood): $LfNone" }
}
else {
  $src = Join-Path $Here 'lisflood\windows-x64\lisflood.exe'
  $dst = Join-Path $Prefix 'bin\lisflood.exe'
  New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
  if (Test-Path $src) { Copy-Item -Force $src $dst }
  if ((Test-Path $dst) -and (HasText $dst 'inittm_depth')) {
    $banner = (& $dst -version 2>&1 | Out-String)
    if ($banner -match 'LISFLOOD') { $Lisflood = $dst; Ok "LISFLOOD-FP: $dst (Runner patch present)" }
    else {
      Warn "lisflood.exe does not run here: $banner"; $LfWhy = 'the shipped lisflood.exe does not run on this computer'
      # 2026-12-01: this run's own copy of the shipped file stayed in bin\, where both Runners take the first
      # lisflood.exe without running it; they then started a program that cannot run instead of doing what the
      # record says. It goes (never an older lisflood.exe of yours: the copy above had already replaced that).
      try { if (Test-Path $src) { Remove-Item -LiteralPath $dst -Force } } catch { Warn "could not remove $dst, which does not run here: delete it yourself" }
    }
  } else { Warn "no patched lisflood.exe in this package: $LfNone"; $LfWhy = 'this package has no patched lisflood.exe (lisflood\windows-x64\lisflood.exe)' }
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

$SettingsPy = Join-Path $env:TEMP 'damsuite_settings.py'
@'
import os, sys
from qgis.PyQt.QtCore import QSettings
ini, which, anuga, lisflood, threads, dams, stamp, anuga_skipped = sys.argv[1:9]
plugins = sys.argv[9:]
# "-" stands for "none" (see Write-Settings: Windows PowerShell 5.1 drops an empty argument)
anuga = "" if anuga == "-" else anuga
lisflood = "" if lisflood == "-" else lisflood
s = QSettings(ini, QSettings.IniFormat)
s.setValue("PythonPlugins/processing", True)
for p in plugins:
    s.setValue("PythonPlugins/" + p, True)
c = "Processing/Configuration/"
def drop_stale(key):
    # -SkipAnuga (2026-12-01): a python an earlier install wrote here and whose env is gone is taken out, so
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
'@ | Set-Content -LiteralPath $SettingsPy -Encoding ASCII

function Write-Settings($profileDir, $which, $names) {
  # Windows: Qt names the folder after the organisation name (QGIS); only macOS uses qgis.org
  $ini = Join-Path $profileDir 'QGIS\QGIS3.ini'
  New-Item -ItemType Directory -Force -Path (Split-Path $ini) | Out-Null
  # 2026-12-01: never an empty argument. Windows PowerShell 5.1 does not pass '' on to an .exe, so with no ANUGA
  # (-SkipAnuga) or no LISFLOOD-FP (-SkipLisflood) every later argument moved one place: the ANUGA key got
  # lisflood.exe, the LISFLOOD-FP keys the thread count, ndsuite/dams_folder the stamp, and the first plugin was
  # not enabled. "-" stands for "none"; the script above turns it back into an empty value.
  $sAnuga = '-'; if ($AnugaPy) { $sAnuga = "$AnugaPy" }
  $sLisflood = '-'; if ($Lisflood) { $sLisflood = "$Lisflood" }
  $sSkipped = '0'; if ($AnugaSkipped) { $sSkipped = '1' }
  QPy $SettingsPy $ini $which $sAnuga $sLisflood "$Threads" (Join-Path $Run 'Dams') $Stamp $sSkipped @names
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
# Make-DeskShortcut <folder> <name> <launcher .cmd> <icon or ''>: <folder>\<name>.lnk (2026-12-01, R45), with the
# same WScript.Shell idiom as Make-Launcher. Returns the .lnk path, or '' with a warning when it could not be made.
function Make-DeskShortcut($dir, $name, $target, $ico) {
  try {
    $null = New-Item -ItemType Directory -Force -Path $dir
    $ws = New-Object -ComObject WScript.Shell
    $lnk = $ws.CreateShortcut((Join-Path $dir "$name.lnk"))
    $lnk.TargetPath = $target; $lnk.WorkingDirectory = $Prefix; $lnk.WindowStyle = 7
    if ($ico) { $lnk.IconLocation = "$ico,0" }
    $lnk.Description = "$name. QGIS stays in the background."
    $lnk.Save()
    return (Join-Path $dir "$name.lnk")
  } catch { Warn "could not make the shortcut '$name' in $dir"; return '' }
}
# DamIT Desk (nickdbendickson/damit-desk; Nick, 2026-11-22: the one desk, with a United States and a North Dakota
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
# 5b. DamIT Desk shortcuts (2026-12-01, recommendation R45: "the installer leaves no DamIT Desk icon")
# ---------------------------------------------------------------------------
# "DamIT Desk" and "DamIT Desk (North Dakota)": the names and the icon of the desk's own bin\install-launcher.ps1
# (for a desk that is not installed by the suite), but each one starts the suite's launcher (open-damit-desk.cmd
# / open-damit-desk-nd.cmd), which activates the conda env and sets DAMSUITE_PREFIX, DAMIT_ND_QGIS_PROCESS and
# DAMIT_DESK_PROFILE; bin\damit-desk.cmd does none of that. On the Desktop and in the Start menu (Programs);
# with -Sandbox in the sandbox folder only (nothing is written outside it); with -NoShortcuts none.
# With -Root (a test install beside the normal one) in the suite folder only: the two names are fixed, so on the
# Desktop and in the Start menu a test install would replace the shortcuts of the normal install.
$DeskShortcuts = @(); $DeskNotMade = 0
try {
  $dskUs = Join-Path $Prefix 'open-damit-desk.cmd'; $dskNd = Join-Path $Prefix 'open-damit-desk-nd.cmd'
  if ($DoCrest -and ((Test-Path $dskUs) -or (Test-Path $dskNd))) {
    $dskDirs = @()
    if ($Sandbox) { $dskDirs = @($Sandbox) }
    elseif ($Root -and -not $NoShortcuts) { $dskDirs = @($Prefix) }
    elseif (-not $NoShortcuts) { $dskDirs = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) }
    # the desk's icon: share\damit-desk.ico when the installed desk has it, else the same icon in app\desktop
    $dskIco = @((Join-Path $Prefix 'damit_desk\share\damit-desk.ico'), (Join-Path $Prefix 'damit_desk\app\desktop\damit_desk.ico')) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($dskDirs.Count) { Say 'DamIT Desk shortcuts' }
    foreach ($dskDir in $dskDirs) {
      if (-not $dskDir) { continue }
      foreach ($dskPair in @(@('DamIT Desk', $dskUs), @('DamIT Desk (North Dakota)', $dskNd))) {
        if (-not (Test-Path $dskPair[1])) { continue }
        $dskMade = Make-DeskShortcut $dskDir $dskPair[0] $dskPair[1] $dskIco
        if ($dskMade) { $DeskShortcuts += "$dskMade"; Ok "$dskMade" } else { $DeskNotMade = $DeskNotMade + 1 }
      }
    }
  }
} catch { Warn "the DamIT Desk shortcuts could not be made: $_" }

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
if ($AnugaPy) { Ok ("ANUGA " + (& $AnugaPy -c "import anuga,gmsh;print(anuga.__version__,'| gmsh',gmsh.__version__)" 2>$null | Select-Object -Last 1)) } elseif (-not $AnugaSkipped) { $Fail = $true }   # 2026-12-01: left out on purpose is not a failed check
if (-not $Lisflood -and -not $SkipLisflood) { $Fail = $true }
foreach ($pair in @(@($DoDs, $DsDir, $DsPlugins), @($DoDi, $DiDir, $DiPlugins))) {
  if (-not $pair[0]) { continue }
  foreach ($p in $pair[2]) { $d = Join-Path $pair[1] "python\plugins\$p"
    if (Test-Path (Join-Path $d 'metadata.txt')) { Ok "$p $(VerOf $d)" } else { Warn "$p missing"; $Fail = $true; $MissingPlugins += $p } } }
if (($DoHeim -or $DoVor) -and -not $AiOk) { $Fail = $true }

# 2026-12-01: kit\ and installed.json, for DamIT Desk's Install LISFLOOD-FP / Install ANUGA buttons and other
# tools, which had to read the install log and the launchers to find this install. Neither is fatal: an
# install that works is not undone for its record.
# kit\ (replaced as a whole by every full install): a copy of the locks (all platforms, small text: which files,
# with their sha256), VERSION and the shipped lisflood.exe. That is enough to put LISFLOOD-FP back without the
# package folder. It is not enough to add ANUGA: the conda packages are not copied (hundreds of MB), and neither
# is the installer; installed.json's package_dir says where both were.
$KitDir = ''; $NotMade = @(); $IjOk = $false
try {
  $kitNew = Join-Path $Prefix 'kit'
  if (Test-Path -LiteralPath $kitNew) { Remove-Item -Recurse -Force -LiteralPath $kitNew }
  $null = New-Item -ItemType Directory -Force -Path $kitNew
  Copy-Item -Recurse -Force -LiteralPath (Join-Path $Here 'locks') -Destination (Join-Path $kitNew 'locks')
  if (Test-Path (Join-Path $Here 'VERSION')) { Copy-Item -Force -LiteralPath (Join-Path $Here 'VERSION') -Destination (Join-Path $kitNew 'VERSION') }
  $kitLf = Join-Path $Here 'lisflood\windows-x64'
  if (Test-Path (Join-Path $kitLf 'lisflood.exe')) {
    $null = New-Item -ItemType Directory -Force -Path (Join-Path $kitNew 'lisflood')
    Copy-Item -Recurse -Force -LiteralPath $kitLf -Destination (Join-Path $kitNew 'lisflood\windows-x64')
    # its licence texts go with the binary (GPL-3, see lisflood\README.txt)
    foreach ($kitDoc in @('LICENSE', 'LICENCE-3RD-PARTY.txt', 'README.txt')) {
      if (Test-Path (Join-Path $Here "lisflood\$kitDoc")) { Copy-Item -Force -LiteralPath (Join-Path $Here "lisflood\$kitDoc") -Destination (Join-Path $kitNew "lisflood\$kitDoc") }
    }
  }
  @("dam suite kit. Written by $Stamp on $(Get-Date); every full install replaces this folder.",
    "A copy of locks\ (the pinned files of every platform, with their sha256), VERSION and, when the package had",
    "one, the shipped LISFLOOD-FP 8.3 with the Runner patch in lisflood\windows-x64\.",
    "Adding ANUGA still needs the package folder (install-all and offline\conda): ..\installed.json names it (package_dir).") | Set-Content -LiteralPath (Join-Path $kitNew 'README.txt') -Encoding ASCII
  $KitDir = $kitNew
  Ok "kit: $KitDir"
} catch { Warn "the kit folder $Prefix\kit could not be written (the install itself is not affected): $_"; $NotMade += 'the kit folder' }
# installed.json, schema 1: one JSON object made by ConvertTo-Json (never by hand-built strings: a path holds
# backslashes), written as UTF-8 without a BOM (Set-Content -Encoding UTF8 on PowerShell 5.1 writes a BOM, which
# a JSON reader may refuse). A launcher or the desk is named only when it is on disk.
# lisflood_platform is the folder name under lisflood\ in the package and the kit (windows-x64): it is not the
# same word as platform (win-64), which names offline\conda\<platform>. lisflood_exe is also filled when
# -SkipLisflood left an earlier install's patched lisflood.exe in place ($LfKept).
try {
  $ijAnugaEnv = ''
  if ($AnugaEnv) { $ijAnugaEnv = "$AnugaEnv" } elseif (-not $QgisEnv) { $ijAnugaEnv = "$(EnvPrefix 'ndanuga')" }
  $ijDesk = ''
  if (Test-Path (Join-Path $Prefix 'damit_desk\app\desktop\run.py')) { $ijDesk = Join-Path $Prefix 'damit_desk' }
  $ijRec = [ordered]@{
    schema = 1
    stamp = "$Stamp"
    installed_at = (Get-Date -Format 'o')
    platform = "$P"
    prefix = "$Prefix"
    package_dir = "$Here"
    kit_dir = "$KitDir"
    conda_exe = "$Conda"
    conda_base = "$CondaBase"
    mamba = "$Mamba"
    qgis_env = "$QP"
    anuga_env = "$ijAnugaEnv"
    anuga_python = "$AnugaPy"
    anuga_skipped = [bool]($AnugaSkipped -and -not $AnugaPy)
    lisflood_exe = "$Lisflood$LfKept"
    lisflood_skipped = [bool]$SkipLisflood
    lisflood_why = "$LfWhy"
    lisflood_platform = 'windows-x64'
    qgis_profiles = "$Profiles"
    qgis_profiles_path = "$QgisProfilesPath"
    profiles = [ordered]@{
      damsafety = [ordered]@{
        name = "$DsProfile"
        dir = "$DsDir"
        installed = [bool](Test-Path (Join-Path $DsDir 'python\plugins\DamSafety_Core\metadata.txt'))
        settings = (Join-Path $DsDir 'QGIS\QGIS3.ini')
        qgis_launcher = (IfThere (Join-Path $Prefix 'open-damsafety-qgis.cmd'))
        qgis_process = (IfThere (Join-Path $Prefix 'qgis-process-damsafety.cmd'))
      }
      damit = [ordered]@{
        name = "$DiProfile"
        dir = "$DiDir"
        installed = [bool](Test-Path (Join-Path $DiDir 'python\plugins\damit_core\metadata.txt'))
        settings = (Join-Path $DiDir 'QGIS\QGIS3.ini')
        qgis_launcher = (IfThere (Join-Path $Prefix 'open-damit-qgis.cmd'))
        qgis_process = (IfThere (Join-Path $Prefix 'qgis-process-damit.cmd'))
      }
    }
    desk = [ordered]@{
      dir = "$ijDesk"
      launcher_us = (IfThere (Join-Path $Prefix 'open-damit-desk.cmd'))
      launcher_nd = (IfThere (Join-Path $Prefix 'open-damit-desk-nd.cmd'))
    }
    shortcuts = @($DeskShortcuts | ForEach-Object { "$_" })
    sandbox = "$Sandbox"
  }
  [IO.File]::WriteAllText((Join-Path $Prefix 'installed.json'), ($ijRec | ConvertTo-Json -Depth 8), (New-Object System.Text.UTF8Encoding($false)))
  $IjOk = $true
  Ok "installed.json: $(Join-Path $Prefix 'installed.json')"
} catch { Warn "$Prefix\installed.json could not be written (the install itself is not affected; DamIT Desk then finds less by itself): $_"; $NotMade += 'installed.json' }

$rec = @("Installed by $Stamp on $(Get-Date)",
         "  platform $P | QGIS $qv | ANUGA python $(if ($AnugaPy) {$AnugaPy} elseif ($AnugaSkipped) {'none (skipped)'} else {'none'}) | LISFLOOD-FP $(if ($Lisflood) {$Lisflood} elseif ($LfKept) {"skipped (the one from an earlier install is still at $LfKept)"} elseif ($SkipLisflood) {'not installed (skipped)'} else {'not installed'})")
# 2026-12-01: "LISFLOOD-FP built-in engine" was untrue for the DamSafety Runner, which has no built-in engine
# unless it is asked for; say why there is none, and what each Runner then does
try {
  if ($LfWhy) { $rec += "  NO LISFLOOD-FP: $LfWhy" }
  if (-not $Lisflood -and -not $LfKept) { $rec += "  Without LISFLOOD-FP: $LfNone." }
} catch { }
if ($DoDs) { $rec += "  DamSafety -> profile $DsProfile  (open: $Prefix\open-damsafety-qgis.cmd)" }
if ($DoDi) { $rec += "  DamIT     -> profile $DiProfile  (open: $Prefix\open-damit-qgis.cmd)" }
if (Test-Path (Join-Path $Prefix 'open-damit-desk.cmd')) { $rec += "  DamIT Desk, United States     (open: $Prefix\open-damit-desk.cmd)" }
if (Test-Path (Join-Path $Prefix 'open-damit-desk-nd.cmd')) { $rec += "  DamIT Desk, North Dakota      (open: $Prefix\open-damit-desk-nd.cmd)" }
try { foreach ($dskMade in $DeskShortcuts) { $rec += "  DamIT Desk shortcut           $dskMade" } } catch { }
if (Test-Path (Join-Path $Prefix 'build-offline-pack.cmd')) { $rec += "  DamSafety offline pack        (build: $Prefix\build-offline-pack.cmd)" }
# only the one this run wrote: an older file that could not be replaced is not named as this install's
try { if ($IjOk) { $rec += "  installed.json (for DamIT Desk and other tools): $Prefix\installed.json" } } catch { }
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
# 2026-12-01: what is never fatal is still said once more here, so "all checks passed" does not hide it
try {
  if ($DeskNotMade) { $NotMade += "$DeskNotMade DamIT Desk shortcut(s)" }
  if ($NotMade.Count) { Warn "not written (the warnings are above; the install itself works): $($NotMade -join ', ')" }
} catch { }
$rec | ForEach-Object { Write-Host $_ }
Write-Host "`n  Open one profile at a time with its launcher$(if (-not $NoShortcuts) {" (Desktop shortcuts 'QGIS damsafety' / 'QGIS damit')"})." 
Write-Host "  Absaraka run folder: $Run     Check later:  install-all-windows.cmd -Check"
# 2026-12-01 (R45): say where the DamIT Desk shortcuts are, and how a skipped ANUGA is added later
try {
  if ($DeskShortcuts.Count) {
    # from what was made, not from the folders that were tried
    $dskIn = @($DeskShortcuts | ForEach-Object { Split-Path -Parent "$_" } | Select-Object -Unique)
    Write-Host ("  DamIT Desk: the shortcuts 'DamIT Desk' and 'DamIT Desk (North Dakota)' are in " + ($dskIn -join ' and in ') + '.')
  }
  if ($AnugaSkipped -and -not $AnugaPy -and -not $QgisEnv) {
    # the whole call: -OnlyAnuga finds this install only with every option that places it
    $oaHint = " -Prefix `"$Prefix`""
    if ($QgisProfilesPath) { $oaHint += " -QgisProfilesPath `"$QgisProfilesPath`"" }
    if ($Sandbox) { $oaHint = " -Sandbox `"$Sandbox`"" }
    if ($DsProfile -ne 'damsafety') { $oaHint += " -DamSafetyProfile `"$DsProfile`"" }
    if ($DiProfile -ne 'damit') { $oaHint += " -DamitProfile `"$DiProfile`"" }
    Write-Host "  ANUGA was skipped. To add it later, with nothing else changed:  install-all-windows.cmd -OnlyAnuga$oaHint"
  }
} catch { }
Stop-Transcript | Out-Null
