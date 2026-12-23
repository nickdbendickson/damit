"""heim_watch 1.4.0, audit 2026-12-19 (#290): the heim.busy single-flight lock tells a live explain child from a
dead one on Windows too.

_pid_alive used os.kill(pid, 0) as the probe. On Windows that is not a probe: CPython maps signal 0
(signal.CTRL_C_EVENT) to GenerateConsoleCtrlEvent, which fails for a pid that is not a console group root (the
explain child shares the watcher's console) - so heim_busy read a live child as gone and a second Ollama inference
was started beside the flood model - or delivers a real Ctrl+C to a live group. The probe is now OpenProcess +
GetExitCodeProcess on Windows and os.kill(pid, 0) elsewhere; it never signals. No Ollama, no model.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
HEIM = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HEIM, "tools"))
sys.path.insert(0, HERE)
from strict import StrictCase  # noqa: E402
import heim_watch as LW  # noqa: E402

WINDOWS = os.name == "nt"


def _no_signal(pid, sig):
    raise AssertionError("os.kill(%r, %r) was called: on Windows signal 0 is CTRL_C_EVENT, not a probe" % (pid, sig))


class Dispatch(StrictCase):
    """Every platform: under os.name == "nt" the probe is the Windows one and os.kill is never called."""

    def test_windows_path_never_calls_os_kill(self):
        seen = []
        with mock.patch.object(LW.os, "name", "nt"), mock.patch.object(LW.os, "kill", _no_signal), \
                mock.patch.object(LW, "_pid_alive_windows", lambda pid: seen.append(pid) or "probed"):
            self.assertEqual(LW._pid_alive(os.getpid()), "probed")
            self.assertEqual(LW._pid_alive(str(os.getpid())), "probed")
        self.assertEqual(seen, [os.getpid(), os.getpid()])

    def test_unreadable_or_impossible_pids_are_dead_without_a_probe(self):
        with mock.patch.object(LW.os, "kill", _no_signal), \
                mock.patch.object(LW, "_pid_alive_windows", _no_signal):
            for bad in ("", "abc", None, 0, -1, "-5"):
                self.assertFalse(LW._pid_alive(bad), bad)


@unittest.skipUnless(WINDOWS, "the real Windows probe")
class WindowsProbe(StrictCase):
    def setUp(self):
        super(WindowsProbe, self).setUp()
        p = mock.patch.object(LW.os, "kill", _no_signal)          # the old probe would fail this test loudly
        p.start()
        self.addCleanup(p.stop)

    def test_this_process_is_alive(self):
        self.assertTrue(LW._pid_alive(os.getpid()))

    def test_a_finished_child_is_dead(self):
        child = subprocess.Popen([sys.executable, "-c", "pass"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertEqual(child.wait(timeout=60), 0)
        self.assertFalse(LW._pid_alive(child.pid))

    def test_a_live_child_is_alive_until_it_exits(self):
        child = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                                 stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.assertTrue(LW._pid_alive(child.pid))
        finally:
            child.communicate(b"", timeout=60)
        self.assertEqual(child.returncode, 0)
        self.assertFalse(LW._pid_alive(child.pid))


class BusyLock(StrictCase):
    """heim_busy on the two kinds of heim.busy: a live writer and a stale pid."""

    def setUp(self):
        super(BusyLock, self).setUp()
        self.tmp = tempfile.mkdtemp(prefix="heim_busy_")
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        if WINDOWS:
            p = mock.patch.object(LW.os, "kill", _no_signal)
            p.start()
            self.addCleanup(p.stop)

    def _busy(self, text):
        with open(os.path.join(self.tmp, "heim.busy"), "w", encoding="utf-8") as f:
            f.write(text)

    def test_live_writer_is_busy(self):
        self._busy(str(os.getpid()))
        self.assertTrue(LW.heim_busy(self.tmp))

    def test_stale_pid_is_not_busy(self):
        child = subprocess.Popen([sys.executable, "-c", "pass"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        child.wait(timeout=60)
        self._busy(str(child.pid))
        self.assertFalse(LW.heim_busy(self.tmp))

    def test_no_file_or_garbage_is_not_busy(self):
        self.assertFalse(LW.heim_busy(self.tmp))
        self._busy("not a pid")
        self.assertFalse(LW.heim_busy(self.tmp))


if __name__ == "__main__":
    unittest.main()
