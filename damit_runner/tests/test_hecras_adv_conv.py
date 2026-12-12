"""DamIT port of the unit half of DamSafety Runner tests/test_hecras_adv_conv.py (DWR_Plugins
4a0310e4, Runner 3.159.0). The plan-byte tests need DamSafety's test_hecras_p0 fixture, which
DamIT does not carry; the settings and the 2D block lines are the same checks, and they never
launch HEC-RAS."""
from damit_runner.core import hecras_model as hm
from damit_runner.core import hecras_solver as hs
from damit_runner.tests._dwr_registry import test

ADV_KEYS = ("UNET D2 Advanced Convergence", "UNET D2 WS Max Tol", "UNET D2 WS RMS Tol",
            "UNET D2 WS Stall Tol")


def _raises(fn, *a, **k):
    try:
        fn(*a, **k)
    except hs.SolverSettingError as e:
        return str(e)
    raise AssertionError("no SolverSettingError")


@test
def hecras_adv_conv_settings_default_off_env_option_and_bad_values():
    s = hs.settings({}, environ={})
    assert s["adv_conv"] is False and s["adv_ws_max_tol"] == 0.15
    assert s["adv_ws_rms_tol"] == 0.002 and s["adv_stall_tol"] == 1.0 and s["ras_target"] == "6.6"
    assert {k: s[k] for k in hs.DEFAULTS} == hs.DEFAULTS
    assert hs.ENV["adv_conv"] == "NDBREACH_HECRAS_ADV_CONV"
    assert hs.ENV["ras_target"] == "NDBREACH_HECRAS_RAS_TARGET"
    assert hs.changed(s) == [(k, hs.OLD[k], s[k]) for k in hs.DEFAULTS if hs.OLD[k] != s[k]]
    assert not [k for k, _, _ in hs.changed(s) if k.startswith("adv_") or k == "ras_target"]
    # environment, then the build option over it
    env = {"NDBREACH_HECRAS_ADV_CONV": "on", "NDBREACH_HECRAS_ADV_WS_MAX_TOL": "0.2",
           "NDBREACH_HECRAS_ADV_WS_RMS_TOL": "0.004", "NDBREACH_HECRAS_ADV_STALL_TOL": "2",
           "NDBREACH_HECRAS_RAS_TARGET": "7.0"}
    s = hs.settings({}, environ=env)
    assert (s["adv_conv"], s["adv_ws_max_tol"], s["adv_ws_rms_tol"], s["adv_stall_tol"],
            s["ras_target"]) == (True, 0.2, 0.004, 2.0, "7.0")
    assert {s["_source"][k] for k in ("adv_conv", "adv_ws_max_tol", "ras_target")} == {"env"}
    s = hs.settings({"solver": {"adv_conv": False, "adv_ws_max_tol": 0.3}}, environ=env)
    assert s["adv_conv"] is False and s["adv_ws_max_tol"] == 0.3
    assert s["_source"]["adv_conv"] == "option" and s["_source"]["adv_ws_rms_tol"] == "env"
    # ras_target takes 7.0.2 / 6.6 / a number
    assert hs.settings({"solver": {"ras_target": "7.0.2"}}, environ={})["ras_target"] == "7.0"
    assert hs.settings({"solver": {"ras_target": 6.6}}, environ={})["ras_target"] == "6.6"
    # on at 6.6 and 7.0 is fine
    assert hs.settings({"solver": {"adv_conv": True, "ras_target": "6.6"}}, environ={})["adv_conv"]
    assert hs.settings({"solver": {"adv_conv": True, "ras_target": "7.0"}}, environ={})["adv_conv"]
    # bad values name the variable
    for env_, word in (({"NDBREACH_HECRAS_ADV_CONV": "maybe"}, "ADV_CONV"),
                       ({"NDBREACH_HECRAS_ADV_WS_MAX_TOL": "0"}, "ADV_WS_MAX_TOL"),
                       ({"NDBREACH_HECRAS_ADV_WS_MAX_TOL": "5"}, "ADV_WS_MAX_TOL"),
                       ({"NDBREACH_HECRAS_ADV_WS_MAX_TOL": "x"}, "ADV_WS_MAX_TOL"),
                       ({"NDBREACH_HECRAS_ADV_WS_RMS_TOL": "0"}, "ADV_WS_RMS_TOL"),
                       ({"NDBREACH_HECRAS_ADV_WS_RMS_TOL": "0.9"}, "ADV_WS_RMS_TOL"),
                       ({"NDBREACH_HECRAS_ADV_STALL_TOL": "0"}, "ADV_STALL_TOL"),
                       ({"NDBREACH_HECRAS_ADV_STALL_TOL": "101"}, "ADV_STALL_TOL"),
                       ({"NDBREACH_HECRAS_RAS_TARGET": "six"}, "RAS_TARGET"),
                       ({"NDBREACH_HECRAS_RAS_TARGET": "6"}, "RAS_TARGET"),
                       ({"NDBREACH_HECRAS_RAS_TARGET": "12.0"}, "RAS_TARGET")):
        assert word in _raises(hs.settings, {}, environ=env_), env_
    # RMS must stay under the max tolerance (only checked when the option is on)
    pair = {"NDBREACH_HECRAS_ADV_WS_MAX_TOL": "0.05", "NDBREACH_HECRAS_ADV_WS_RMS_TOL": "0.05"}
    assert hs.settings({}, environ=pair)["adv_conv"] is False
    assert "ADV_WS_RMS_TOL" in _raises(hs.settings, {"solver": {"adv_conv": True}}, environ=pair)


