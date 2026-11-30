"""ai_ui.py (the `ai` page): routing, streaming, and the guards that keep it to this machine.

Why this exists: both assistants were terminal-only, with about 13 commands to remember. The page runs
the same commands, so these tests use stand-in tools beside a copy of ai_ui.py. No model, no browser.
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "tools", "ai_ui.py")

FAKE_RAG = '''import sys
RUN_WORDS = ("depth", "peak")
print("HEIM ANSWER:", " ".join(sys.argv[1:]))
'''
FAKE_RUNS = '''import sys
def dams_named_in(text, db=None):
    return ["DWR-2801"] if "2801" in text else []
def match_runs(db, dam):
    return []
print("RUNS:", " ".join(sys.argv[1:]))
'''
FAKE_VOR = '''import sys
print("VOR:", " ".join(sys.argv[1:]))
print("see file:///lib/FEMA%20P-946.pdf#page=8")
'''


class UiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ai-ui-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for name, text in (("rag_query.py", FAKE_RAG), ("run_results.py", FAKE_RUNS),
                           ("ai_doctor.py", "print('  ok  all good')\n")):
            with open(os.path.join(self.tmp, name), "w") as f:
                f.write(text)
        vor_dir = os.path.join(self.tmp, "vor")
        os.makedirs(vor_dir)
        with open(os.path.join(vor_dir, "vor.py"), "w") as f:
            f.write(FAKE_VOR)
        self.env = {"VOR_TOOL": os.path.join(vor_dir, "vor.py"), "VOR_PYTHON": sys.executable,
                    "VOR_HOME": os.path.join(self.tmp, "Vor"), "HEIM_RUNS_DB": os.path.join(self.tmp, "runs.db"),
                    "LOCAL_AI_HOME": os.path.join(self.tmp, "local-ai")}
        self.old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)
        spec = importlib.util.spec_from_file_location("ai_ui_test", SRC)
        self.ui = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ui)
        self.ui.HERE = self.tmp
        self.ui.Handler.key = "k3y"
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self.ui.Handler)
        self.ui.Handler.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d" % self.ui.Handler.port

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def req(self, path, body=None, key="k3y", host=None):
        r = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                                   headers={"Content-Type": "application/json"})
        if key:
            r.add_header("X-Key", key)
        if host:
            r.add_header("Host", host)
        try:
            with urllib.request.urlopen(r, timeout=20) as resp:
                return resp.status, resp.read().decode(), resp.headers.get("X-Answered-By")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), None

    def test_the_page_holds_no_key_and_takes_it_from_its_address(self):
        """1.2.0: the page is a shell with no secret in it; it reads the key from #k=... (the private page
        the Local AI icon and, from 1.2.1, `ai` open) and sends it with each request."""
        code, body, _ = self.req("/", key=None)
        self.assertEqual(code, 200)
        self.assertIn("Heim and Vor", body)
        self.assertNotIn("k3y", body)
        self.assertIn("location.hash.match(/[#&]k=", body)
        self.assertNotIn("location.search.match(/[?&]k=", body)
        self.assertEqual(self.req("/api/status", key=None)[0], 403)

    def test_a_key_in_the_address_is_not_accepted(self):
        """1.2.1 (security audit 2026-11-24): the key goes only in the X-Key header, never in a URL."""
        self.assertEqual(self.req("/api/status?k=k3y", key=None)[0], 403)
        self.assertEqual(self.req("/api/hydrograph?k=k3y&dam=2801", key=None)[0], 403)
        self.assertEqual(self.req("/api/ask?k=k3y", {"q": "x"}, key=None)[0], 403)
        page = self.ui.PAGE
        for bad in ('"k="+KEY', "k='+KEY", "?k=", "&k="):
            self.assertNotIn(bad, page)
        self.assertIn('data-pdf="', page)                      # PDFs are fetched with the header, shown as blob:
        self.assertIn("URL.createObjectURL", page)

    def test_answers_send_no_referrer(self):
        r = urllib.request.urlopen(urllib.request.Request(self.base + "/", headers={}), timeout=20)
        self.assertEqual(r.headers.get("Referrer-Policy"), "no-referrer")

    def run_serve(self, open_browser):
        """serve() for `ai` with the browser, the server loop and the timer stood in: (opened, printed)."""
        from unittest import mock
        opened, printed = [], []

        class FakeServer:
            server_address = ("127.0.0.1", 45678)

            def __init__(self, *a, **k):
                pass

            def serve_forever(self):
                raise KeyboardInterrupt

            def server_close(self):
                pass

        class NowTimer:
            def __init__(self, _delay, fn):
                self.fn = fn

            def start(self):
                self.fn()
        page = os.path.join(self.tmp, "local-ai", "ai-ui-open-45678.html")
        seen = {}

        def browser(url):
            opened.append(url)
            with open(page, encoding="utf-8") as fh:
                seen["text"] = fh.read()
            seen["mode"] = os.stat(page).st_mode & 0o777
        with mock.patch.object(self.ui, "Server", FakeServer), \
                mock.patch.object(self.ui.webbrowser, "open", browser), \
                mock.patch.object(self.ui.threading, "Timer", NowTimer), \
                mock.patch("builtins.print", lambda *a, **k: printed.append(" ".join(map(str, a)))):
            try:
                self.ui.serve(0, open_browser)
            finally:
                key = self.ui.Handler.key
                self.ui.Handler.key = "k3y"
                self.ui.Handler.port = self.httpd.server_address[1]
        return opened, printed, key, seen, page

    def test_ai_opens_a_private_page_not_an_address_with_the_key(self):
        """1.2.1 (security audit 2026-11-24): `ai` opened http://...?k=<key>, so the key was on the browser's
        command line (/proc/<pid>/cmdline is readable by every user on Linux)."""
        opened, printed, key, seen, page = self.run_serve(True)
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0].startswith("file:"), opened[0])
        self.assertNotIn(key, opened[0])
        self.assertNotIn(key, "\n".join(printed))
        self.assertEqual(oct(seen["mode"]), "0o600")
        self.assertIn("http://127.0.0.1:45678/#k=%s" % key, seen["text"])
        self.assertFalse(os.path.exists(page), "the private page is removed when ai stops")

    def test_no_browser_prints_the_private_page_not_the_key(self):
        opened, printed, key, _, _ = self.run_serve(False)
        self.assertEqual(opened, [])
        out = "\n".join(printed)
        self.assertIn("file:", out)
        self.assertNotIn(key, out)

    def test_a_request_from_another_host_name_is_refused(self):
        self.assertEqual(self.req("/", key=None, host="evil.example:80")[0], 403)
        self.assertEqual(self.req("/api/status", host="evil.example:80")[0], 403)

    def test_api_needs_the_key(self):
        self.assertEqual(self.req("/api/ask", {"q": "x"}, key=None)[0], 403)
        self.assertEqual(self.req("/api/ask", {"q": "x"}, key="wrong")[0], 403)

    def test_a_question_goes_to_heim(self):
        code, body, who = self.req("/api/ask", {"q": "what does REFINE_NEAR do"})
        self.assertEqual((code, who), (200, "Heim"))
        self.assertIn("HEIM ANSWER: what does REFINE_NEAR do", body)

    def test_a_result_question_naming_a_read_dam_goes_to_the_run_results(self):
        code, body, who = self.req("/api/ask", {"q": "peak flow for 2801?"})
        self.assertEqual(who, "Run results")
        self.assertIn("RUNS: ask peak flow for 2801?", body)

    def test_library_goes_to_vor(self):
        code, body, who = self.req("/api/ask", {"q": "Froehlich width", "target": "vor"})
        self.assertEqual(who, "Vor")
        self.assertIn("VOR: ask Froehlich width", body)

    def test_runs_actions_and_bad_input(self):
        self.assertIn("RUNS: compare 2801", self.req("/api/run", {"action": "compare", "dam": "2801"})[1])
        self.assertEqual(self.req("/api/run", {"action": "compare"})[0], 400)
        self.assertEqual(self.req("/api/run", {"action": "rm -rf"})[0], 400)
        self.assertEqual(self.req("/api/run", {"action": "add", "path": "/no/such/file"})[0], 400)
        self.assertIn("all good", self.req("/api/run", {"action": "doctor"})[1])

    def test_pdfs_only_from_the_library(self):
        lib = os.path.join(self.tmp, "Vor", "library")
        os.makedirs(lib)
        inside = os.path.join(lib, "a.pdf")
        outside = os.path.join(self.tmp, "b.pdf")
        for p in (inside, outside):
            with open(p, "wb") as f:
                f.write(b"%PDF-1.4\n")
        self.assertEqual(self.req("/pdf?path=" + urllib.request.quote(inside))[0], 200)
        self.assertEqual(self.req("/pdf?path=" + urllib.request.quote(outside))[0], 403)
        self.assertEqual(self.req("/pdf?path=" + urllib.request.quote(os.path.join(lib, "..", "b.pdf")))[0], 403)


if __name__ == "__main__":
    unittest.main()
