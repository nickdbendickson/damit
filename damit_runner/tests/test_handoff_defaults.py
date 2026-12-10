"""F19: classification hand-off defaults to DamIT Hazard, not ND Hazard alone."""
import unittest

from damit_runner.core import handoff as H
from damit_runner.core import chain as CH


class HandoffDefaults(unittest.TestCase):
    def test_classify_prefers_damit(self):
        self.assertEqual(H.DEFAULT_IDS["classify"][0], "damit:classify")
        self.assertIn("ndhazard:classify", H.DEFAULT_IDS["classify"])

    def test_chain_classify_is_damit(self):
        self.assertEqual(CH.ALGS["classify"], "damit:classify")
        self.assertEqual(CH.STAGE_TOOLS["classify"], ("damit", "classify"))
        self.assertEqual(CH.STAGE_TOOLS["screening"], ("damit_screen", "window"))
        self.assertEqual(CH._plugin_of("damit:classify"), "DamIT Hazard")
        self.assertEqual(CH._plugin_of("damit_screen:runchain"), "DamIT Screener")


class OfflinePackImport(unittest.TestCase):
    def test_compat_exposes_offline_pack(self):
        from damit_runner.compat import offline_pack as OP
        self.assertTrue(hasattr(OP, "ND_BBOX"))
        self.assertTrue(callable(OP.open_pack))
        self.assertTrue(callable(OP.intersects_rect))


if __name__ == "__main__":
    unittest.main()