@test
def hecras_adv_conv_refused_below_ras_6_6():
    for tgt in ("6.5", "6.0", "5.0", "4.2"):
        msg = _raises(hs.settings, {"solver": {"adv_conv": True, "ras_target": tgt}}, environ={})
        assert "6.6" in msg and "ADV_CONV" in msg and "RAS_TARGET" in msg, msg
    msg = _raises(hs.settings, {}, environ={"NDBREACH_HECRAS_ADV_CONV": "1",
                                            "NDBREACH_HECRAS_RAS_TARGET": "6.1"})
    assert "6.6" in msg, msg
    # off below 6.6 is fine: nothing is written
    s = hs.settings({"solver": {"adv_conv": False, "ras_target": "6.0"}}, environ={})
    assert s["adv_conv"] is False and s["ras_target"] == "6.0"


class _M:
    """The attributes _d2_block reads."""
    tolerances = dict(hm.TOLERANCES["default"])
    ic_time_hr = 0.5
    ic_ramp_frac = 0.5
    d2_cores = 4


@test
def hecras_adv_conv_d2_block_off_is_unchanged_and_on_inserts_four_lines_in_order():
    m = _M()
    off = hm._d2_block(m, 1)
    assert not [x for x in off if x.startswith(ADV_KEYS)]
    assert hm.adv_conv_lines(m) == []
    m.adv_conv = None
    assert hm._d2_block(m, 1) == off
    m.adv_conv = {"ws_max_tol": 0.15, "ws_rms_tol": 0.002, "stall_tol": 1.0}
    on = hm._d2_block(m, 1)
    k = [i for i, x in enumerate(on) if x.startswith("UNET D2 Max Iterations=")][0]
    assert on[k + 1:k + 5] == ["UNET D2 Advanced Convergence=" + hm.ADV_CONV_ON,
                               "UNET D2 WS Max Tol=0.15", "UNET D2 WS RMS Tol=0.002",
                               "UNET D2 WS Stall Tol=1"]
    assert on[k + 5].startswith("UNET D2 Equation=")
    assert on[:k + 1] == off[:k + 1] and on[k + 5:] == off[k + 1:]      # nothing else moves
    # the one constant that sets the value for 'ticked'
    assert hm.ADV_CONV_ON == "-1"
    assert on[k + 1].count("=") == 1 and hm.ADV_CONV_ON in on[k + 1]


from damit_runner.tests._dwr_registry import make_case  # noqa: E402

DamSafetyTests = make_case(__name__)
