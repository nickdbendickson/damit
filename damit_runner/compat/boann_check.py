"""DamIT Runner 0.17.0: the start-up self-check of the vendored Boann copy.

damit_runner/boann/ is a byte-for-byte copy of DWR_Plugins' DamSafety_Core/boann/, pinned by
damit_runner/BOANN.lock (the sha256 of every vendored file and BOANN_VERSION; written by
scripts/boann_sync.py, which CI checks on every pull request). This is the same check for an
INSTALLED Runner: a hand-edited, half-updated or half-unzipped install says so in the QGIS message
log when the plugin starts, and DamIT Setup shows it as one line. DamIT's counterpart of DamSafety
Core's damsuite.selfcheck() / log_selfcheck() (DamIT has no damsuite package; Boann is its shared,
pinned code).

    selfcheck() -> [] when the copy matches BOANN.lock, else a list of problems
    log_selfcheck(tag) -> the problems, written to the QGIS message log; never raises
    status_line() -> one line for a status window

Pure Python (stdlib only); never imports Boann itself."""
import hashlib
import json
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # damit_runner/
VENDOR = os.path.join(HERE, "boann")
LOCK = os.path.join(HERE, "BOANN.lock")
# as scripts/boann_sync.py: build output that is never committed and never pinned
SKIP_DIRS = ("__pycache__", "prebuilt")
SKIP_SUFFIX = (".pyc", ".pyo", ".so", ".dll", ".dylib", ".metallib", ".air")
VERSION_RE = re.compile(r'^BOANN_VERSION\s*=\s*"([^"]+)"', re.M)
MAX_SHOWN = 5


def _files(folder):
    out = {}
    for d, subdirs, names in os.walk(folder):
        subdirs[:] = sorted(s for s in subdirs if s not in SKIP_DIRS and not s.startswith("."))
        for name in sorted(names):
            if name.startswith(".") or name.endswith(SKIP_SUFFIX):
                continue
            p = os.path.join(d, name)
            with open(p, "rb") as f:
                out[os.path.relpath(p, folder).replace(os.sep, "/")] = hashlib.sha256(f.read()).hexdigest()
    return out


def _version(folder):
    try:
        with open(os.path.join(folder, "hydro", "version.py"), encoding="utf-8") as f:
            m = VERSION_RE.search(f.read())
    except OSError:
        return ""
    return m.group(1) if m else ""


def lock_version(lock_path=None):
    try:
        with open(lock_path or LOCK, encoding="utf-8") as f:
            return str(json.load(f).get("boann_version") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def selfcheck(folder=None, lock_path=None):
    """Problems of the installed Boann copy against BOANN.lock; [] = intact. The comparison is
    on raw bytes (a CRLF conversion counts as a change), as the lock's own."""
    folder = folder or VENDOR
    lock_path = lock_path or LOCK
    if not os.path.isfile(lock_path):
        return ["BOANN.lock missing"]
    try:
        with open(lock_path, encoding="utf-8") as f:
            lock = json.load(f)
        want = lock.get("files")
        if not isinstance(want, dict):
            raise ValueError("no 'files' table")
    except (OSError, ValueError, AttributeError) as e:
        return ["BOANN.lock unreadable: {}".format(e)]
    if not os.path.isdir(folder):
        return ["the Boann folder is missing: {}".format(folder)]
    have = _files(folder)
    problems = []
    for rel in sorted(set(have) | set(want)):
        if rel not in have:
            problems.append("missing: boann/{}".format(rel))
        elif rel not in want:
            problems.append("unexpected file: boann/{}".format(rel))
        elif have[rel] != want[rel]:
            problems.append("changed: boann/{}".format(rel))
    v = _version(folder)
    if v != lock.get("boann_version"):
        problems.append("BOANN_VERSION {} != BOANN.lock's {}".format(v or "?", lock.get("boann_version")))
    return problems


def status_line(check=None, version=None):
    """One line: intact with the Boann version, or the problems and what to do."""
    try:
        problems = (check or selfcheck)()
        version = version if version is not None else lock_version()
    except Exception as e:                                       # noqa: BLE001 - a status line
        return "Boann engine copy self-check: could not run ({}). Reinstall DamIT Runner.".format(e)
    if not problems:
        return "Boann engine copy self-check: intact (Boann {})".format(version or "?")
    shown = "; ".join(problems[:MAX_SHOWN])
    if len(problems) > MAX_SHOWN:
        shown += "; and {} more".format(len(problems) - MAX_SHOWN)
    return ("Boann engine copy self-check: {} problem{} (Boann {}): {}. Reinstall DamIT "
            "Runner.".format(len(problems), "" if len(problems) == 1 else "s", version or "?", shown))


def log_selfcheck(tag="DamIT Runner"):
    """Run selfcheck() at the plugin's start-up and write a failed check to the QGIS message log
    under `tag` (stderr outside QGIS). Returns the problems; never raises, never blocks start-up."""
    try:
        problems = selfcheck()
    except Exception as e:                                       # noqa: BLE001
        problems = ["selfcheck failed: {}".format(e)]
    if problems:
        text = status_line(lambda: problems)
        try:
            from qgis.core import Qgis, QgsMessageLog
            QgsMessageLog.logMessage(text, tag, getattr(getattr(Qgis, "MessageLevel", Qgis), "Warning"))
        except Exception:                                        # noqa: BLE001 - outside QGIS
            import sys
            sys.stderr.write("{}: {}\n".format(tag, text))
    return problems
