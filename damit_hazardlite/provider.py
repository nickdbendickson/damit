import os

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon

from .algorithms.classify import ClassifyLite

PROVIDER_ID = "damit_lite"      # distinct from damit (DamIT Hazard, damit:classify), nddam and ndbreach


def plugin_version():
    """version= from metadata.txt, so the text shown in QGIS cannot drift from the release."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "metadata.txt"),
                  encoding="utf-8") as fh:
            for ln in fh:
                if ln.startswith("version="):
                    return ln.split("=", 1)[1].strip()
    except OSError:
        pass
    return "?"


class DamitLiteProvider(QgsProcessingProvider):
    def loadAlgorithms(self):  # noqa: N802
        self.addAlgorithm(ClassifyLite())

    def id(self):
        return PROVIDER_ID

    def name(self):
        return "DamIT Hazard Lite"

    def longName(self):  # noqa: N802
        return "DamIT Hazard Lite {}".format(plugin_version())

    def icon(self):
        return QIcon(os.path.join(os.path.dirname(__file__), "icon.svg"))
