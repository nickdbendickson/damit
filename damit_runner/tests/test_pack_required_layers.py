"""DamIT Runner 0.25.0 (DWR_Plugins issue #564): the offline pack layers DamIT requires are the
structure layers less the ND-only ones - NSI_structures and USA_Structures, not the ND GIS Hub
address points. A tiny format-2 manifest in a temp folder; nothing else is read."""
import json
import os
import tempfile
import unittest

from damit_runner.compat import damdata as DD
from damit_runner.compat import packcheck as PC


def _pack(folder, names):
    os.makedirs(folder, exist_ok=True)
    m = {"format": "nd-dam-hazard-offline-pack", "format_version": 2, "layout": "gpkg",
         "created": "2026-12-06T00:00:00",
         "datasets": {n: {"file": "structures/{}.gpkg".format(n), "layer": n, "count": 1,
                          "status": "complete"} for n in names}}
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(m, fh)
    with open(os.path.join(folder, "LAYERS.txt"), "w", encoding="utf-8") as fh:
        fh.write("test pack\n")
    return folder


class PackRequiredLayers(unittest.TestCase):
    def test_the_required_set_is_the_structure_layers_without_nd_ones(self):
        self.assertEqual(DD.REQUIRED_PACK_LAYERS, ("NSI_structures", "USA_Structures"))
        self.assertNotIn("NDGISHUB_address_points", DD.REQUIRED_PACK_LAYERS)

    def test_a_pack_without_the_outlines_is_an_error_the_address_points_are_not(self):
        with tempfile.TemporaryDirectory() as d:
            pack = _pack(os.path.join(d, "pack"), ["NSI_structures"])
            res = PC.check_pack(pack, required=DD.REQUIRED_PACK_LAYERS, deep=False)
            self.assertIn("USA_Structures", res.missing_required)
            self.assertNotIn("NDGISHUB_address_points", res.missing_required)
            self.assertTrue(any("REQUIRED" in line for line in res.lines(notes=False)))


if __name__ == "__main__":
    unittest.main()
