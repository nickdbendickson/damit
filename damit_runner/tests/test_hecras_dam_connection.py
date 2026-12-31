"""DamIT port of the dam-connection test of DamSafety Runner tests/test_hecras_reservoir_2d.py (Runner 3.201.0).

A piping breach takes the weir equation at the dam. With the 2D equations HEC-RAS 6.6 reports the pipe flow but
moves no water until the pipe collapses, so the peak is too high."""
import os

import numpy as np

from damit_runner.core import hecras_model as hm
from damit_runner.tests._dwr_registry import make_case, test


def _model_2d():
    m = hm.Model()
    m.name, m.title = "T", "T breach"
    m.perimeter = [(0.0, 0.0), (1000.0, 0.0), (1000.0, 2000.0), (0.0, 2000.0)]
    m.points = np.array([[100.0, 100.0], [900.0, 1900.0]])
    m.reservoir = [(100.0, 1200.0), (900.0, 1200.0), (900.0, 1900.0), (100.0, 1900.0)]
    m.elev_volume = [(1000.0, 0.0), (1010.0, 100.0)]
    m.conn_line = [(0.0, 1000.0), (1000.0, 1000.0)]
    m.weir = [(0.0, 1010.0), (1000.0, 1010.0)]
    m.bc_line = [(0.0, 10.0), (0.0, 20.0)]
    m.initial_wse = 1010.0
    m.reservoir_mode = "2d"
    m.ic_points = [(hm.IC_POINT_NAME, 500.0, 1500.0)]
    return m


@test
def hecras_piping_breach_takes_the_weir_equation_at_the_dam():
    # HEC-RAS 6.6 reports pipe flow but moves no water when the dam takes the 2D equations
    def line(m):
        got = [ln for ln in hm.geometry_text(m).split("\r\n")
               if ln.startswith("Conn OverFlow Method 2D=")]
        assert len(got) == 1, got
        return got[0].split("=")[1]
    keep = os.environ.pop(hm.DAM_OVERFLOW_2D_ENV, None)
    try:
        m = _model_2d()
        m.breach = {"piping": True}
        assert line(m) == "False"
        m.breach = {"piping": False}
        assert line(m) == "True"
        os.environ[hm.DAM_OVERFLOW_2D_ENV] = "0"
        assert line(m) == "False"
        os.environ[hm.DAM_OVERFLOW_2D_ENV] = "1"
        m.breach = {"piping": True}
        assert line(m) == "True"
    finally:
        os.environ.pop(hm.DAM_OVERFLOW_2D_ENV, None)
        if keep is not None:
            os.environ[hm.DAM_OVERFLOW_2D_ENV] = keep


DamSafetyTests = make_case(__name__)
