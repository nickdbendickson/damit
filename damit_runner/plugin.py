"""DamIT Runner: registers the 'damit_run' Processing provider."""
from qgis.core import QgsApplication


class DamitRunnerPlugin(object):
    def __init__(self, iface):
        self.iface = iface
        self.provider = None

    def initProcessing(self):  # noqa: N802
        from .provider import DamitRunProvider
        self.provider = DamitRunProvider()
        QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):  # noqa: N802
        try:          # 0.17.0: the vendored Boann copy against BOANN.lock, in the message log
            from .compat import boann_check
            boann_check.log_selfcheck("DamIT Runner")
        except Exception:  # noqa: BLE001 - never block the plugin's start-up
            pass
        self.initProcessing()

    def unload(self):
        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None
