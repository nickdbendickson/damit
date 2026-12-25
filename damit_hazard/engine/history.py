"""Last-run snapshot and comparison, including the incomplete-layer lists.

DamIT Hazard has no ensemble tool. The same comparison a DamSafety ensemble reference run
makes is here: matching class words are not "the same" when the two runs did not evaluate
the same layers. Snapshots without the list are not compared (older files).
"""
import json
import os

from .incomplete import marked_class, tm11_incomplete as _tm11_from_list

SNAPSHOT_FILE = "damit_hazard_last_run.json"
SNAPSHOT_VERSION = 1


def snapshot_path(out_dir):
    return os.path.join(out_dir, "QA", SNAPSHOT_FILE)


def make_snapshot(result):
    """The machine snapshot: bare class words, incomplete lists in fields of their own."""
    cfg = result.get("config") or {}
    return {
        "version": SNAPSHOT_VERSION,
        "time": result.get("run_date"),
        "preset": cfg.get("preset"),
        "suggested_class": result.get("suggested_class"),
        "suggested_label": result.get("suggested_label"),
        "incomplete": list(result.get("incomplete") or ()),
        "tm11_incomplete": (None if result.get("tm11_incomplete") is None
                            else list(result.get("tm11_incomplete") or ())),
        "nid_id": result.get("nid_id"),
    }


def read_snapshot(out_dir):
    path = snapshot_path(out_dir)
    if not os.path.isfile(path):
        # also accept a snapshot written beside the report (first-run layouts)
        alt = os.path.join(out_dir, SNAPSHOT_FILE)
        path = alt if os.path.isfile(alt) else path
    if not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def write_snapshot(out_dir, snap):
    folder = os.path.join(out_dir, "QA")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, SNAPSHOT_FILE)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)
    return path


def tm11_incomplete(snap):
    """What the TM-11 class of a snapshot did not evaluate, or None when it does not say.
    A snapshot without the field: its incomplete list less the railroads."""
    got = (snap or {}).get("tm11_incomplete")
    if got is None and (snap or {}).get("incomplete") is not None:
        got = _tm11_from_list(snap["incomplete"])
    return got


def _list_changed(before, now):
    """True when both sides recorded a list and they differ. None: older, not recorded."""
    return before is not None and now is not None and list(before) != list(now)


def diff(before, now):
    """(lines, rows) comparing this snapshot with the last run. A changed 'not evaluated'
    list is a difference even when the class words match."""
    rows = []
    if not before:
        return ["No earlier run to compare with."], rows
    b_lab = marked_class(before.get("suggested_label"), before.get("incomplete"))
    n_lab = marked_class(now.get("suggested_label"), now.get("incomplete"))
    lines = ["Compared with the run of {}: {} -> {}.".format(
        before.get("time") or "?", b_lab, n_lab)]
    if before.get("suggested_label") != now.get("suggested_label") or \
            before.get("suggested_class") != now.get("suggested_class"):
        rows.append(["class", before.get("suggested_label"), now.get("suggested_label")])
    if _list_changed(before.get("incomplete"), now.get("incomplete")):
        rows.append(["not evaluated",
                     ", ".join(before.get("incomplete") or ()) or "-",
                     ", ".join(now.get("incomplete") or ()) or "-"])
    b_tm, n_tm = tm11_incomplete(before), tm11_incomplete(now)
    if _list_changed(b_tm, n_tm):
        rows.append(["TM 11 not evaluated",
                     ", ".join(b_tm or ()) or "-",
                     ", ".join(n_tm or ()) or "-"])
    if not rows:
        lines.append("No differences.")
    return lines, rows


def reference_compare(reference, snap):
    """Compare a reference run with the dam's last-run snapshot.

    Returns the reference dict with mismatch (class words differ) and other_layers (the
    incomplete lists differ). Snapshots without the list are not compared on layers.
    Matching class words with other_layers is not "the same".
    """
    ref = dict(reference or {})
    ref.setdefault("mismatch", False)
    ref.setdefault("other_layers", False)
    if not snap or ref.get("status") not in (None, "done"):
        if snap:
            ref["dam_label"] = snap.get("suggested_label")
            ref["dam_time"] = snap.get("time")
            ref["dam_incomplete"] = snap.get("incomplete")
            ref["dam_tm11_incomplete"] = tm11_incomplete(snap)
        return ref
    ref["dam_label"] = snap.get("suggested_label")
    ref["dam_class"] = snap.get("suggested_class")
    ref["dam_time"] = snap.get("time")
    ref["dam_incomplete"] = snap.get("incomplete")
    ref["dam_tm11_incomplete"] = tm11_incomplete(snap)
    ref["dam_text"] = marked_class(snap.get("suggested_label"), snap.get("incomplete"))
    ref["mismatch"] = (snap.get("suggested_label") != ref.get("suggested_label") or
                       snap.get("suggested_class") != ref.get("suggested_class"))
    ref["other_layers"] = any(_list_changed(a, b) for a, b in (
        (snap.get("incomplete"), ref.get("incomplete")),
        (tm11_incomplete(snap), ref.get("tm11_incomplete"))))
    return ref


def reference_text(ref):
    """The sentence a report / log shows for a reference-run comparison."""
    if not ref:
        return ""
    now = marked_class(ref.get("suggested_label"), ref.get("incomplete"))
    last = ref.get("dam_text") or marked_class(ref.get("dam_label"), ref.get("dam_incomplete"))
    when = ref.get("dam_time") or ""
    if ref.get("mismatch"):
        return ("The reference run gives {}, the last run ({}) {}: the classification is "
                "not reproduced - find out why before using these numbers.".format(
                    now, when, last))
    if ref.get("other_layers"):
        return ("The reference run gives {}, the last run ({}) {}: the same classes, but "
                "the two did not evaluate the same layers - check the layers before using "
                "these numbers.".format(now, when, last))
    if ref.get("dam_label"):
        return "Reference run: {} - the same as the last run.".format(now)
    return "Reference run: {} (no last-run snapshot to compare with).".format(now)
