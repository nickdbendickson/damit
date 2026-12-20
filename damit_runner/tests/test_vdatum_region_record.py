"""DamIT Runner 0.33.1 (audit 2026-12-19, #289): a dam's elevation rules travel with its datum record.

compat/vdatum kept the region (North Dakota's 0 - 500 ft local band and 500 - 3,600 ft ground range, or the
lower 48's ground) in one module-level mutable set by plan(). Two dams in one process - QGIS runs Processing
algorithms as concurrent tasks, and vdatum_run.apply re-enters with a cached record without re-planning - made
the later plan() decide the earlier dam's rules: an ND dam's 480 ft local pool was VERTCON-shifted as real ground,
or a Gulf-coast dam's 15 ft elevations were declared local. plan() now writes the region into its record and
every rule reader takes the record first; the module-level fallback is per thread. Pure Python, no QGIS, no GDAL.
"""
import threading
import unittest

from damit_runner.compat import vdatum as VD
from damit_runner.core import vdatum_run

ABSARAKA = (-97.38, 46.99)          # North Dakota
DENVER = (-104.99, 39.74)           # Colorado
NEW_ORLEANS = (-90.07, 29.95)       # Louisiana, about sea level


class Base(unittest.TestCase):
    def tearDown(self):                 # the North Dakota rules are the module's resting state
        VD.set_region(None, None)


class RecordCarriesTheRegion(Base):
    def test_plan_records_the_region(self):
        self.assertTrue(VD.plan(*ABSARAKA, stated="NAVD88")[VD.REGION_KEY])
        self.assertFalse(VD.plan(*DENVER, stated="NAVD88")[VD.REGION_KEY])
        self.assertTrue(VD.region_is_nd(VD.plan(*ABSARAKA, stated="NAVD88")))
        self.assertFalse(VD.region_is_nd(VD.plan(*NEW_ORLEANS, stated="NAVD88")))

    def test_another_dam_planned_later_does_not_change_a_gulf_coast_record(self):
        rec = VD.plan(*NEW_ORLEANS, stated="NGVD29", values={"top_of_dam_ft": 18.0})
        self.assertTrue(rec["applied"])
        self.assertNotIn("local", rec)
        VD.plan(*ABSARAKA, stated="NAVD88")               # an ND dam planned in the same process
        self.assertTrue(VD.region_is_nd())                 # the module-level fallback moved ...
        self.assertFalse(VD.is_local_elev(18.0, rec))      # ... the record did not
        self.assertEqual(VD.local_check(18.0, rec=rec), (False, ""))
        self.assertEqual(VD.ground_range_ft(rec)[2], "the lower 48 states")
        shifted = VD.convert_ft(18.0, rec, "top_of_dam_ft")
        self.assertAlmostEqual(shifted, 18.0 + rec["shift_ft"], 3)
        self.assertNotIn("local_elev", rec["fields"]["top_of_dam_ft"])

    def test_another_dam_planned_later_does_not_change_an_nd_record(self):
        rec = VD.plan(*ABSARAKA, stated="NGVD29", values={"top_of_dam_ft": 1450.0, "normal_pool_ft": 480.0})
        self.assertTrue(rec["applied"])                    # the top is real: the record is not local
        VD.plan(*DENVER, stated="NAVD88")                  # a Colorado dam planned in the same process
        self.assertFalse(VD.region_is_nd())
        self.assertTrue(VD.is_local_elev(480.0, rec))      # ND's 0 - 500 ft band still holds for this record
        self.assertEqual(VD.convert_ft(480.0, rec, "normal_pool_ft"), 480.0)      # never VERTCON-shifted
        self.assertTrue(rec["fields"]["normal_pool_ft"].get("local_elev"))
        hit, why = VD.local_check(4000.0, rec=rec)
        self.assertTrue(hit)
        self.assertIn("North Dakota", why)

    def test_no_record_falls_back_to_the_thread_setting(self):
        VD.set_region(*DENVER)
        self.assertFalse(VD.is_local_elev(100.0))
        VD.set_region(*ABSARAKA)
        self.assertTrue(VD.is_local_elev(100.0))
        self.assertTrue(VD.is_local_elev(100.0, {"lon": -104.99}))    # a record without a region: the fallback


class RunnerPath(Base):
    """core/vdatum_run reads the rules through the record it holds, not the module state."""

    def test_conv_of_a_cached_record_under_another_dams_region(self):
        rec = VD.plan(*NEW_ORLEANS, stated="NGVD29", values={"top_of_dam_ft": 18.0})
        VD.plan(*ABSARAKA, stated="NAVD88")               # the ND dam's plan() ran since
        got = vdatum_run._conv(15.0, rec, "normal_pool_ft")           # apply() re-entered with the cached record
        self.assertAlmostEqual(got, 15.0 + rec["shift_ft"], 3)        # shifted, not held as "local"
        self.assertEqual(vdatum_run._conv(15.0, rec, "normal_pool_ft"), got)     # recognised on the second call

    def test_dem_units_check_uses_the_records_region(self):
        rec = VD.plan(*DENVER, stated="NAVD88")
        fields = {"top_of_dam_ft": {"source": 5400.0}}
        VD.set_region(*ABSARAKA)
        self.assertIsNone(vdatum_run._dem_units_suspect(5402.0, fields, rec))
        self.assertIn("North Dakota", vdatum_run._dem_units_suspect(5402.0, fields))    # no record: the fallback

    def test_apply_local_checks_the_top_under_the_records_region(self):
        class St:
            pass
        class Dam:
            dam_id = "LA00001"
            top_of_dam_ft = 18.0
        st = St()
        st.vertical_datum = VD.plan(*NEW_ORLEANS, stated="NGVD29", values={"top_of_dam_ft": 18.0})
        st.vertical_datum["dam_id"] = "LA00001"
        VD.convert_ft(18.0, st.vertical_datum, "top_of_dam_ft")
        VD.set_region(*ABSARAKA)                           # another dam's rules are the module state now
        rec, changed = vdatum_run.apply_local(Dam(), st, dem_crest_ft=18.5, log=lambda *_: None)
        self.assertFalse(changed)                          # 18 ft at New Orleans is real ground, not a local datum
        self.assertFalse(rec.get("local"))
        self.assertFalse(rec.get("review"))


class Threads(Base):
    def test_each_thread_keeps_its_own_fallback(self):
        gate = threading.Barrier(2)
        seen = {}

        def worker(name, lonlat):
            VD.set_region(*lonlat)
            gate.wait()                                    # both set; now both read
            seen[name] = VD.region_is_nd()
        ts = [threading.Thread(target=worker, args=("nd", ABSARAKA)),
              threading.Thread(target=worker, args=("co", DENVER))]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(seen, {"nd": True, "co": False})
        self.assertTrue(VD.region_is_nd())                 # the main thread was not touched


if __name__ == "__main__":
    unittest.main()
