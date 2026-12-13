"""DamIT port of the hermetic half of DamSafety Runner tests/test_v3165.py (DWR_Plugins 02f5ae74,
Runner 3.165.0): LISFLOOD-FP's FV2 / MWDG2 (and HWFV1, ACC_NUGRID) solvers are CUDA-only in 8.3, so a
build without CUDA refuses FV2 / MWDG2 at job preparation and check_lisflood reports them as not run.
The test bodies are DamSafety's, with the import paths changed. Left out: the run_dam test and the
model test on the real build, which need DamSafety's test_v320 / test_v3160 fixtures and a
LISFLOOD-FP build, neither of which DamIT's tests carry."""
import os
import shutil
import tempfile
from unittest import mock

from damit_runner.tests._dwr_registry import test

CPU_BUILD = b"\x7fELF.." + b"Using FV2 2D SWE solver\n" + b"ERROR: lisflood has not been compiled " \
    b"with CUDA support. Aborting..."
CUDA_BUILD = b"\x7fELF.." + b"Using FV2 2D SWE solver\n" + b"Using CUDA device: %i\t"
GOOD = {"ok": True, "patched": True, "velocity": True, "message": ""}


def _tmp():
    return tempfile.mkdtemp(prefix="damit_v3165_")


def _exe(d, name, data):
    p = os.path.join(d, name)
    with open(p, "wb") as f:
        f.write(data)
    return p


def _settings(**kw):
    from damit_runner.core import workflow
    st = workflow.RunSettings()
    for k, v in kw.items():
        setattr(st, k, v)
    return st


def _check_calls(calls):
    """check_lisflood stubbed to pass; each solver it is asked about is recorded in `calls`."""
    def fake(exe, workdir, solver="acc", sgc=False):
        calls.append(solver)
        return dict(GOOD)
    return mock.patch("damit_runner.core.lisflood.check_lisflood", fake)


@test
def v3165_build_is_told_from_the_executable_without_running_it():
    from damit_runner.core import lisflood as lf
    d = _tmp()
    try:
        assert lf.lisflood_has_cuda(_exe(d, "cpu", CPU_BUILD)) is False
        assert lf.lisflood_has_cuda(_exe(d, "gpu", CUDA_BUILD)) is True
        assert lf.lisflood_has_cuda(_exe(d, "other", b"MZ not a flood model")) is None
        assert lf.lisflood_has_cuda(os.path.join(d, "missing")) is None
        assert lf.lisflood_has_cuda("") is None and lf.lisflood_has_cuda(None) is None
        # a marker that straddles the read chunk is still found
        pad = b"x" * ((1 << 20) - 5)
        assert lf.lisflood_has_cuda(_exe(d, "edge", pad + CUDA_BUILD)) is True
        # the answer follows the file when it is rebuilt in place
        p = _exe(d, "swap", CPU_BUILD)
        assert lf.lisflood_has_cuda(p) is False
        _exe(d, "swap", CUDA_BUILD + b" rebuilt")
        assert lf.lisflood_has_cuda(p) is True
    finally:
        shutil.rmtree(d, ignore_errors=True)


@test
def v3165_fv2_and_mwdg2_are_refused_at_job_prep_on_a_cpu_build():
    from damit_runner.core import lisflood as lf, workflow, breach as br
    d = _tmp()
    try:
        exe = _exe(d, "lisflood_cpu", CPU_BUILD)
        for s in (lf.SOLVER_FV2, lf.SOLVER_MWDG2):
            calls = []
            with _check_calls(calls):
                try:
                    workflow._check_solver(_settings(lisflood_solver=s, lisflood_exe=exe), d)
                    raise AssertionError("must be refused")
                except br.BreachInputError as e:
                    msg = str(e)
                for needle in (lf.SOLVER_SHORT[s], "CUDA", "legacy solver", "ACC", "Boann", exe):
                    assert needle in msg, (needle, msg)
            assert calls == [], "the build is refused before the synthetic channel is run"
        calls = []
        with _check_calls(calls):
            workflow._check_solver(_settings(lisflood_exe=exe), d)       # ACC is fine
        assert calls == []
    finally:
        shutil.rmtree(d, ignore_errors=True)


@test
def v3165_a_cuda_build_or_an_unknown_build_still_gets_the_solver_check():
    from damit_runner.core import lisflood as lf, workflow
    d = _tmp()
    try:
        for name, data in (("gpu", CUDA_BUILD), ("other", b"MZ not a flood model")):
            exe = _exe(d, name, data)
            workflow._SOLVER_CHECKED.clear()
            calls = []
            with _check_calls(calls):
                workflow._check_solver(_settings(lisflood_solver=lf.SOLVER_FV2,
                                                 lisflood_exe=exe), d)
            assert calls == [lf.SOLVER_FV2], (name, calls)
    finally:
        workflow._SOLVER_CHECKED.clear()
        shutil.rmtree(d, ignore_errors=True)


@test
def v3165_check_lisflood_reports_a_cuda_only_solver_as_not_run_on_a_cpu_build():
    from damit_runner.core import lisflood as lf
    d = _tmp()
    try:
        exe = _exe(d, "lisflood_cpu", CPU_BUILD)
        for s in lf.CUDA_ONLY_SOLVERS:
            wd = os.path.join(d, "chk_" + s)
            r = lf.check_lisflood(exe, wd, s)
            assert not r["ok"] and "CUDA" in r["message"], r
            assert not os.path.exists(wd), "refused without running the build"
        assert lf.cuda_only_solver_problem(exe, lf.SOLVER_ACC) == ""
        assert lf.cuda_only_solver_problem(exe, lf.SOLVER_FV1) == ""
        assert lf.cuda_only_solver_problem(lf.BUILTIN_EXE, lf.SOLVER_FV2) == ""
        assert lf.cuda_only_solver_problem(_exe(d, "gpu", CUDA_BUILD), lf.SOLVER_FV2) == ""
    finally:
        shutil.rmtree(d, ignore_errors=True)


@test
def v3165_hwfv1_and_acc_nugrid_are_named_cuda_only_when_refused():
    from damit_runner.core import lisflood as lf
    for name in ("hwfv1", "acc_nugrid"):
        try:
            lf.solver_from_text(name)
            raise AssertionError(name + " must be refused")
        except lf.ModelError as e:
            assert name in str(e) and "CUDA" in str(e) and "ACC" in str(e), str(e)


from damit_runner.tests._dwr_registry import make_case  # noqa: E402

DamSafetyTests = make_case(__name__)
