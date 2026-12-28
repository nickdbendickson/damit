"""DamIT port of DamSafety Runner tests/test_trace_cancel.py (Runner 3.191.1)."""
import numpy as np

from damit_runner.core import terrain
from damit_runner.core.lisflood import Cancelled
from damit_runner.tests._dwr_registry import test
from damit_runner.tests._dwr_registry import make_case  # noqa: E402


@test
def priority_flood_honours_cancel():
    """A cancel mid-fill raises Cancelled and does not finish the heap."""
    z = np.full((200, 200), 10.0)
    z[20:180, 20:180] = 5.0
    calls = {"n": 0}

    def cancel():
        calls["n"] += 1
        return calls["n"] >= 2          # first poll continues; second aborts

    try:
        terrain.priority_flood(z, cancel=cancel)
    except Cancelled:
        assert calls["n"] >= 2
        return
    raise AssertionError("priority_flood ignored cancel")


@test
def priority_flood_without_cancel_still_fills():
    z = np.full((20, 20), 10.0)
    z[5:15, 5:15] = 5.0
    f = terrain.priority_flood(z)
    assert f[10, 10] >= 10.0 - 1e-9


@test
def trace_downstream_honours_cancel_before_walk():
    """Cancel that trips during the fill aborts before a path is returned."""
    from damit_runner.core.grid import Grid

    z = np.linspace(50.0, 0.0, 80).reshape(1, -1).repeat(40, axis=0)
    g = Grid(z, 0.0, 40.0 * 10.0, 10.0)
    try:
        terrain.trace_downstream(g, (5.0, 200.0), 500.0, cancel=lambda: True)
    except Cancelled:
        return
    raise AssertionError("trace_downstream ignored cancel")


DamSafetyTests = make_case(__name__)
