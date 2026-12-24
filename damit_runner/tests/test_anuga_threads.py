"""DamIT port of the thread-count rules in DamSafety Runner tests/test_anuga_threads.py.

Runner 3.172.0 (#760): on Apple Silicon the automatic count is the performance cores.
The worker launch, checkpoint and model-run cases in that file need ANUGA and are not
ported here. The resolve rule and apply_threads are pure.
"""
import os
import types

from damit_runner.core import anuga_model as AM
from damit_runner.core import anuga_worker as AW
from damit_runner.tests._dwr_registry import make_case, test


@test
def anuga_threads_resolve_rule():
    r = AM.resolve_threads
    assert r(3, env={}, cpus=8)[0] == 3
    assert r(6, env={AM.THREADS_ENV: "2"}, cpus=8)[0] == 6
    assert r(0, env={}, cpus=8) == (4, "automatic: min(8 CPUs - 2, 4)")
    assert r(None, env={}, cpus=5)[0] == 3
    assert r(0, env={}, cpus=2)[0] == 1 and r(0, env={}, cpus=1)[0] == 1
    assert r(0, env={}, cpus=64)[0] == 4
    n, why = r(0, env={AM.THREADS_ENV: "6"}, cpus=8)
    assert n == 6 and why == "NDBREACH_ANUGA_THREADS=6", why
    for bad in ("0", "-2", "lots"):
        n, why = r(0, env={AM.THREADS_ENV: bad}, cpus=8)
        assert n == 4 and "ignored" in why, (bad, why)
    assert r(0, env={AM.THREADS_ENV: " "}, cpus=8)[0] == 4
    assert r("x", env={}, cpus=8)[0] == 4
    assert AM.cpu_count() >= 1
    assert r(4.0, env={}, cpus=8)[0] == 4 and r("3", env={}, cpus=8)[0] == 3
    n, _ = r(0, env={})
    assert 1 <= n <= max(AM.AUTO_THREADS_MAX, AM.performance_cores() or 0)


@test
def anuga_threads_apple_performance_cores():
    """On Apple Silicon (perf_cores known) the automatic count is the performance cores,
    at most the CPUs. An explicit count or NDBREACH_ANUGA_THREADS still wins."""
    r = AM.resolve_threads
    assert r(0, env={}, cpus=12, perf_cores=8) == (8, "automatic: 8 performance cores of 12 CPUs")
    assert r(0, env={}, cpus=4, perf_cores=8)[0] == 4
    assert r(0, env={AM.THREADS_ENV: "3"}, cpus=12, perf_cores=8)[0] == 3
    assert r(5, env={}, cpus=12, perf_cores=8)[0] == 5
    assert r(0, env={}, cpus=12, perf_cores=0)[0] == 4
    assert r(0, env={}, cpus=8) == (4, "automatic: min(8 CPUs - 2, 4)")
    pc = AM.performance_cores()
    assert pc is None or pc >= 1


@test
def anuga_threads_apply_is_harmless_without_openmp():
    calls = []

    def setter(n, verbose=True):
        calls.append(n)

    ok = types.SimpleNamespace(set_omp_num_threads=setter, get_omp_num_threads=lambda: 4)
    old = os.environ.get("OMP_NUM_THREADS")
    try:
        assert AW.apply_threads(ok, 4) == (4, "") and calls == [4]
        assert os.environ["OMP_NUM_THREADS"] == "4"

        def broken(n, verbose=True):
            raise ImportError("no sw_domain_openmp_ext")
        n, note = AW.apply_threads(types.SimpleNamespace(set_omp_num_threads=broken,
                                                         get_omp_num_threads=lambda: 1), 4)
        assert n == 1 and "failed" in note, note
        n, note = AW.apply_threads(types.SimpleNamespace(), 4)
        assert n is None and "no set_omp_num_threads" in note, note
        calls.clear()
        assert AW.apply_threads(ok, 0) == (4, "") and calls == []
    finally:
        if old is None:
            os.environ.pop("OMP_NUM_THREADS", None)
        else:
            os.environ["OMP_NUM_THREADS"] = old


DamSafetyTests = make_case(__name__)
