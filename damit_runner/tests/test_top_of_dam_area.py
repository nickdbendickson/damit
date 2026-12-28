"""3.190.0: the surface area matched by name is the area at the top of dam, never the
normal-pool area. DamIT field names live in core/data_conventions.py."""
import unittest

from damit_runner.core import breach as br
from damit_runner.core import data_conventions as nd_data
from damit_runner import wizard_logic as wl

DWR = ["fid", "structure_id", "dam_name", "national_id", "max_dam_height", "normal_vol",
       "max_pool_vol", "normal_area", "max_pool_area", "dam_length", "top_width"]
DWR_SHP = ["structure_", "dam_name", "national_i", "max_dam_he", "max_pool_v", "normal_are",
           "max_pool_a"]


class TopOfDamArea(unittest.TestCase):
    def test_the_area_field_is_the_maximum_pool_area(self):
        for names, want in ((DWR, "max_pool_area"), (DWR_SHP, "max_pool_a"),
                            (["NIDID", "SURFACE_AREA"], "SURFACE_AREA"),
                            (["normal_area", "MAX_SURFACE_AREA", "surface_area"],
                             "MAX_SURFACE_AREA")):
            for order in (names, names[::-1]):
                m, _how = nd_data.suggest_fields(order)
                self.assertEqual(m.get("F_AREA"), want, (order, m))
                self.assertEqual(nd_data.normal_area_note(order, m), "", order)
        for only in ("normal_area", "normal_are", "Normal_Surface_Area", "NORMAL_POOL_AREA"):
            m, how = nd_data.suggest_fields(["NIDID", "max_dam_height", "max_pool_vol", only])
            self.assertNotIn("F_AREA", m, (only, m))
            note = nd_data.normal_area_note(["NIDID", only], m)
            self.assertIn(only, note)
            self.assertIn("normal pool", note)
            self.assertIn("blank", note)
            self.assertIn(note, how)
        g = wl.field_mapping(["national_id", "max_dam_height", "max_pool_vol", "normal_area"])
        self.assertNotIn("F_AREA", g["mapping"])
        self.assertTrue(any("normal pool" in h for h in g["how"]), g)

        def peak(ac):
            return br.make_hydrograph(br.DamData(
                dam_id="X", dam_height_ft=27.5, storage_top_acft=1615.5, top_of_dam_ft=100.0,
                surface_area_top_ac=ac),
                br.METHOD_PIPING).peak_cfs
        # a normal-pool area makes the peak lower than the default shape or the top-of-dam area
        self.assertLess(peak(90.0), peak(None))
        self.assertLess(peak(90.0), peak(154.5))
