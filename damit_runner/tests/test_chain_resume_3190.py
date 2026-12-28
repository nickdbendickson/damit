"""3.190.0: a rerun stage drops later records, and a corrected dam row runs again."""
import os
import shutil
import tempfile
import unittest

from damit_runner.core import chain as CH


def _cv(**kw):
    vals = {(CH.PLUGIN, CH.TOOL, k): v for k, v in kw.items()}
    cv, probs = CH.chain_values(vals)
    if probs:
        raise AssertionError(probs)
    return vals, cv


class _Ops(object):
    def __init__(self, flood):
        self.flood = flood
        self.calls = []

    def run(self, stage, dam):
        self.calls.append(stage)
        os.makedirs(dam.folder, exist_ok=True)
        path = os.path.join(dam.folder, stage + ".out")
        with open(path, "w") as fh:
            fh.write(stage)
        out = {CH.REQUIRED_OUTPUT[stage]: path}
        flood = os.path.join(dam.folder, "flood.txt")
        if stage == "runner":
            with open(flood, "w") as fh:
                fh.write(self.flood)
        if stage == "classify":
            with open(flood) as fh:
                out["nd_class"] = fh.read()
        return out


class ChainResume3190(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="chain3190_")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def _dam(self, method="0", **kw):
        vals, cv = _cv(OUT_FOLDER=self.root, SCREENING=False, **kw)
        vals[(CH.PLUGIN, "batch", "METHOD")] = method
        # fingerprint uses stage tool rows; changing METHOD on the runner tool is enough
        vals[("damit_run", "batch", "METHOD")] = method
        cv, _ = CH.chain_values(vals)
        return CH.Dam("A", os.path.join(self.root, "A"), vals, cv, mode="skip")

    def test_a_rerun_drops_later_stages_when_the_run_stops(self):
        dam = self._dam("0")
        self.assertEqual(CH.run_dam(dam, _Ops("Low"))["ND_Class"], "Low")
        stopped = self._dam("3", STOP_AFTER=CH.STOP_STAGES.index("runner"))
        row = CH.run_dam(stopped, _Ops("High"))
        self.assertTrue(row["Status"].startswith("stopped after"), row)
        self.assertEqual(row["ND_Class"], "")
        ops = _Ops("High")
        row = CH.run_dam(self._dam("3"), ops)
        self.assertEqual(row["Status"], "done")
        self.assertEqual(row["ND_Class"], "High")
        self.assertEqual(ops.calls[-1], "classify")

    def test_mixed_state_from_an_earlier_runner_is_not_kept(self):
        dam = self._dam()
        CH.run_dam(dam, _Ops("Low"))
        st = CH.load_state(dam.folder)
        st["stages"]["classify"].update(started="2026-12-01T10:00:00",
                                        finished="2026-12-01T10:01:00")
        st["stages"]["runner"].update(started="2026-12-02T10:00:00",
                                      finished="2026-12-02T10:30:00")
        CH.save_json(os.path.join(CH.chain_dir(dam.folder), CH.STATE_NAME), st)
        with open(os.path.join(dam.folder, "flood.txt"), "w") as fh:
            fh.write("High")
        ops = _Ops("High")
        row = CH.run_dam(dam, ops)
        self.assertEqual(ops.calls, ["classify"])
        self.assertEqual(row["ND_Class"], "High")

    def test_a_corrected_dam_row_runs_again(self):
        dam = self._dam()
        dam.dam_inputs = {"HEIGHT_FT": 10.0, "(position)": "Point (1 2)"}
        CH.run_dam(dam, _Ops("Low"))
        ops = _Ops("Low")
        row = CH.run_dam(dam, ops)
        self.assertEqual(ops.calls, [])
        dam2 = self._dam()
        dam2.dam_inputs = {"HEIGHT_FT": 60.0, "(position)": "Point (1 2)"}
        log = []
        row = CH.run_dam(dam2, _Ops("High"), log=log.append)
        self.assertEqual(row["ND_Class"], "High")
        self.assertTrue(any("HEIGHT_FT" in m and "changed" in m for m in log), log)
