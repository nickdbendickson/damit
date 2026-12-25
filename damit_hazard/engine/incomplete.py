"""A class made without a layer the methods need is a minimum.

The class word stays first. Machine fields keep the bare word; people read the mark after it:
"Low - INCOMPLETE (structures)". TM-11 / USBR does not use railroads, so those are left out of
the TM-11 list (DWR_Plugins DamSafety_Hazard PR #807).
"""

KIND_OF = {"structures": ("structure", "facility"), "roads": ("road",), "railroads": ("rail",)}
LAYER_KEYS = {
    "structures": ("STRUCTURES", "ADDRESS_POINTS", "FACILITIES"),
    "roads": ("ROADS",),
    "railroads": ("RAIL",),
}


def incomplete_text(incomplete):
    """"INCOMPLETE (structures, roads)", or "" when everything was evaluated."""
    names = ", ".join(str(x) for x in incomplete or ())
    return "INCOMPLETE ({})".format(names) if names else ""


def marked_class(cls, incomplete):
    """The class word with its incomplete mark after it (as given when complete or empty)."""
    mark = incomplete_text(incomplete)
    return "{} - {}".format(cls, mark) if cls and mark else cls


def classes_text(label, incomplete=None, tm11_label=None, tm11_incomplete=None):
    """The suggested class with its mark; when a TM-11 class is also given, both."""
    left = marked_class(label, incomplete)
    if tm11_label is None:
        return left
    return "{} / TM 11 {}".format(left, marked_class(tm11_label, tm11_incomplete))


def incomplete_marks(incomplete, tm11_incomplete=None):
    """The marks alone, for a message beside bare class words."""
    bits = []
    if incomplete:
        bits.append(incomplete_text(incomplete))
    if tm11_incomplete and list(tm11_incomplete) != list(incomplete or ()):
        bits.append("TM 11 " + incomplete_text(tm11_incomplete))
    return ", ".join(bits)


def evaluated_from_layers(layer_keys):
    """{structures, roads, railroads: bool} from the Processing layer keys that were given."""
    keys = set(layer_keys or ())
    return {name: any(k in keys for k in LAYER_KEYS[name]) for name in LAYER_KEYS}


def _needed(cfg):
    """Which of structures / roads / railroads the enabled methods score."""
    methods = cfg.get("methods") or {}
    need = {"structures": False, "roads": False, "railroads": False}
    struct_methods = {"M1", "M2", "M3", "M4a", "M4b", "M4c", "M5", "M6", "M7", "M10a", "M10b"}
    road_methods = {"M8a", "M8b", "M8c", "M8d", "M8e", "M8f", "M8g"}
    rail_methods = {"M9a", "M9b", "M9c"}
    for mid, e in methods.items():
        if mid in struct_methods:
            need["structures"] = True
        if mid in road_methods:
            need["roads"] = True
        if mid == "M1" and "passenger_vehicles" in ((e.get("params") or {}).get("charts") or []):
            need["roads"] = True
        if mid in rail_methods:
            need["railroads"] = True
    return need


def not_evaluated(cfg, evaluated, structs_failed=0):
    """What this configuration did not evaluate, in the DamSafety wording.

    evaluated: {structures, roads, railroads: bool}. A missing key is treated as evaluated
    (an engine call that does not say). Railroads stay on the ND / general list; TM-11 drops
    them with tm11_incomplete().
    """
    evaluated = evaluated or {}
    need = _needed(cfg)
    inc = []
    for name in ("structures", "roads", "railroads"):
        if need[name] and evaluated.get(name, True) is False:
            inc.append(name)
    n_failed = int(structs_failed or 0)
    if n_failed and evaluated.get("structures", True) is not False and need["structures"]:
        inc.append("structures ({} could not be evaluated)".format(n_failed))
    return inc


def tm11_incomplete(incomplete):
    """The TM-11 / USBR list: the same, without railroads (TM-11 does not use them)."""
    if incomplete is None:
        return None
    return [x for x in incomplete if x != "railroads"]


def uses_tm11(cfg):
    methods = cfg.get("methods") or {}
    return "M1" in methods or "M5" in methods or (cfg.get("preset") in ("USBR", "USBR_TM11"))


def note(incomplete, tm11=False):
    """The note that the lives / the class are a minimum, or ""."""
    mark = incomplete_text(incomplete)
    if not mark:
        return ""
    if tm11:
        return ("{} - not evaluated, so not counted: the lives in jeopardy and the class are a "
                "minimum".format(mark))
    return "{} - not evaluated, so not counted: the class is a minimum".format(mark)


def attach(result, cfg, evaluated=None, structs_failed=0):
    """Write incomplete / tm11_incomplete / marked labels onto a classify() result. The class
    ordinal and the bare suggested_label stay as they are."""
    if evaluated is None:
        result.setdefault("incomplete", [])
        result.setdefault("tm11_incomplete", [] if uses_tm11(cfg) else None)
        result["suggested_label_marked"] = result.get("suggested_label")
        return result
    inc = not_evaluated(cfg, evaluated, structs_failed)
    tm_inc = tm11_incomplete(inc) if uses_tm11(cfg) else None
    # USBR's suggested class is the TM-11 Table 1 class: its mark is the TM-11 list.
    shown = tm_inc if (cfg.get("preset") in ("USBR", "USBR_TM11") and tm_inc is not None) else inc
    result["incomplete"] = inc
    result["tm11_incomplete"] = tm_inc
    result["evaluated"] = dict(evaluated)
    result["suggested_label_marked"] = marked_class(result.get("suggested_label"), shown)
    result["incomplete_note"] = note(shown, tm11=uses_tm11(cfg) and cfg.get("preset") in (
        "USBR", "USBR_TM11"))
    return result
