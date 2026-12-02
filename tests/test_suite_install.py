"""Checks on suite_install/ (the cross-platform install-all package): lock files well formed,
every pinned file https + sha256, the installers' plugin lists match the repos' plugin folders,
and the shell scripts parse. No network.

    python3 -m unittest -v tests.test_suite_install
"""
import os
import re
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SI = os.path.join(ROOT, "suite_install")
LOCKS = os.path.join(SI, "locks")
PLATFORMS = ("linux-64", "osx-arm64", "osx-64", "win-64")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX32 = re.compile(r"^[0-9a-f]{32}$")


def lines(path):
    with open(path, encoding="utf-8") as fh:
        return [l.split() for l in fh if l.strip() and not l.startswith("#")]


class TestLocks(unittest.TestCase):
    def test_every_platform_has_its_envs(self):
        for p in PLATFORMS:
            have = {f[:-5] for f in os.listdir(os.path.join(LOCKS, p)) if f.endswith(".lock")}
            want = {"ndqgis", "ndanuga", "ndvor"} | (set() if p == "win-64" else {"ndbuild"})
            self.assertEqual(have, want, p)

    def test_conda_locks_are_pinned_conda_forge_files(self):
        for p in PLATFORMS:
            for f in os.listdir(os.path.join(LOCKS, p)):
                names = set()
                for url, sha, md5 in lines(os.path.join(LOCKS, p, f)):
                    self.assertTrue(url.startswith("https://conda.anaconda.org/conda-forge/"), url)
                    self.assertIn(url.rsplit("/", 2)[-2], (p, "noarch"), url)
                    self.assertRegex(sha, HEX64, url)
                    self.assertRegex(md5, HEX32, url)
                    names.add(url.rsplit("/", 1)[-1].rsplit("-", 2)[0])
                if f == "ndqgis.lock":
                    self.assertTrue({"qgis", "numpy", "scipy", "draco"} <= names, p)
                if f == "ndanuga.lock":
                    self.assertTrue({"anuga", "gmsh", "python-gmsh", "netcdf4"} <= names, p)

    def test_qgis_334_numpy1_draco157(self):
        for p in PLATFORMS:
            urls = [u for u, _, _ in lines(os.path.join(LOCKS, p, "ndqgis.lock"))]
            self.assertTrue(any("/qgis-3.34." in u for u in urls), p)
            self.assertTrue(any("/numpy-1." in u for u in urls), p)
            self.assertTrue(any("/draco-1.5.7-" in u for u in urls), p)

    def test_extra_lock(self):
        rows = lines(os.path.join(LOCKS, "extra.lock"))
        for plat, kind, path, url, sha in rows:
            self.assertIn(plat, PLATFORMS)
            self.assertTrue(url.startswith("https://"), url)
            self.assertRegex(sha, HEX64, url)
            self.assertFalse(path.startswith("/") or ".." in path, path)
        for p in PLATFORMS:
            kinds = {k for pl, k, *_ in rows if pl == p}
            self.assertTrue({"miniforge", "ollama"} <= kinds, p)
            if p.startswith("osx"):
                self.assertIn("lisflood-src", kinds, p)


class TestScripts(unittest.TestCase):
    def test_plugin_lists_match_the_repo(self):
        with open(os.path.join(SI, "install-all.sh"), encoding="utf-8") as fh:
            sh = fh.read()
        di = re.search(r'^DI_PLUGINS="([^"]+)"', sh, re.M).group(1).split()
        self.assertEqual(set(di), {d for d in os.listdir(ROOT) if d.startswith("damit_")
                                   and os.path.isfile(os.path.join(ROOT, d, "metadata.txt"))})
        self.assertEqual(di[:2], ["damit_core", "damit_catalog"])
        ds = re.search(r'^DS_PLUGINS="([^"]+)"', sh, re.M).group(1).split()
        self.assertEqual(ds[0], "DamSafety_Core")
        with open(os.path.join(SI, "install-all-windows.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        self.assertEqual(re.findall(r"'(damit_[a-z]+)'", re.search(r"\$DiPlugins = @\(([^)]*)\)", ps).group(1)), di)
        self.assertEqual(re.findall(r"'(DamSafety_[A-Za-z]+)'", re.search(r"\$DsPlugins = @\(([^)]*)\)", ps).group(1)), ds)

    def test_no_sudo_pip_or_pipe_to_shell(self):
        for f in ("install-all.sh", "download-all.sh", "install-all-windows.ps1", "download-all-windows.ps1"):
            with open(os.path.join(SI, f), encoding="utf-8") as fh:
                code = "\n".join(l for l in fh.read().splitlines() if not l.lstrip().startswith(("#", "echo", "    openSUSE", "    Debian")))
            self.assertNotRegex(code, r"(^|[;&|]\s*)sudo\s", f)
            self.assertNotRegex(code, r"\bpip3?\s+install\b", f)
            self.assertNotRegex(code, r"curl[^\n|]*\|\s*(ba|z)?sh\b", f)

    def test_mac_installer_never_downloads(self):
        with open(os.path.join(SI, "install-all.sh"), encoding="utf-8") as fh:
            sh = fh.read()
        self.assertIn('[ "$OS" = Darwin ] && OFFLINE_ONLY=1', sh)
        self.assertNotIn("curl ", sh)

    def test_envs_made_and_used_by_path(self):
        """Made by name, mamba 2 puts an env under $MAMBA_ROOT_PREFIX (~/micromamba/envs on a Mac
        that once had micromamba), where the launchers, the ANUGA setting and conda activate never
        look. So every env is created and run by path, in <conda base>/envs."""
        with open(os.path.join(SI, "install-all.sh"), encoding="utf-8") as fh:
            sh = fh.read()
        self.assertNotRegex(sh, r'"\$MAMBA" (create|run)[^\n]* -n ')
        self.assertIn('"$MAMBA" create -y --offline -p "$(env_prefix "$name")"', sh)
        self.assertNotIn("conda activate ndqgis", sh)
        with open(os.path.join(SI, "install-all-windows.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        self.assertNotRegex(ps, r"\$Mamba (create|run)[^\n]* -n ")
        self.assertNotIn("activate ndqgis", ps)

    @unittest.skipUnless(shutil.which("bash"), "no bash")
    def test_make_env_reuses_a_locked_env_found_elsewhere(self):
        """make_env searches first: an env of that name elsewhere (here a mamba root) that has every
        locked package is linked in and used; one that differs from the lock is left alone."""
        import tempfile
        with open(os.path.join(SI, "install-all.sh"), encoding="utf-8") as fh:
            sh = fh.read()
        funcs = sh[sh.index("env_prefix() {"):sh.index("# ----", sh.index("env_prefix() {"))]
        make = re.search(r"^make_env\(\) \{.*?^\}", sh, re.S | re.M).group(0)
        with tempfile.TemporaryDirectory() as t:
            home = os.path.join(t, "home dir")
            lock = os.path.join(t, "locks", "osx-arm64", "ndqgis.lock")
            os.makedirs(os.path.dirname(lock))
            with open(lock, "w") as fh:
                fh.write("# c\nhttps://x/osx-arm64/a-1-0.conda s m\nhttps://x/noarch/b-2-py_0.tar.bz2 s m\n")
            good = os.path.join(home, "micromamba", "envs", "ndqgis", "conda-meta")
            part = os.path.join(home, "miniconda3", "envs", "ndanuga", "conda-meta")
            for d in (good, part, os.path.join(home, "miniforge3")):
                os.makedirs(d)
            for f in ("a-1-0.json", "b-2-py_0.json"):
                open(os.path.join(good, f), "w").close()
            open(os.path.join(part, "a-1-0.json"), "w").close()
            # every locked package recorded, but its own check fails (files replaced): not used
            bad = os.path.join(home, "miniconda3", "envs", "ndvor", "conda-meta")
            os.makedirs(bad)
            for f in ("a-1-0.json", "b-2-py_0.json"):
                open(os.path.join(bad, f), "w").close()
            # a stand-in mamba: `run -p <prefix> ...` fails for the ndvor env only
            mamba = os.path.join(t, "mamba")
            with open(mamba, "w") as fh:
                fh.write('#!/bin/sh\ncase "$3" in *ndvor*) exit 1 ;; esac\nexit 0\n')
            os.chmod(mamba, 0o755)
            script = ("set -eo pipefail\nok(){ echo \"OK $*\"; }; warn(){ echo \"WARN $*\"; }; say(){ :; }\n"
                      "pkg_path(){ echo /none; }; sha(){ echo x; }\n" + funcs + make +
                      "\nmake_env ndqgis ndqgis\nmake_env ndanuga ndqgis || echo built-fresh\n"
                      "make_env ndvor ndqgis || echo vor-fresh\n")
            env = dict(os.environ, HOME=home, CONDA_BASE=os.path.join(home, "miniforge3"), HERE=t,
                       P="osx-arm64", MAMBA_ROOT_PREFIX=os.path.join(home, "micromamba"), MAMBA=mamba)
            out = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True).stdout
            link = os.path.join(home, "miniforge3", "envs", "ndqgis")
            self.assertTrue(os.path.islink(link), out)
            self.assertEqual(os.readlink(link), os.path.dirname(good))
            self.assertIn("not the locked build (1 of 2", out)
            self.assertIn("built-fresh", out)
            self.assertFalse(os.path.exists(os.path.join(home, "miniforge3", "envs", "ndanuga")))
            self.assertTrue(os.path.isdir(part))
            self.assertIn("its check fails", out)
            self.assertIn("vor-fresh", out)
            self.assertFalse(os.path.lexists(os.path.join(home, "miniforge3", "envs", "ndvor")))

    @staticmethod
    def _func(sh, name):
        return re.search(r"^" + name + r"\(\) \{.*?^\}", sh, re.S | re.M).group(0)

    @unittest.skipUnless(shutil.which("bash"), "no bash")
    def test_crest_launcher_points_qgis_process_at_the_profile(self):
        """qgis_process 3.34 has no --profile and always loads profile "default", so a Crest desk's
        Report step saw neither damsafety nor damit. The launcher line points QGIS_CUSTOM_CONFIG_PATH
        at <prefix>/qgis-process/<profile>, whose profiles/default links to the real profile. With
        qgis_process installed, check that it really lists that profile's plugin."""
        import tempfile
        with open(os.path.join(SI, "install-all.sh"), encoding="utf-8") as fh:
            sh = fh.read()
        func = self._func(sh, "qgis_process_profile")
        with tempfile.TemporaryDirectory() as t:
            prefix = os.path.join(t, "dam suite")
            prof = os.path.join(t, "Application Support", "profiles", "damsafety")
            plug = os.path.join(prof, "python", "plugins", "probe_ds")
            os.makedirs(plug); os.makedirs(os.path.join(prof, "QGIS"))
            with open(os.path.join(plug, "metadata.txt"), "w") as fh:
                fh.write("[general]\nname=probe_ds\nqgisMinimumVersion=3.0\ndescription=x\nversion=1\n"
                         "author=x\nemail=x@x\nhasProcessingProvider=yes\n")
            with open(os.path.join(plug, "__init__.py"), "w") as fh:
                fh.write("def classFactory(iface):\n    class P:\n        def initGui(self): pass\n"
                         "        def initProcessing(self): pass\n        def unload(self): pass\n    return P()\n")
            with open(os.path.join(prof, "QGIS", "QGIS3.ini"), "w") as fh:
                fh.write("[PythonPlugins]\nprobe_ds=true\n")
            env = dict(os.environ, PREFIX=prefix)
            line = subprocess.run(["bash", "-c", func + '\nqgis_process_profile damsafety "$1"\n'
                                   'qgis_process_profile damit "$1/nothing-here"', "x", prof],
                                  env=env, capture_output=True, text=True, check=True).stdout
            root = os.path.join(prefix, "qgis-process", "damsafety")
            self.assertEqual(line.strip().splitlines(), ["export QGIS_CUSTOM_CONFIG_PATH=" +
                                                         root.replace(" ", "\\ ")])
            link = os.path.join(root, "profiles", "default")
            self.assertTrue(os.path.islink(link))
            self.assertEqual(os.readlink(link), prof)
            self.assertFalse(os.path.exists(os.path.join(prefix, "qgis-process", "damit")))
            # run again: the link is replaced, not nested inside the profile
            subprocess.run(["bash", "-c", func + '\nqgis_process_profile damsafety "$1" >/dev/null', "x", prof],
                           env=env, check=True)
            self.assertFalse(os.path.lexists(os.path.join(prof, "damsafety")))
            # a real folder in the link's place (qgis_process makes an empty profile when the link
            # is missing) is moved aside, not kept as the profile qgis_process loads (review 2026-11-16)
            os.remove(link); os.makedirs(os.path.join(link, "processing"))
            again = subprocess.run(["bash", "-c", func + '\nqgis_process_profile damsafety "$1"', "x", prof],
                                   env=env, capture_output=True, text=True, check=True).stdout
            self.assertEqual(again, line)
            self.assertEqual(os.readlink(link), prof)
            kept = [n for n in os.listdir(os.path.dirname(link)) if n.startswith("default.bak-")]
            self.assertEqual(len(kept), 1)
            self.assertTrue(os.path.isdir(os.path.join(os.path.dirname(link), kept[0], "processing")))
            if shutil.which("qgis_process"):
                out = subprocess.run(["bash", "-c", line + "\nqgis_process plugins"], cwd=t,
                                     env=dict(os.environ, QT_QPA_PLATFORM="offscreen"),
                                     capture_output=True, text=True, timeout=300).stdout
                self.assertIn("probe_ds", out)

    @unittest.skipUnless(shutil.which("bash"), "no bash")
    def test_one_desk_with_a_launcher_per_profile(self):
        """DamIT Desk (Nick, 2026-11-22: the one desk) replaces DamIT Crest and the North Dakota Crest desk. Its block
        installs damit_desk/, writes qgis-process-damit.sh and -damsafety.sh outside --sandbox too, and one launcher
        per desk profile that names the profile and both qgis_process launchers but sets no QGIS_CUSTOM_CONFIG_PATH
        itself (one desk process switches plugin sets per job). The old desks' launchers are removed."""
        import tempfile
        with open(os.path.join(SI, "install-all.sh"), encoding="utf-8") as fh:
            sh = fh.read()
        self.assertNotIn('"$HERE/nd_crest', sh)
        self.assertNotIn('"$HERE/damit_crest', sh)
        block = sh[sh.index('DESK_SRC="$HERE/damit_desk"'):sh.index('if [ -n "$SANDBOX" ]; then\n  say "Sandbox')]
        funcs = self._func(sh, "qgis_process_profile") + "\n" + self._func(sh, "mk_qgis_process")
        with tempfile.TemporaryDirectory() as t:
            here, prefix = os.path.join(t, "pkg"), os.path.join(t, "dam suite")
            os.makedirs(os.path.join(here, "damit_desk", "app", "desktop"))
            os.makedirs(os.path.join(here, "damit_desk", "damit_catalog"))
            open(os.path.join(here, "damit_desk", "app", "desktop", "run.py"), "w").close()
            with open(os.path.join(here, "damit_desk", "damit_catalog", "handoff.py"), "w") as fh:
                fh.write("# desk copy\n")
            os.makedirs(prefix)
            for old in ("open-damit-crest.sh", "open-nd-crest.sh"):
                open(os.path.join(prefix, old), "w").close()
            os.makedirs(os.path.join(prefix, "nd_crest"))
            profiles = os.path.join(t, "profiles")
            for p in ("damsafety", "damit"):
                os.makedirs(os.path.join(profiles, p, "python", "plugins"))
            env = dict(os.environ, HERE=here, PREFIX=prefix, DO_CREST="1", DO_DS="1", DO_DI="1", OS="Linux",
                       STAMP="test", CONDA_BASE=os.path.join(t, "conda"), QP=os.path.join(t, "env"),
                       DS_PROFILE="damsafety", DI_PROFILE="damit", DS_DIR=os.path.join(profiles, "damsafety"),
                       DI_DIR=os.path.join(profiles, "damit"), ANUGA_PY="", LISFLOOD_EXE="")
            script = ("say() { :; }; ok() { echo \"OK $*\"; }; warn() { echo \"WARN $*\"; }\n" + funcs + "\n" + block)
            out = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, check=True).stdout
            self.assertIn("OK DamIT Desk", out)
            self.assertIn("nd_crest is the retired desk", out)
            for old in ("open-damit-crest.sh", "open-nd-crest.sh"):
                self.assertFalse(os.path.exists(os.path.join(prefix, old)))
            self.assertTrue(os.path.isfile(os.path.join(prefix, "damit_desk", "app", "desktop", "run.py")))
            for name in ("qgis-process-damit.sh", "qgis-process-damsafety.sh"):
                with open(os.path.join(prefix, name)) as fh:
                    self.assertIn("QGIS_CUSTOM_CONFIG_PATH=", fh.read())
            for name, prof in (("open-damit-desk.sh", "us"), ("open-damit-desk-nd.sh", "nd")):
                with open(os.path.join(prefix, name)) as fh:
                    text = fh.read()
                self.assertIn("export DAMIT_DESK_PROFILE=" + prof, text)
                self.assertIn("DAMIT_ND_QGIS_PROCESS=", text)
                self.assertIn("qgis-process-damsafety.sh", text)
                self.assertIn("DAMSUITE_PREFIX=", text)
                self.assertNotIn("QGIS_CUSTOM_CONFIG_PATH", text)
                self.assertIn("damit_desk/app/desktop", text)
        with open(os.path.join(SI, "install-all-windows.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        desk = ps[ps.index("$DeskSrc ="):ps.index("Remove-Item $SettingsPy")]
        for want in ("open-damit-desk.cmd", "open-damit-desk-nd.cmd", "DAMIT_DESK_PROFILE=$deskP",
                     "DAMIT_ND_QGIS_PROCESS=$Prefix\\qgis-process-damsafety.cmd", "qgis-process-$($s[1]).cmd"):
            self.assertIn(want, desk)
        self.assertNotIn("nd_crest\\crest-desktop", ps)
        # PowerShell variables ignore case: a loop over $p would overwrite the platform $P used later
        self.assertNotRegex(desk, r"foreach \(\$p in")

    @unittest.skipUnless(shutil.which("bash") and shutil.which("python3"), "no bash/python3")
    def test_pack_builder_launcher(self):
        """build-offline-pack.sh runs DamSafety_Data.pack_build from the profile's plugins folder,
        then adopts the folder as the suite data folder (not after --list / --verify)."""
        import tempfile
        with open(os.path.join(SI, "install-all.sh"), encoding="utf-8") as fh:
            sh = fh.read()
        func = self._func(sh, "mk_pack_builder")
        with tempfile.TemporaryDirectory() as t:
            base = os.path.join(t, "conda base"); os.makedirs(os.path.join(base, "etc", "profile.d"))
            with open(os.path.join(base, "etc", "profile.d", "conda.sh"), "w") as fh:
                fh.write("conda() { :; }\n")
            plugins = os.path.join(t, "profiles", "damsafety", "python", "plugins")
            os.makedirs(os.path.join(plugins, "DamSafety_Data"))
            os.makedirs(os.path.join(plugins, "DamSafety_Core", "damsuite"))
            for d in ("DamSafety_Data", "DamSafety_Core", "DamSafety_Core/damsuite"):
                open(os.path.join(plugins, d, "__init__.py"), "w").close()
            log = os.path.join(t, "log.txt")
            with open(os.path.join(plugins, "DamSafety_Data", "pack_build.py"), "w") as fh:
                fh.write("import sys\nopen(%r, 'a').write('build ' + ' '.join(sys.argv[1:]) + '\\n')\n" % log)
            with open(os.path.join(plugins, "DamSafety_Core", "damsuite", "suitedata.py"), "w") as fh:
                fh.write("_qsettings = None\ndef adopt_folder(p):\n"
                         "    open(%r, 'a').write('adopt ' + p + ' ' + str(_qsettings()) + '\\n')\n"
                         "    return {'folder': p}\n" % log)
            out = os.path.join(t, "pack.sh")
            env = dict(os.environ, CONDA_BASE=base, QP=os.path.join(t, "env"),
                       DS_DIR=os.path.dirname(os.path.dirname(plugins)), DS_PROFILE="damsafety",
                       STAMP="test", OS="Linux")
            subprocess.run(["bash", "-c", func + '\nmk_pack_builder "$1"', "x", out], env=env, check=True)
            home = os.path.join(t, "home")
            run = lambda *a: subprocess.run(["bash", out, *a], env=dict(os.environ, HOME=home),
                                            capture_output=True, text=True, check=True)
            run()
            run(os.path.join(t, "My Data"), "--bbox", "1,2,3,4")
            run("--list")
            # review 2026-11-16: a relative folder is taken from where the script was run (it was
            # resolved inside the QGIS plugins folder), --out is the folder that gets adopted, and
            # --help / -h never change the suite data folder.
            cwd = os.path.join(t, "here"); os.makedirs(cwd)
            subprocess.run(["bash", out, "Rel Pack"], env=dict(os.environ, HOME=home), cwd=cwd,
                           capture_output=True, text=True, check=True)
            run("--bbox", "1,2,3,4", "--out", os.path.join(t, "Ext"))
            run("--out=" + os.path.join(t, "Ext2"))
            run("~/Tilde Pack")
            run("--help")
            run("-h")
            with open(log) as fh:
                got = fh.read().splitlines()
            data = os.path.join(home, "ND_Suite_Data")
            rel, ext, ext2 = os.path.join(cwd, "Rel Pack"), os.path.join(t, "Ext"), os.path.join(t, "Ext2")
            tilde = os.path.join(home, "Tilde Pack")
            self.assertEqual(got, [
                "build --out " + data, "adopt " + data + " None",
                "build --out " + os.path.join(t, "My Data") + " --bbox 1,2,3,4",
                "adopt " + os.path.join(t, "My Data") + " None",
                "build --out " + data + " --list",
                "build --out " + rel, "adopt " + rel + " None",
                "build --out " + ext + " --bbox 1,2,3,4", "adopt " + ext + " None",
                "build --out " + ext2, "adopt " + ext2 + " None",
                "build --out " + tilde, "adopt " + tilde + " None",
                "build --out " + data + " --help",
                "build --out " + data + " -h"])

    def test_windows_pack_builder_and_junction(self):
        """review 2026-11-16: build-offline-pack.cmd takes the folder (made absolute, a trailing
        backslash kept as a folder) before it moves into the plugins folder with pushd (a UNC
        profile path works there), and the qgis_process junction is checked: a real folder in its
        place is renamed aside, and a junction that was not made sets no QGIS_CUSTOM_CONFIG_PATH."""
        with open(os.path.join(SI, "install-all-windows.ps1"), encoding="utf-8") as fh:
            ps = fh.read()
        mk = ps[ps.index("function Make-PackBuilder"):ps.index("Say 'Settings and launchers'")]
        self.assertLess(mk.index('set "OUT=%~f1"'), mk.index("pushd"))
        self.assertIn('if "%OUT:~-1%"=="\\" set "OUT=%OUT%."', mk)
        self.assertNotIn("cd /d", mk)
        qp = ps[ps.index("function QgisProcessProfile"):ps.index("$DeskSrc =")]
        self.assertIn("ReparsePoint", qp)
        self.assertIn("default.bak-", qp)
        self.assertIn('return "rem QGIS_CUSTOM_CONFIG_PATH not set', qp)

    def test_settings_written_to_the_file_qgis_reads(self):
        """QGIS keeps a profile's settings in <profile>/qgis.org/QGIS3.ini on macOS (Qt uses the
        organisation domain there) and in <profile>/QGIS/QGIS3.ini elsewhere. install-all wrote
        QGIS/QGIS3.ini on a Mac too, so the engine paths and enabled plugins it set were never read
        (Nick's MacBook, 2026-11-16: QgsSettings().fileName() was .../damsafety/qgis.org/QGIS3.ini)."""
        with open(os.path.join(SI, "install-all.sh"), encoding="utf-8") as fh:
            sh = fh.read()
        darwin = sh[sh.index('QINI="QGIS/QGIS3.ini"'):sh.index('PROFILES="$HOME/.local/share/QGIS')]
        self.assertIn('if [ "$OS" = Darwin ]; then\n  QINI="qgis.org/QGIS3.ini"', darwin)
        self.assertNotIn("/QGIS/QGIS3.ini\" ", sh)
        self.assertEqual(len(re.findall(r'write_settings "\$D[SI]_DIR/\$QINI"', sh)), 2)

    @unittest.skipUnless(shutil.which("qgis_process") and os.uname().sysname == "Linux", "Linux qgis_process")
    def test_linux_qgis_reads_QGIS_slash_QGIS3_ini(self):
        """The Linux half of the rule above, asked of the real QGIS: a plugin enabled in
        profiles/default/QGIS/QGIS3.ini is loaded; enabled only in qgis.org/QGIS3.ini it is not."""
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            prof = os.path.join(t, "profiles", "default")
            plug = os.path.join(prof, "python", "plugins", "probe_ini")
            os.makedirs(plug)
            with open(os.path.join(plug, "metadata.txt"), "w") as fh:
                fh.write("[general]\nname=probe_ini\nqgisMinimumVersion=3.0\ndescription=x\nversion=1\n"
                         "author=x\nemail=x@x\nhasProcessingProvider=yes\n")
            with open(os.path.join(plug, "__init__.py"), "w") as fh:
                fh.write("def classFactory(iface):\n    class P:\n        def initGui(self): pass\n"
                         "        def initProcessing(self): pass\n        def unload(self): pass\n    return P()\n")
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QGIS_CUSTOM_CONFIG_PATH=t)

            def loaded(folder):
                d = os.path.join(prof, folder)
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, "QGIS3.ini"), "w") as fh:
                    fh.write("[PythonPlugins]\nprobe_ini=true\n")
                try:
                    out = subprocess.run(["qgis_process", "plugins"], cwd=t, env=env,
                                         capture_output=True, text=True, timeout=300).stdout
                finally:
                    os.remove(os.path.join(d, "QGIS3.ini"))
                line = [l for l in out.splitlines() if "probe_ini" in l]
                self.assertEqual(len(line), 1, out)
                return line[0].lstrip().startswith("*")
            self.assertTrue(loaded("QGIS"))
            self.assertFalse(loaded("qgis.org"))

    @unittest.skipUnless(shutil.which("bash"), "no bash")
    def test_missing_offline_files_are_named(self):
        """2026-11-18 (Nick's osx-64 install): the installer said '1 file(s) are missing' without
        naming it; it was damit_ai/offline/ollama/Ollama-darwin.zip, outside offline/. The
        installer's offline check is run here on a fake package folder."""
        import tempfile
        with open(os.path.join(SI, "install-all.sh"), encoding="utf-8") as fh:
            sh = fh.read()
        a = sh.index("pkg_path() {")
        b = sh.index("\n  fi\n", sh.index('if [ "$OFFLINE_ONLY" = 1 ]; then', a)) + len("\n  fi\n")
        block = sh[a:b] + "fi\n"
        with tempfile.TemporaryDirectory() as tmp:
            here = os.path.join(tmp, "pkg")
            os.makedirs(os.path.join(here, "locks", "osx-64"))
            with open(os.path.join(here, "locks", "osx-64", "ndqgis.lock"), "w") as fh:
                for i in range(25):
                    fh.write("https://conda.anaconda.org/conda-forge/osx-64/p{}.conda a b\n".format(i))
            with open(os.path.join(here, "locks", "extra.lock"), "w") as fh:
                fh.write("osx-64 ollama damit_ai/offline/ollama/Ollama-darwin.zip x\n"
                         "osx-64 ollama-pull models/m y\nosx-arm64 miniforge offline/a.sh z\n")
            with open(os.path.join(tmp, "block.sh"), "w") as fh:
                fh.write(block)
            run = os.path.join(tmp, "run.sh")
            with open(run, "w") as fh:
                fh.write('set -eo pipefail\nsay() { printf "==> %s\\n" "$*"; }\n'
                         'die() { printf "ERROR: %s\\n" "$*" >&2; exit 1; }\n'
                         'HERE="$1"; P=osx-64; ROLES=ndqgis; OS="$2"; OFFLINE_ONLY=0\n'
                         'CONDA_PKGS="$HERE/offline/conda/$P"\n. "$(dirname "$0")/block.sh"\n'
                         'echo "REACHED $MISS"\n')

            def go(os_name):
                return subprocess.run(["bash", run, here, os_name], capture_output=True, text=True)

            r = go("Darwin")                    # everything missing: 25 + Ollama, 20 listed
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("Missing (26):", r.stdout)
            self.assertIn("  offline/conda/osx-64/osx-64/p0.conda", r.stdout)
            self.assertIn("... and 6 more", r.stdout)
            self.assertIn("26 file(s) are missing (listed above)", r.stderr)
            self.assertIn("damit_ai/offline/", r.stderr)
            d = os.path.join(here, "offline", "conda", "osx-64", "osx-64")
            os.makedirs(d)
            for i in range(25):
                open(os.path.join(d, "p{}.conda".format(i)), "w").close()
            r = go("Darwin")                    # Nick's case: only the Ollama installer
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("Missing (1):\n  damit_ai/offline/ollama/Ollama-darwin.zip", r.stdout)
            os.makedirs(os.path.join(here, "damit_ai", "offline", "ollama"))
            open(os.path.join(here, "damit_ai", "offline", "ollama", "Ollama-darwin.zip"), "w").close()
            r = go("Darwin")                    # nothing missing: no list, carries on
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "REACHED 0")
            os.remove(os.path.join(d, "p3.conda"))
            r = go("Linux")                     # Linux lists it, then fetches (carries on)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("  offline/conda/osx-64/osx-64/p3.conda", r.stdout)
            self.assertIn("REACHED 1", r.stdout)

    def test_bash_scripts_parse(self):
        for f in ("install-all.sh", "download-all.sh", "tools/make_package.sh"):
            subprocess.run(["bash", "-n", os.path.join(SI, f)], check=True)
        subprocess.run(["bash", "-n", os.path.join(ROOT, "damit_ai", "install-local-ai-linux.sh")], check=True)


AI = os.path.join(ROOT, "damit_ai")


def slurp(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


@unittest.skipUnless(shutil.which("bash"), "no bash")
class TestSandbox(unittest.TestCase):
    """--sandbox DIR (install-all.sh), --prefix=DIR (install-local-ai-linux.sh) and their Windows
    twins put everything in one folder: nothing is written outside it (install test 2026-11-19)."""

    def run_installer(self, *args, home):
        env = {"HOME": home, "PATH": "/usr/bin:/bin", "LANG": "C",
               "DAMSUITE_ALLOW_ROOT": "1"}     # a CI or cloud runner may be root
        return subprocess.run(["bash", os.path.join(SI, "install-all.sh"), *args],
                              env=env, capture_output=True, text=True, timeout=60)

    def test_qgis_profiles_path_uses_qgis_own_layout(self):
        """QGIS 3.34 keeps profiles in <path>/profiles for --profiles-path <path> and for
        QGIS_CUSTOM_CONFIG_PATH (QgsUserProfileManager::resolveProfilesFolder). The installers
        wrote <path>/QGIS3/profiles, so QGIS opened from the launchers made an empty profile in
        <path>/profiles and loaded none of the plugins (seen on the box 2026-11-19)."""
        sh = slurp(SI, "install-all.sh")
        self.assertIn('PROFILES="$QGIS_PROFILES_PATH/profiles"; PROFILES_ARG=(--profiles-path "$QGIS_PROFILES_PATH")', sh)
        self.assertNotIn('$QGIS_PROFILES_PATH/QGIS3/profiles', sh)
        ps = slurp(SI, "install-all-windows.ps1")
        self.assertIn("$Profiles = Join-Path $QgisProfilesPath 'profiles'", ps)
        self.assertNotIn("Join-Path $QgisProfilesPath 'QGIS3\\profiles'", ps)

    def test_check_in_a_sandbox_reports_its_paths_and_writes_nothing(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            home = os.path.join(t, "home"); os.makedirs(home)
            sbx = os.path.join(t, "my sandbox")
            r = self.run_installer("--check", "--sandbox", sbx, home=home)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("QGIS profiles: %s/qgis_profile/profiles" % sbx, r.stdout)
            self.assertIn("sandbox: %s" % sbx, r.stdout)
            self.assertIn("sandbox port 11435", r.stdout)
            self.assertEqual(os.listdir(home), [], "nothing may be written in the home folder")

    def test_sandbox_refuses_the_options_that_place_things_one_by_one(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            for extra in (["--prefix", t], ["--qgis-profiles-path", t], ["--root", t]):
                r = self.run_installer("--check", "--sandbox", os.path.join(t, "s"), *extra, home=t)
                self.assertEqual(r.returncode, 2, extra)
                self.assertIn("cannot be combined with", r.stderr)
            r = self.run_installer("--check", "--sandbox", t, "--ollama-port", "x1", home=t)
            self.assertEqual(r.returncode, 2)
            r = self.run_installer("--check", "--anuga-env", t, home=t)
            self.assertEqual(r.returncode, 2)
            self.assertIn("only used with --qgis-env", r.stderr)
            r = self.run_installer("--check", "--sandbox", t, home=t)
            self.assertEqual(r.returncode, 2, "the home folder itself is not a sandbox")

    def test_without_sandbox_the_defaults_are_unchanged(self):
        """No --sandbox: the same profiles folder, suite folder and conda search as before."""
        sh = slurp(SI, "install-all.sh")
        self.assertIn('PREFIX="${DAMSUITE_PREFIX:-$HOME/dam-suite}"', sh)
        self.assertIn('PROFILES="$HOME/.local/share/QGIS/QGIS3/profiles"', sh)
        self.assertIn('PROFILES="$HOME/Library/Application Support/QGIS/QGIS3/profiles"', sh)
        self.assertIn('SBX_ENV=()', sh)
        self.assertIn('[ -z "$SANDBOX" ] || AIF+=("--prefix=$SANDBOX" "--ollama-port=$OLLAMA_PORT")', sh)

    def ai_step5(self, sandbox, rc, home):
        text = slurp(AI, "install-local-ai-linux.sh")
        step = text[text.index('say "Step 5 '):text.index('say "Done"')]
        code = ('set -euo pipefail\nsay(){ :; }; ok(){ echo "OK $*"; }; warn(){ echo "WARN $*"; }\n'
                'RC="%s"; LOCAL_AI="%s/local-ai"; MODELS_DIR="$LOCAL_AI/models"; NUM_CTX=8192\n'
                'VOR_DIR="$LOCAL_AI/vor"; RHOME="%s/Vor"; WATCH_MODEL=qwen3:4b; DO_HEIM=1; DO_VOR=1\n'
                'SANDBOX="%s"; OLLAMA_PORT=11435; OLLAMA=/x/ollama\n' % (rc, sandbox, sandbox, sandbox)) + step
        r = subprocess.run(["bash", "-c", code], env={"HOME": home, "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        return r.stdout

    def test_ai_sandbox_writes_env_sh_and_never_the_rc_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            home = os.path.join(t, "home"); os.makedirs(home)
            bashrc = os.path.join(home, ".bashrc")
            with open(bashrc, "w") as fh:
                fh.write("export EDITOR=vim\n")
            sbx = os.path.join(t, "sbx"); os.makedirs(os.path.join(sbx, "local-ai"))
            env_sh = os.path.join(sbx, "local-ai", "env.sh")
            for _ in range(2):              # a second run rewrites the file, it does not append
                self.ai_step5(sbx, env_sh, home)
            self.assertEqual(slurp(bashrc), "export EDITOR=vim\n")
            self.assertEqual(sorted(os.listdir(home)), [".bashrc"])
            e = slurp(env_sh)
            self.assertEqual(e.count("# >>> dam local AI (heim + vor) >>>"), 1)
            for needle in ('export OLLAMA_HOST="127.0.0.1:11435"', 'export OLLAMA_URL="http://127.0.0.1:11435"',
                           'HEIM_DB="%s/local-ai/knowledge.db"' % sbx, 'export VOR_HOME="%s/Vor"' % sbx,
                           "CONDA_REGISTER_ENVS=false", "dam-ollama-serve()", "alias heim-chat="):
                self.assertIn(needle, e)
            r = subprocess.run(["bash", "-n", env_sh], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_ai_installer_sandbox_keeps_out_of_home(self):
        t = slurp(AI, "install-local-ai-linux.sh")
        for needle in ('RHOME="$SANDBOX/Vor"; RC="$LOCAL_AI/env.sh"', 'OLLAMA_PORT="${OLLAMA_PORT:-11435}"',
                       '[[ -z "$SANDBOX" ]] || SERVE_ENV+=(HOME="$LOCAL_AI")',
                       'conda_sb create -y -p "$envpath"', 'if [[ -z "${SANDBOX:-}" && -z "${VOR_HOME:-}"',
                       "something else already answers on"):
            self.assertIn(needle, t)
        ps = slurp(AI, "install-local-ai-windows.ps1")
        self.assertIn("if (-not $Prefix) {      # -Prefix writes no user environment variables", ps)
        self.assertIn("$env:USERPROFILE = $LocalAI", ps)
        w = slurp(SI, "install-all-windows.ps1")
        self.assertIn("'/NoRegistry=1','/NoShortcuts=1'", w)
        self.assertIn("$NoShortcuts = $true", w)

    @unittest.skipUnless(shutil.which("pwsh"), "no pwsh")
    def test_powershell_scripts_parse(self):
        for f in (os.path.join(SI, "install-all-windows.ps1"), os.path.join(SI, "download-all-windows.ps1"),
                  os.path.join(AI, "install-local-ai-windows.ps1")):
            cmd = ("$e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile('%s',[ref]$null,[ref]$e);"
                   " if ($e) { $e | ForEach-Object { $_.Message }; exit 1 }" % f)
            r = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f + ": " + r.stdout + r.stderr)



FAKE_PACKAGER = """import os, sys, zipfile
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
for name in os.environ.get("FAKE_PLUGINS", "").split():
    path = os.path.join(out, name + "_0_1_0.zip")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(name + "/metadata.txt", "[general]\\nversion=0.1.0\\n")
    print("  {} v0.1.0: 1 files, 1 KB -> {}".format(name, os.path.basename(path)))
"""


@unittest.skipUnless(shutil.which("bash"), "no bash")
@unittest.skipIf(os.name == "nt", "install-all.sh is the Linux/macOS installer")
class TestCheckoutInstall(unittest.TestCase):
    """Install test 2026-11-21: install-all.sh run from a git checkout of damit (no plugins/, no lisflood/)
    installed no plugin, warned "no zip for ..." ten times, and still ended "Done, with warnings" with exit 0.
    A fake checkout here: the installer must build the DamIT zips, or stop with a clear error and exit 1, before
    anything is installed."""

    def make_tree(self, t, packager=True):
        repo = os.path.join(t, "repo")
        os.makedirs(os.path.join(repo, "suite_install"))
        shutil.copy(os.path.join(SI, "install-all.sh"), os.path.join(repo, "suite_install"))
        os.makedirs(os.path.join(repo, "damit_core"))
        os.makedirs(os.path.join(repo, "scripts"))
        if packager:
            with open(os.path.join(repo, "scripts", "package_plugins.py"), "w") as fh:
                fh.write(FAKE_PACKAGER)
        env_dir = os.path.join(t, "qgisenv")
        os.makedirs(os.path.join(env_dir, "conda-meta"))
        home = os.path.join(t, "home")
        os.makedirs(home)
        return repo, env_dir, home

    def run_it(self, repo, env_dir, home, sbx, *extra, plugins=""):
        env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C", "FAKE_PLUGINS": plugins,
               "DAMSUITE_ALLOW_ROOT": "1"}     # a CI or cloud runner may be root
        return subprocess.run(["bash", os.path.join(repo, "suite_install", "install-all.sh"), "--sandbox", sbx,
                               "--qgis-env", env_dir, "--no-ai", "--offline", *extra],
                              env=env, capture_output=True, text=True, timeout=120)

    def test_damsafety_without_zips_stops_with_exit_1_and_says_no_damsafety(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            repo, env_dir, home = self.make_tree(t)
            r = self.run_it(repo, env_dir, home, os.path.join(t, "sb"))
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            out = r.stdout + r.stderr   # the installer tees stderr into stdout
            self.assertIn("no DamSafety plugin zips", out)
            self.assertIn("--no-damsafety", out)
            self.assertIn("git checkout of damit", out)
            self.assertNotIn("Done", r.stdout)
            self.assertFalse(os.path.isdir(os.path.join(t, "sb", "qgis_profile")), "nothing installed")

    def test_a_checkout_builds_the_damit_zips(self):
        import tempfile
        names = "damit_core damit_catalog damit_setup damit_data damit_screener damit_runner damit_hazard damit_hazardlite damit_pmp damit_finder"
        with tempfile.TemporaryDirectory() as t:
            repo, env_dir, home = self.make_tree(t)
            sbx = os.path.join(t, "sb")
            r = self.run_it(repo, env_dir, home, sbx, "--no-damsafety", plugins=names)
            out = r.stdout + r.stderr
            self.assertIn("building the DamIT plugin zips from " + os.path.realpath(repo), out)
            built = sorted(os.listdir(os.path.join(sbx, "plugins-from-checkout", "damit")))
            self.assertEqual(len([b for b in built if b.endswith(".zip")]), 10, built)
            self.assertIn("    damit_core 0.1.0", r.stdout)
            self.assertNotIn("no DamIT plugin zips", out)
            # (the fake QGIS env stops it later, at "QGIS does not import"; that is not what is tested here)

    def test_no_zips_after_the_build_stops_with_exit_1(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            repo, env_dir, home = self.make_tree(t)
            r = self.run_it(repo, env_dir, home, os.path.join(t, "sb"), "--no-damsafety", plugins="")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            out = r.stdout + r.stderr
            self.assertIn("no DamIT plugin zips", out)
            self.assertIn("python3 scripts/package_plugins.py suite_install/plugins/damit", out)

    def test_a_missing_plugin_ends_in_an_error_not_done(self):
        sh = slurp(SI, "install-all.sh")
        self.assertIn('MISSING_PLUGINS="$MISSING_PLUGINS $p"', sh)
        a = sh.index('if [ -n "$MISSING_PLUGINS" ]; then')
        self.assertLess(a, sh.index('say "Done$('))
        self.assertIn('die "not installed:$MISSING_PLUGINS.', sh[a:a + 300])


class TestLisfloodMessages(unittest.TestCase):
    """Install test 2026-11-21: --qgis-env from a checkout said LISFLOOD-FP was skipped because "the shipped one did
    not pass its check"; a checkout ships none (tools/make_package.sh adds lisflood/), and nothing said so in the
    README. The real reason is named now, loudly, repeated in INSTALLED.txt, and --lisflood-exe is the way around."""

    def test_the_real_reason_is_named_and_the_old_wording_is_gone(self):
        sh = slurp(SI, "install-all.sh")
        self.assertNotIn("the shipped one did not pass its check", sh)
        self.assertIn("this folder ships no LISFLOOD-FP", sh)
        self.assertIn("a git checkout has none", sh)
        self.assertIn('[ -z "$LF_WHY" ] || echo "  NO LISFLOOD-FP: $LF_WHY"', sh)
        self.assertIn("--lisflood-exe) LF_EXE_ARG=", sh)
        readme = slurp(SI, "README.md")
        self.assertIn("--lisflood-exe", readme)
        self.assertIn("no LISFLOOD-FP binary", readme)

    @unittest.skipUnless(shutil.which("bash"), "no bash")
    def test_lisflood_exe_is_checked_before_it_is_used(self):
        import tempfile
        sh = slurp(SI, "install-all.sh")
        lf_ok = next(l for l in sh.splitlines() if l.startswith("lf_ok() {"))
        with tempfile.TemporaryDirectory() as t:
            good = os.path.join(t, "lisflood")
            with open(good, "w") as fh:
                fh.write('#!/bin/sh\n# inittm_depth nd-breach-runner: SGC arrival depth\necho "LISFLOOD-FP 8.3.0"\n')
            os.chmod(good, 0o755)
            bad = os.path.join(t, "old")
            with open(bad, "w") as fh:
                fh.write('#!/bin/sh\n# inittm_depth\necho "LISFLOOD-FP 8.2"\n')
            os.chmod(bad, 0o755)
            code = 'LF_SGC_MARK="nd-breach-runner: SGC arrival depth"\n' + lf_ok + '\nlf_ok "$1" && echo OK || echo NO'
            self.assertEqual(subprocess.run(["bash", "-c", code, "x", good], capture_output=True, text=True).stdout.strip(), "OK")
            self.assertEqual(subprocess.run(["bash", "-c", code, "x", bad], capture_output=True, text=True).stdout.strip(), "NO")


class TestWindowsCheckoutInstall(unittest.TestCase):
    """The same checkout case in install-all-windows.ps1: a set with no zips stops before installing anything,
    and a plugin that is missing at the self-check ends in an error (exit 1), not "Done, with warnings"."""

    def test_missing_zips_stop_the_windows_installer(self):
        ps = slurp(SI, "install-all-windows.ps1")
        self.assertIn("function Assert-Zips", ps)
        self.assertIn("python scripts\\package_plugins.py suite_install\\plugins\\damit", ps)
        self.assertIn("-NoDamSafety", ps[ps.index("function Assert-Zips"):])
        self.assertIn("$MissingPlugins", ps)
        a = ps.index("if ($MissingPlugins.Count)")
        self.assertLess(a, ps.index("Say $(if ($Fail)"))


class TestMiniforgeFolder(unittest.TestCase):
    """Install test 2026-11-30 (Windows 11 PC, user folder C:\\Users\\<first> <last>): Miniforge's silent installer
    refused the sandbox's miniforge3 folder for its space (exit 2), and the same folder's 8.3 short name for its ~.
    install-all-windows.ps1 found out only after downloading all 380 packages, by the missing folder, with
    "Miniforge did not install to ...". Both installers now check Miniforge's folder before downloading, say what
    to do, and the Windows one reads Miniforge's exit code and lets its message show."""

    def test_windows_checks_the_folder_before_the_download(self):
        ps = slurp(SI, "install-all-windows.ps1")
        check = ps.index("$why = CondaDirProblem $MiniforgeDir")
        self.assertLess(ps.index("$Conda = Find-Conda"), check)
        self.assertLess(check, ps.index("# 1. offline files"))
        self.assertLess(check, ps.index("download-all-windows.ps1') @dl"))
        block = ps[check - 200:check + 800]
        self.assertIn("if (-not $Conda -and -not $QgisEnv)", block)
        self.assertIn("Nothing has been downloaded or installed", block)
        self.assertIn("$(MiniforgeHow)", block)
        self.assertIn("$CondaDirRefused", block)
        # the advice names the option that decided the folder
        a = ps.index("function MiniforgeHow")
        how = ps[a:ps.index("\n}\n", a)]
        self.assertIn("-Sandbox C:\\dsuite-sb", how)
        self.assertIn("-Root C:\\dsuite-root", how)
        self.assertIn("set DAMSUITE_MINIFORGE=C:\\dsuite\\miniforge3", how)
        self.assertLess(a, check)
        # and so does the message after a failed Miniforge install
        post = ps[ps.index("if ($mfp.ExitCode -ne 0"):]
        self.assertIn("$(MiniforgeHow)", post[:600])

    def test_windows_reads_miniforge_exit_code(self):
        ps = slurp(SI, "install-all-windows.ps1")
        self.assertNotIn("Start-Process -Wait -FilePath $exe", ps)
        self.assertIn('$mfp = Start-Process -FilePath $exe -ArgumentList ($mfArgs + "/D=$MiniforgeDir") -NoNewWindow -PassThru', ps)
        self.assertIn("$null = $mfp.Handle; $mfp.WaitForExit()", ps)
        self.assertIn("if ($mfp.ExitCode -ne 0 -or -not (Test-Path $Conda))", ps)

    @unittest.skipUnless(shutil.which("pwsh"), "no pwsh")
    def test_windows_folder_rule(self):
        ps = slurp(SI, "install-all-windows.ps1")
        a = ps.index("function CondaDirProblem")
        fn = ps[a:ps.index("\n}\n", a) + 3]
        cases = {
            "C:\\Users\\First Last\\desk-install-test-20261130\\sb\\miniforge3": "it has a space",
            "C:\\Users\\NICHOL~1\\DESK-I~1\\sb\\miniforge3": "it has the character(s) '~'",
            "C:\\a(b)\\miniforge3": "it has the character(s) '(' ')'",
            "C:\\Users\\O'Brien\\miniforge3": "it has the character(s) '''",
            "C:\\R&D\\miniforge3": "it has the character(s) '&'",
            "C:\\dsuite#2\\miniforge3": "it has the character(s) '#'",
            "C:\\dsuite-sb\\miniforge3": "",
            "C:\\dsuite-test-20261130\\sb\\miniforge3": "",
            "C:\\Users\\jdoe\\miniforge3": "",
            "C:\\Users\\Jos\u00e9\\miniforge3": "",     # the ANSI code page: Miniforge takes it
        }
        for path, want in cases.items():
            cmd = fn + "\nWrite-Output ('[' + (CondaDirProblem '" + path.replace("'", "''") + "') + ']')"
            r = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "[" + want + "]", path)

    def test_mac_linux_checks_the_folder_before_the_download(self):
        sh = slurp(SI, "install-all.sh")
        check = sh.index('case "$MINIFORGE_DIR" in')
        self.assertLess(sh.index("locate_conda\n"), check)
        self.assertLess(check, sh.index("# 1. offline files"))
        guard = sh[check - 400:check]
        # no conda and no --qgis-env, or a conda without mamba (Miniforge is then installed next to it)
        self.assertIn('if [ -z "$CONDA_EXE" ]; then [ -n "$QGIS_ENV" ] || MF_NEW=1', guard)
        self.assertIn('elif [ ! -x "$("$CONDA_EXE" info --base)/bin/mamba" ] && [ ! -x "$MINIFORGE_DIR/bin/conda" ]; then MF_NEW=1; fi', guard)

    @unittest.skipUnless(shutil.which("bash"), "no bash")
    @unittest.skipIf(os.name == "nt", "install-all.sh is the Linux/macOS installer")
    def test_a_sandbox_with_a_space_stops_first(self):
        """A fake damit checkout (as TestCheckoutInstall), no --qgis-env and no conda: a sandbox folder with a space
        stops with exit 1 before step 1; without the space the same run gets to step 1 (where --offline stops it)."""
        import tempfile
        names = "damit_core damit_catalog damit_setup damit_data damit_screener damit_runner damit_hazard damit_hazardlite damit_pmp damit_finder"
        with tempfile.TemporaryDirectory() as t:
            repo, _env, home = TestCheckoutInstall.make_tree(None, t)
            shutil.copytree(LOCKS, os.path.join(repo, "suite_install", "locks"))   # step 1 reads them
            env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C", "FAKE_PLUGINS": names,
                   "DAMSUITE_ALLOW_ROOT": "1"}     # a CI or cloud runner may be root

            def run(*place, path=None):
                e = dict(env, PATH=path) if path else env
                return subprocess.run(["bash", os.path.join(repo, "suite_install", "install-all.sh"), *place,
                                       "--no-ai", "--no-damsafety", "--offline"],
                                      env=e, capture_output=True, text=True, timeout=120)
            r = run("--sandbox", os.path.join(t, "with space", "sb"))
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 1, out[-2000:])
            self.assertIn("cannot be installed to '" + os.path.join(t, "with space", "sb", "miniforge3") + "'", out)
            self.assertIn("refuses a folder with a space", out)
            self.assertIn("--sandbox folder that has none", out)
            self.assertNotIn("Missing (", out)
            r = run("--sandbox", os.path.join(t, "nospace", "sb"))
            out = r.stdout + r.stderr
            self.assertNotIn("cannot be installed to", out)
            self.assertIn("Missing (", out)                  # step 1, where --offline stops it
            self.assertIn("file(s) are missing", out)
            # a conda without mamba next to it (Miniconda, Anaconda): step 2 installs Miniforge next to it, so
            # its folder (here --root's) is checked as well
            fake = os.path.join(t, "fakeconda")
            os.makedirs(os.path.join(fake, "bin"))
            conda = os.path.join(fake, "bin", "conda")
            with open(conda, "w") as f:
                f.write('#!/bin/sh\n[ "$1 $2" = "info --base" ] && echo "' + fake + '"\nexit 0\n')
            os.chmod(conda, 0o755)
            r = run("--root", os.path.join(t, "with space", "r"),
                    path=os.path.join(fake, "bin") + os.pathsep + env["PATH"])
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 1, out[-2000:])
            self.assertIn("cannot be installed to '" + os.path.join(t, "with space", "r", "miniforge3") + "'", out)
            self.assertIn("--root folder that has none", out)
            self.assertNotIn("Missing (", out)



class TestWindowsEnvBuild(unittest.TestCase):
    """Install test 2026-11-30 (Windows 11 PC, long paths off), runs 3 and 4: mamba unpacked each file:/// package
    into <cache>\file\<the offline folder>\..., files reached 283 characters, and mamba stopped with "Package cache
    error" after 38 minutes. Make-Env returned mamba's output along with its result, so the failed ndqgis never
    stopped the install; it crashed later on ndanuga's missing python.exe."""

    def test_make_env_returns_only_its_result(self):
        ps = slurp(SI, "install-all-windows.ps1")
        a = ps.index("function Make-Env")
        fn = ps[a:ps.index("\n}\n", a)]
        self.assertIn("--file $tmp | Out-Host; $code = $LASTEXITCODE", fn)
        self.assertNotIn("return $okc", fn)
        self.assertIn("if ($code -eq 0) { return $true }", fn)
        self.assertIn("mamba could not build conda env $name", fn)
        # a half-built env is removed, so the next run does not keep it as 'already exists'
        self.assertIn("Remove-Item -Recurse -Force (EnvPrefix $name)", fn)
        # every other line that writes output in Make-Env goes to the host (Say/Ok/Warn) or is discarded
        for line in fn.splitlines():
            if "New-Item" in line:
                self.assertIn("$null = New-Item", line)

    def test_a_failed_qgis_env_stops_the_install(self):
        ps = slurp(SI, "install-all-windows.ps1")
        self.assertIn("if (-not (Make-Env 'ndqgis' 'ndqgis')) { Die 'the QGIS env could not be built' }", ps)
        self.assertLess(ps.index("$PkgRoute = PkgRoute $PkgCache $CondaPkgs $LongOn"),
                        ps.index("if (-not (Make-Env 'ndqgis' 'ndqgis'))"))

    def test_the_cache_route_installs_by_the_conda_forge_url(self):
        ps = slurp(SI, "install-all-windows.ps1")
        a = ps.index("function Make-Env")
        fn = ps[a:ps.index("\n}\n", a)]
        self.assertIn("$c = Join-Path $PkgCache (Split-Path $f -Leaf)", fn)
        self.assertIn('$spec.Add("$($l[0])#$($l[2])")', fn)        # https://conda.anaconda.org/... #md5
        self.assertIn("([Uri]$f).AbsoluteUri", fn)                  # the file route is kept for short paths
        self.assertIn("--offline", fn)

    def test_too_long_a_cache_stops_before_anything_is_built(self):
        ps = slurp(SI, "install-all-windows.ps1")
        a = ps.index("$PkgRoute = PkgRoute $PkgCache $CondaPkgs $LongOn")
        block = ps[a:a + 700]
        self.assertIn("(CacheRouteLength $PkgCache) -gt 258", block)
        self.assertIn("Nothing was built", block)
        self.assertIn("-Sandbox C:\\ds\\s", block)

    @unittest.skipUnless(shutil.which("pwsh"), "no pwsh")
    def test_route_rule(self):
        ps = slurp(SI, "install-all-windows.ps1")
        a = ps.index("$PkgOwnMax = ")
        fns = ps[a:ps.index("function SeedPkg", a)]
        offline_run4 = "C:\\dsuite-test-20261130\\pkg\\dam-suite-desk-2026-11-30\\offline\\conda\\win-64"
        cases = [
            # (cache, offline folder, long paths on, DAMSUITE_PKG_ROUTE, route, file-route length)
            ("C:\\dsuite-test-20261130\\sb2\\conda-pkgs", offline_run4, "$false", "", "cache", 286),  # run 4: 283 seen
            ("C:\\dsuite-test-20261130\\sb2\\conda-pkgs", offline_run4, "$true", "", "file", 286),
            ("C:\\ds\\s\\conda-pkgs", "C:\\ds\\p\\offline\\conda\\win-64", "$false", "", "file", 220),
            ("C:\\Users\\jdoe\\miniforge3\\pkgs",
             "C:\\Users\\jdoe\\Downloads\\dam-suite-2026-11-30\\offline\\conda\\win-64", "$false", "", "cache", 268),
            ("C:\\ds\\s\\conda-pkgs", "C:\\ds\\p\\offline\\conda\\win-64", "$false", "cache", "cache", 220),
            ("C:\\dsuite-test-20261130\\sb2\\conda-pkgs", offline_run4, "$false", "file", "file", 286),
        ]
        for cache, offline, longon, forced, want, length in cases:
            cmd = (fns + "\n$env:DAMSUITE_PKG_ROUTE = '" + forced + "'\n"
                   "Write-Output ((PkgRoute '" + cache + "' '" + offline + "' " + longon + ") + ' ' + "
                   "(FileRouteLength '" + cache + "' '" + offline + "'))")
            r = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "{} {}".format(want, length), (cache, offline, longon, forced))


def bash_func(sh, name):
    """One top-level shell function of install-all.sh, as text (it ends at the first line that starts with })."""
    return re.search(r"^" + name + r"\(\) \{.*?^\}", sh, re.S | re.M).group(0)


SH_STUBS = 'say() { printf "==> %s\\n" "$*"; }; ok() { echo "OK $*"; }; warn() { echo "WARN $*" >&2; }\n'


def ps_func(ps, name):
    """One top-level function of install-all-windows.ps1, as text (it ends at the first line that is only })."""
    a = ps.index("\nfunction " + name + "(") + 1
    return ps[a:ps.index("\n}\n", a) + 3]


class TestLisfloodTruth(unittest.TestCase):
    """2026-12-01: with no LISFLOOD-FP both installers and the README said "the Runners use their built-in engine".
    That is true of the DamIT Runner only (damit_runner/flood/lisflood.py: none found = the built-in engine, with a
    warning). The DamSafety Runner stops a LISFLOOD-FP run (its default flood model) and asks for the executable (its
    numpy engine is opt-in); only its Boann models and "Recommended (auto)" run without LISFLOOD-FP, and only where
    Boann itself can run: a Mac GPU, the Boann CPU libraries (tools/make_package.sh builds them for Windows only, and
    only with MinGW on the build machine) or a C++ compiler (DamSafety_Runner core/lisflood.py choose_auto: with none
    of them "Recommended (auto) found no flood engine"). The words now say what each one does."""

    UNTRUE = ("the Runners use their built-in engine", "The Runners will use their BUILT-IN engine",
              "BUILT-IN engine instead of LISFLOOD-FP", "LISFLOOD_EXE:-built-in engine", "{'built-in engine'}",
              "else the Runners' built-in engine")
    TRUE = ("a DamSafety Runner run whose flood model is LISFLOOD-FP (the default) stops and asks for the executable",
            'its Boann models and "Recommended (auto)" need no LISFLOOD-FP where Boann can run: a Mac GPU, the Boann '
            'CPU libraries shipped for Windows, or a C++ compiler',
            "the DamIT Runner falls back to its slow built-in engine, with a warning")
    # the same untrue claim in any other words: a sentence that gives both Runners ("the Runners", "both Runners") an
    # engine of their own
    UNTRUE_RE = (r"(?i)\b(the|both) Runners\b[^.;:]{0,80}\b(built-in|own) engine",
                 r"(?i)\bengine of their own\b", r"(?i)\bboth Runners (then |still )?run\b")

    def test_the_untrue_sentences_are_gone_and_the_true_ones_are_there(self):
        for f in ("install-all.sh", "install-all-windows.ps1", "README.md"):
            text = " ".join(slurp(SI, f).split())        # the README wraps its lines
            for bad in self.UNTRUE:
                self.assertNotIn(bad, text, f)
            for good in self.TRUE:
                self.assertIn(good, text, f)
            for pat in self.UNTRUE_RE:
                self.assertNotRegex(text, pat, f)
            self.assertNotIn('"Recommended (auto)" need none', text, f)       # not without saying where
        for bad in ("(both Runners then run on a built-in engine)", "Without it both Runners still run, on an engine of their own.",
                    "The Runners will use their BUILT-IN engine instead."):
            self.assertTrue(any(re.search(pat, bad) for pat in self.UNTRUE_RE), bad)   # the patterns do catch them

    def test_skip_and_record_use_the_true_words(self):
        sh = slurp(SI, "install-all.sh")
        for want in ('warn "LISFLOOD-FP skipped (--skip-lisflood): $LF_NONE"',
                     'LF_REC="${LISFLOOD_EXE:-not installed}"', '| LISFLOOD-FP $LF_REC"',
                     '[ -n "$LISFLOOD_EXE$LF_KEPT" ] || echo "  Without LISFLOOD-FP: $LF_NONE."',
                     '(= "not set": no LISFLOOD-FP)'):
            self.assertIn(want, sh)
        ps = slurp(SI, "install-all-windows.ps1")
        for want in ('Warn "LISFLOOD-FP skipped (-SkipLisflood): $LfNone"',
                     'Warn "no patched lisflood.exe in this package: $LfNone"',
                     "elseif ($SkipLisflood) {'not installed (skipped)'} else {'not installed'}",
                     'if (-not $Lisflood -and -not $LfKept) { $rec += "  Without LISFLOOD-FP: $LfNone." }'):
            self.assertIn(want, ps)
        self.assertIn("`LISFLOOD-FP not installed`", slurp(SI, "README.md"))

    @unittest.skipUnless(shutil.which("bash"), "no bash")
    def test_the_banner_names_both_runners(self):
        sh = slurp(SI, "install-all.sh")
        code = 'warn() { echo "$*"; }\n' + bash_func(sh, "lf_banner") + '\nlf_banner "a reason."; echo "WHY=$LF_WHY"'
        out = subprocess.run(["bash", "-c", code], capture_output=True, text=True, check=True).stdout
        for want in ("NO LISFLOOD-FP INSTALLED: a reason.",
                     "DamSafety Runner: a run whose flood model is LISFLOOD-FP (the default) stops and",
                     'asks for the executable. Its Boann models and "Recommended (auto)" need no',
                     "LISFLOOD-FP where Boann can run: a Mac GPU, the Boann CPU libraries shipped",
                     "for Windows, or a C++ compiler.",
                     "DamIT Runner: falls back to its slow built-in engine, with a warning.",
                     "--lisflood-exe /path/to/lisflood", "WHY=a reason."):
            self.assertIn(want, out)
        self.assertNotIn("BUILT-IN", out)
        joined = " ".join(out.split())
        for good in self.TRUE[1:2]:                               # the banner says the same condition as LF_NONE
            self.assertIn(good.replace("its Boann", "Its Boann"), joined)
        box = out.splitlines()
        new = box[box.index("NO LISFLOOD-FP INSTALLED: a reason.") + 1:]
        new = new[:[i for i, l in enumerate(new) if l.startswith("To get LISFLOOD-FP")][0]]
        self.assertEqual(len(new), 5, out)
        self.assertTrue(all(len(l) <= 80 for l in new), new)     # the new lines fit the 80-wide box

    @unittest.skipUnless(shutil.which("bash"), "no bash")
    def test_what_is_in_bin_matches_the_record(self):
        """Both Runners take the first executable in <suite folder>/bin without running it. So a shipped binary that
        does not run here must not stay there after the "NO LISFLOOD-FP INSTALLED" warning, and with --skip-lisflood
        a usable one from an earlier install is not recorded as "not installed"."""
        sh = slurp(SI, "install-all.sh")
        a = sh.index("LF_KEPT=\"\"\n")
        skip = sh[a:sh.index("\nelse\n", a)]
        self.assertIn('if [ "$SKIP_LISFLOOD" = 1 ] && lf_ok "$PREFIX/bin/lisflood"; then\n  LF_KEPT="$PREFIX/bin/lisflood"', skip)
        self.assertIn('elif [ "$SKIP_LISFLOOD" = 1 ]; then warn "LISFLOOD-FP skipped (--skip-lisflood): $LF_NONE"', skip)
        self.assertIn('if [ -n "$LF_KEPT" ]; then LF_REC="skipped (the one from an earlier install is still at $LF_KEPT)"; fi', sh)
        self.assertIn('"lisflood_exe=${LISFLOOD_EXE:-${LF_KEPT:-}}"', sh)
        # only this run's own copy of the shipped file is removed, and only when no LISFLOOD-FP came out of the run
        self.assertIn('if [ -z "$LISFLOOD_EXE" ] && [ "${LF_SHIPPED_BAD:-0}" = 1 ] && [ -f "$PREFIX/bin/lisflood" ]; then\n'
                      '      rm -f "$PREFIX/bin/lisflood" ||', sh)
        ps = slurp(SI, "install-all-windows.ps1")
        for want in ("if ((Test-Path -LiteralPath $lfOld) -and (HasText $lfOld 'inittm_depth')) { $LfKept = $lfOld }",
                     'elseif ($LfKept) {"skipped (the one from an earlier install is still at $LfKept)"}',
                     'lisflood_exe = "$Lisflood$LfKept"',
                     "try { if (Test-Path $src) { Remove-Item -LiteralPath $dst -Force } } catch { Warn"):
            self.assertIn(want, ps)


def this_platform():
    """The installer's name for this machine (install-all.sh, "0. platform"), or None where it does not run."""
    import platform
    return {("Linux", "x86_64"): "linux-64", ("Darwin", "arm64"): "osx-arm64",
            ("Darwin", "x86_64"): "osx-64"}.get((platform.system(), platform.machine()))


# Stand-ins for the end-to-end tests below. No conda, QGIS or ANUGA is needed: "mamba run -p <env> python" starts
# this Python with the env's bin first on PATH, "mamba create -p <env>" makes a folder that only looks like an env
# (conda-meta and a python that finds empty anuga and gmsh modules), and the "QGIS env" has a qgis package whose
# QSettings keeps key=value lines. What is tested is the installer's own logic, not the real engines.
FAKE_MAMBA = r"""#!/bin/bash
case "$1" in
  info) echo "@BASE@" ;;
  run) shift; pre=""
       while [ "${1:0:1}" = - ]; do if [ "$1" = -p ]; then pre="$2"; shift; fi; shift; done
       export PATH="$pre/bin:$PATH"; exec "$@" ;;
  create) shift; pre=""; spec=""
       while [ $# -gt 0 ]; do case "$1" in -p) pre="$2"; shift ;; --file) spec="$2"; shift ;; esac; shift; done
       echo "$pre" >> "@BASE@/create.calls"; cp "$spec" "@BASE@/last.spec"
       mkdir -p "$pre/conda-meta" "$pre/bin" "$pre/stub"
       echo '__version__ = "4.1.0"' > "$pre/stub/anuga.py"; echo '__version__ = "4.15.0"' > "$pre/stub/gmsh.py"
       printf '#!/bin/bash\nexport PYTHONPATH=%q\nexec %q "$@"\n' "$pre/stub" "@PY@" > "$pre/bin/python"
       chmod +x "$pre/bin/python" ;;
  *) echo "fake conda $*" ;;
esac
"""
FAKE_QSETTINGS = '''import os
class QSettings:
    IniFormat = 1
    NoError = 0
    def __init__(self, path, fmt):
        self.path, self.d = path, {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                for line in fh.read().splitlines():
                    k, _, v = line.partition("=")
                    self.d[k] = v
    def value(self, key, default=None):
        return self.d.get(key, default)
    def setValue(self, key, value):
        self.d[key] = "true" if value is True else str(value)
    def sync(self):
        if os.environ.get("FAKE_QSETTINGS_FAIL"):       # a settings file that cannot be written
            return
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("".join("%s=%s\\n" % kv for kv in sorted(self.d.items())))
    def status(self):
        return 1 if os.environ.get("FAKE_QSETTINGS_FAIL") else 0
'''
DAMIT_NAMES = ("damit_core damit_catalog damit_setup damit_data damit_screener damit_runner damit_hazard "
               "damit_hazardlite damit_pmp damit_finder")
DS_NAMES = ("DamSafety_Core DamSafety_Setup DamSafety_Data DamSafety_Screening DamSafety_Runner DamSafety_Hazard "
            "DamSafety_HazardLite DamSafety_PMP DamSafety_Finder")


def fake_conda(base, ndqgis=True):
    """A stand-in Miniforge in `base`: bin/conda and bin/mamba (FAKE_MAMBA) and, with ndqgis, envs/ndqgis whose
    python is this Python with a stand-in qgis package (and numpy, for the self-check's version line)."""
    import sys
    os.makedirs(os.path.join(base, "bin"))
    for name in ("conda", "mamba"):
        with open(os.path.join(base, "bin", name), "w") as fh:
            fh.write(FAKE_MAMBA.replace("@BASE@", base).replace("@PY@", sys.executable))
        os.chmod(os.path.join(base, "bin", name), 0o755)
    if ndqgis:
        env = os.path.join(base, "envs", "ndqgis")
        pkg = os.path.join(env, "share", "qgis", "python", "qgis")
        os.makedirs(os.path.join(pkg, "PyQt")); os.makedirs(os.path.join(env, "conda-meta")); os.makedirs(os.path.join(env, "bin"))
        for rel, text in (("__init__.py", ""), ("core.py", 'class Qgis:\n    QGIS_VERSION = "3.34.0-StandIn"\n'),
                          ("PyQt/__init__.py", ""), ("PyQt/QtCore.py", FAKE_QSETTINGS),
                          ("../numpy.py", '__version__ = "1.26.4"\n')):
            with open(os.path.join(pkg, rel), "w") as fh:
                fh.write(text)
        with open(os.path.join(env, "bin", "python"), "w") as fh:
            fh.write('#!/bin/bash\nexec "%s" "$@"\n' % sys.executable)
        os.chmod(os.path.join(env, "bin", "python"), 0o755)
    return os.path.join(base, "bin", "conda")


def tree(root, skip=("logs",)):
    """{relative path: sha256, or the link's target} of every file under root, for "nothing else changed"."""
    import hashlib
    out = {}
    for d, dirs, files in os.walk(root):
        if d == root:
            dirs[:] = [x for x in dirs if x not in skip]
        for name in files + [x for x in dirs if os.path.islink(os.path.join(d, x))]:
            p = os.path.join(d, name)
            if os.path.islink(p):
                out[os.path.relpath(p, root)] = "-> " + os.readlink(p)
            else:
                with open(p, "rb") as fh:
                    out[os.path.relpath(p, root)] = hashlib.sha256(fh.read()).hexdigest()
    return out


@unittest.skipUnless(shutil.which("bash"), "no bash")
@unittest.skipIf(os.name == "nt", "install-all.sh is the Linux/macOS installer")
class TestAnugaSwitches(unittest.TestCase):
    """2026-12-01: ANUGA now or later. --skip-anuga (-SkipAnuga) leaves the ndanuga env out, which is not a failed
    check. --only-anuga (-OnlyAnuga) adds ANUGA to an install that is already there and changes nothing else: a
    full install would replace the plugins, remove DamIT Desk and copy it again, rewrite ndsuite/dams_folder and
    the other settings, copy or build LISFLOOD-FP, run the local-AI installers and, on Linux, fetch every missing
    file of every part."""

    def run_installer(self, *args, home, script=None, **more):
        env = dict({"HOME": home, "PATH": "/usr/bin:/bin", "LANG": "C", "DAMSUITE_ALLOW_ROOT": "1"}, **more)
        return subprocess.run(["bash", script or os.path.join(SI, "install-all.sh"), *args],
                              env=env, capture_output=True, text=True, timeout=120)

    def test_the_switches_are_documented_and_parsed(self):
        sh = slurp(SI, "install-all.sh")
        head = sh[:sh.index("\nset -eo pipefail")]
        for opt in ("--skip-anuga", "--only-anuga", "--no-shortcuts"):
            self.assertIn(opt, head)
            self.assertIn(opt + ")", sh[len(head):], opt)
        r = self.run_installer("--help", home="/nonexistent")
        self.assertEqual(r.returncode, 0, r.stderr)
        for opt in ("--skip-anuga", "--only-anuga", "--no-shortcuts", "installed.json"):
            self.assertIn(opt, r.stdout)
        ps = slurp(SI, "install-all-windows.ps1")
        head = ps[:ps.index("#>")]
        for opt in ("-SkipAnuga", "-OnlyAnuga", "-NoShortcuts", "installed.json"):
            self.assertIn(opt, head)
        self.assertIn("[switch]$SkipAnuga, [switch]$OnlyAnuga", ps)
        readme = slurp(SI, "README.md")
        for opt in ("--skip-anuga", "--only-anuga", "--no-shortcuts", "-SkipAnuga", "-OnlyAnuga", "installed.json"):
            self.assertIn("`" + opt + "`", readme)
        self.assertIn("ANUGA python none (skipped)", readme)
        # --skip-anuga skips the build, not always the download (download-all cannot leave one env out): said in all three
        joined = " ".join(readme.split())
        self.assertIn("The switch skips the build, not always the download", joined)
        self.assertNotIn("the largest part of the install", joined)
        self.assertIn("It skips the build, not always the download", " ".join(sh[:sh.index("\nset -eo pipefail")].replace("#", "").split()))
        self.assertIn("It skips the build, not always the download", " ".join(head.split()))
        self.assertIn('[ "$SKIP_ANUGA" != 1 ] || echo "  (--skip-anuga skips the build of the ndanuga env; download-all.sh still fetches', sh)
        self.assertIn("if ($SkipAnuga) { Write-Host '  (-SkipAnuga skips the build of the ndanuga env; download-all still fetches", ps)
        # --only-anuga: what exit 0 means, and how a tool calls it on Windows (the .cmd ends with "pause")
        self.assertIn("It exits 0 only when ANUGA imports and its python is in the QGIS settings of every installed profile it found (at least one)", joined)
        for text in (joined, " ".join(head.split())):
            self.assertIn("powershell -NoProfile -ExecutionPolicy Bypass -File install-all-windows.ps1 -OnlyAnuga", text)
        self.assertIn("pause", slurp(SI, "install-all-windows.cmd"))            # still true of the wrapper

    def test_skip_anuga_is_treated_like_skip_lisflood(self):
        sh = slurp(SI, "install-all.sh")
        # ANUGA_SKIPPED / $AnugaSkipped is set only where ANUGA is really left out: an ndanuga env that is there and
        # does not import is a failed check and "none", not "none (skipped)", with --skip-anuga too
        for want in ('[ "$SKIP_ANUGA" = 1 ] && ROLES="ndqgis"',
                     'if [ "$SKIP_ANUGA" = 1 ] && [ ! -d "$ANUGA_PREFIX/conda-meta" ]; then ANUGA_PREFIX=""',
                     'elif [ "$SKIP_ANUGA" = 1 ]; then ANUGA_PY=""; ANUGA_SKIPPED=1; warn "ANUGA skipped (--skip-anuga): the ANUGA tier is off"',
                     '[ -n "$ANUGA_PY" ] || [ "$ANUGA_SKIPPED" = 1 ] || { warn "no ANUGA tier"; FAIL=1; }',
                     '[ "$ANUGA_SKIPPED" = 1 ]; then ANUGA_REC="none (skipped)"; fi',
                     'if [ -z "$ANUGA_PY" ] && [ "${ANUGA_SKIPPED:-0}" = 1 ]; then askip=1; fi',
                     'if [ -z "$ANUGA_PY" ] && [ "$ANUGA_SKIPPED" = 1 ] && [ -z "$QGIS_ENV" ]; then'):
            self.assertIn(want, sh)
        self.assertEqual(sh.count("ANUGA_SKIPPED=1"), 1)
        ps = slurp(SI, "install-all-windows.ps1")
        for want in ("if ($SkipAnuga) { $Roles = @($Roles | Where-Object { $_ -ne 'ndanuga' }) }",
                     "} elseif ($SkipAnuga -and -not (Test-Path (Join-Path (EnvPrefix 'ndanuga') 'conda-meta'))) {",
                     "Warn 'ANUGA skipped (-SkipAnuga): the ANUGA tier is off'; $AnugaPy = ''; $AnugaSkipped = $true",
                     "} elseif (-not $AnugaSkipped) { $Fail = $true }",
                     "elseif ($AnugaSkipped) {'none (skipped)'} else {'none'}",
                     "anuga_skipped = [bool]($AnugaSkipped -and -not $AnugaPy)",
                     "if ($AnugaSkipped -and -not $AnugaPy -and -not $QgisEnv) {"):
            self.assertIn(want, ps)
        self.assertEqual(ps.count("$AnugaSkipped = $true"), 2)        # -SkipAnuga with no env, and with -QgisEnv alone

    def test_windows_never_hands_python_an_empty_argument(self):
        """Windows PowerShell 5.1 does not pass an empty-string argument on to an .exe. With no ANUGA (-SkipAnuga) or
        no LISFLOOD-FP (-SkipLisflood) every later argument of the settings script moved one place: the ANUGA key got
        lisflood.exe, the LISFLOOD-FP keys the thread count, ndsuite/dams_folder the stamp, and the first plugin
        was not enabled. "-" now stands for "none"."""
        ps = slurp(SI, "install-all-windows.ps1")
        a = ps.index("function Write-Settings(")
        fn = ps[a:ps.index("\n}\n", a)]
        for want in ("$sAnuga = '-'; if ($AnugaPy) { $sAnuga = \"$AnugaPy\" }",
                     "$sLisflood = '-'; if ($Lisflood) { $sLisflood = \"$Lisflood\" }",
                     "$sSkipped = '0'; if ($AnugaSkipped) { $sSkipped = '1' }",
                     "QPy $SettingsPy $ini $which $sAnuga $sLisflood \"$Threads\" (Join-Path $Run 'Dams') $Stamp $sSkipped @names"):
            self.assertIn(want, fn)
        # no call of the QGIS python passes a value that may be empty: only -OnlyAnuga's does, after ANUGA was found
        calls = [l.strip() for l in ps.splitlines() if re.match(r"\s*QPy \$", l)]
        self.assertEqual(len(calls), 2, calls)
        for call in calls:
            self.assertNotIn("$Lisflood", call)
        self.assertEqual([c for c in calls if "$AnugaPy" in c], ['QPy $oaPy $oaIni $oaPair[0] "$AnugaPy"'])
        self.assertLess(ps.index("if (-not $AnugaPy) {\n    $oaEnv = EnvPrefix 'ndanuga'"), ps.index('QPy $oaPy $oaIni $oaPair[0] "$AnugaPy"'))
        script = ps[ps.index("$SettingsPy = Join-Path"):a]
        for want in ("ini, which, anuga, lisflood, threads, dams, stamp, anuga_skipped = sys.argv[1:9]", "plugins = sys.argv[9:]",
                     'anuga = "" if anuga == "-" else anuga', 'lisflood = "" if lisflood == "-" else lisflood'):
            self.assertIn(want, script)
        # the same python on both sides: what it does with the placeholder and with a python that is gone
        sh = slurp(SI, "install-all.sh")
        for text in (script, bash_func(sh, "write_settings")):
            self.assertIn('if anuga_skipped == "1" and old and not os.path.isfile(old):\n        s.setValue(key, "")', text)
            self.assertIn('else:\n    drop_stale(c + "NDBREACH_ANUGA_PYTHON")', text)
            self.assertIn('    else:\n        drop_stale("ndsuite/anuga_python")', text)

    @unittest.skipUnless(shutil.which("python3"), "no python3")
    def test_settings_script_takes_the_placeholder_and_drops_a_python_that_is_gone(self):
        """The Windows settings script itself, run by a plain python3 on the stand-in QSettings: "-" is "none", every
        other value stays in its place, and with -SkipAnuga an ANUGA python that is no longer on disk is taken out
        of the settings while one that is still there stays."""
        import sys, tempfile
        ps = slurp(SI, "install-all-windows.ps1")
        a = ps.index("@'\n", ps.index("$SettingsPy = Join-Path")) + 3
        script = ps[a:ps.index("\n'@ | Set-Content -LiteralPath $SettingsPy", a)] + "\n"
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "qgis", "PyQt"))
            for rel, text in (("qgis/__init__.py", ""), ("qgis/PyQt/__init__.py", ""), ("qgis/PyQt/QtCore.py", FAKE_QSETTINGS)):
                with open(os.path.join(t, rel), "w") as fh:
                    fh.write(text)
            with open(os.path.join(t, "s.py"), "w") as fh:
                fh.write(script)
            ini = os.path.join(t, "p", "QGIS", "QGIS3.ini")

            def run(which, anuga, lisflood, skipped):
                r = subprocess.run([sys.executable, os.path.join(t, "s.py"), ini, which, anuga, lisflood, "8", "C:\\ds\\Dams",
                                    "dam-suite install-all x", skipped, "DamSafety_Core", "DamSafety_Setup"],
                                   env=dict(os.environ, PYTHONPATH=t), capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                return dict(l.split("=", 1) for l in slurp(ini).splitlines()), r.stdout
            got, _ = run("damsafety", "-", "-", "1")
            self.assertEqual(got, {"PythonPlugins/processing": "true", "PythonPlugins/DamSafety_Core": "true",
                                   "PythonPlugins/DamSafety_Setup": "true", "Processing/Configuration/NDBREACH_THREADS": "8",
                                   "Processing/Configuration/NDBREACH_LISFLOOD_EXE": "", "ndsuite/lisflood_exe": "",
                                   "ndsuite/dams_folder": "C:\\ds\\Dams", "ndsuite/setup_version": "dam-suite install-all x"})
            here = os.path.join(t, "python.exe"); open(here, "w").close()
            gone = os.path.join(t, "gone", "python.exe")
            got, _ = run("damsafety", gone, "C:\\ds\\bin\\lisflood.exe", "0")
            self.assertEqual((got["Processing/Configuration/NDBREACH_ANUGA_PYTHON"], got["ndsuite/anuga_python"],
                              got["ndsuite/lisflood_exe"]), (gone, gone, "C:\\ds\\bin\\lisflood.exe"))
            got, out = run("damsafety", "-", "-", "0")           # no ANUGA, not skipped (a failed build): nothing is taken out
            self.assertEqual(got["ndsuite/anuga_python"], gone)
            got, out = run("damsafety", "-", "-", "1")           # skipped: the python that is gone goes
            self.assertEqual((got["Processing/Configuration/NDBREACH_ANUGA_PYTHON"], got["ndsuite/anuga_python"]), ("", ""))
            self.assertIn("took out of the settings the ANUGA python that is no longer there: " + gone, out)
            run("damsafety", here, "-", "0")
            got, out = run("damsafety", "-", "-", "1")           # skipped, but that python is still on disk: it stays
            self.assertEqual((got["Processing/Configuration/NDBREACH_ANUGA_PYTHON"], got["ndsuite/anuga_python"]), (here, here))
            self.assertNotIn("took out", out)

    def test_only_anuga_never_does_what_a_full_install_does(self):
        sh = slurp(SI, "install-all.sh")
        a = sh.index("# 2b. --only-anuga")
        mode = sh[sh.index('if [ "$ONLY_ANUGA" = 1 ]; then\n  [ -n "$ANUGA_PY" ]', a):sh.index("# 3. plugins (zips in plugins/")]
        self.assertIn("\n  exit 0\nfi\n", mode)
        for never in ("install_set", "write_settings ", "mk_launcher", "mk_qgis_process", "rm -rf", "cp -R",
                      "download-all", "dams_folder", "desk_shortcuts", "write_kit", "lisflood"):
            self.assertNotIn(never, mode)
        # it never fetches, and never installs Miniforge
        self.assertLess(sh.index('die "$MISS ANUGA package(s) are missing'), sh.index('bash "$HERE/download-all.sh"'))
        self.assertLess(sh.index('[ "$ONLY_ANUGA" = 0 ] || die "--only-anuga: no conda with mamba was found'),
                        sh.index('bash "$MFF" -b -p "$MINIFORGE_DIR"'))
        # exit 0 only when ANUGA imports and its python is in the settings: each of these stops with exit 1 (die)
        for stop in ('[ -n "$ANUGA_PY" ] || die "anuga and gmsh do not import in $ANUGA_PREFIX, so ANUGA was not added',
                     '[ "$OA_SET" -gt 0 ] || die "ANUGA is built and imports ($ANUGA_PY), but that python was written into no QGIS settings file',
                     '[ -z "$OA_FAIL" ] || die "ANUGA is built and imports ($ANUGA_PY), but that python could not be written into the QGIS settings of:'):
            self.assertIn(stop, mode)
        self.assertLess(mode.index('[ "$OA_SET" -gt 0 ] || die'), mode.index("set_launcher_var "))   # before any launcher is edited
        # before the log, with nothing written: no settings file where the options point
        gate = sh[sh.index('if [ "$ONLY_ANUGA" = 1 ]; then\n  FULL_FIRST='):sh.index('mkdir -p "$PREFIX/logs"')]
        self.assertIn('if [ ! -f "$DS_DIR/$QINI" ] && [ ! -f "$DI_DIR/$QINI" ]; then', gate)
        self.assertIn('die "--only-anuga: no QGIS settings file of that install is in $PROFILES', gate)
        # before the env is built: the settings the options point at are the ones installed.json recorded
        self.assertLess(sh.index('OA_OTHER="$(oa_same_install "$PREFIX/installed.json" 2>/dev/null)" || OA_RC=$?'),
                        sh.index('make_env ndanuga ndanuga || die "the ANUGA env could not be built (the reason is above)'))
        # the offline check asks for the ndanuga packages only: not ndbuild, not Miniforge, Ollama or the LISFLOOD-FP source
        miss = bash_func(sh, "missing_files")
        self.assertIn('if [ "$r" != ndanuga ] || [ -d "$(env_prefix ndanuga)/conda-meta" ]; then continue; fi', miss)
        self.assertIn('if [ "${ONLY_ANUGA:-0}" = 1 ]; then return 0; fi\n  while read -r pl kind path _;', miss)
        # macOS: the sandbox's "local AIs are not installed" warning is the full install's, not this mode's
        self.assertIn('[ "$ONLY_ANUGA" = 1 ] || warn "--sandbox on macOS: the local AIs (Heim, Vor) cannot be put in the sandbox yet', sh)
        # its settings writer sets the two ANUGA keys and no other
        w = bash_func(sh, "write_anuga_setting")
        self.assertEqual(re.findall(r's\.setValue\(([^,]+),', w),
                         ['"Processing/Configuration/NDBREACH_ANUGA_PYTHON"', '"ndsuite/anuga_python"'])
        self.assertIn('if which == "damsafety":\n    s.setValue("ndsuite/anuga_python", anuga)', w)

    def test_windows_only_anuga_is_an_early_exit_branch(self):
        ps = slurp(SI, "install-all-windows.ps1")
        for word in ("-QgisEnv", "-SkipAnuga", "-Check"):
            self.assertIn("throw '-OnlyAnuga cannot be combined with " + word, ps)
        gate = ps.index("if ($OnlyAnuga) {\n  $FullFirst =")
        self.assertLess(ps.index("if ($Check) {"), gate)
        self.assertLess(gate, ps.index("Start-Transcript -Path $Log"))        # before anything is written
        block = ps[gate:ps.index("New-Item -ItemType Directory -Force -Path (Join-Path $Prefix 'logs')")]
        self.assertIn("Run the full install first", block[:400])
        self.assertIn("It never installs Miniforge", block)
        # the conda that install recorded: for an install whose Miniforge was placed with DAMSUITE_MINIFORGE (the
        # installer's own advice for a user folder with a space), which a new window or the desk's button does not find
        for want in ("if (Test-Path -LiteralPath $oaRecFile) { $OaRec = [IO.File]::ReadAllText($oaRecFile) | ConvertFrom-Json }",
                     "if ($OaRec -and $OaRec.conda_exe) { $oaConda = \"$($OaRec.conda_exe)\" }",
                     "if ($oaUse) { $Conda = $oaConda }", "DAMSUITE_MINIFORGE or DAMSUITE_CONDA",
                     # no settings file where the options point, or the settings of another install: exit 1, nothing written
                     "if (-not (Test-Path -LiteralPath $OaIniDs) -and -not (Test-Path -LiteralPath $OaIniDi)) {",
                     'Die "-OnlyAnuga: no QGIS settings file of that install is in $Profiles',
                     "@($OaRec.profiles.damsafety.settings, $OaIniDs), @($OaRec.profiles.damit.settings, $OaIniDi)",
                     'if ($oaOther.Count) { Die "-OnlyAnuga: the options point at the QGIS settings'):
            self.assertIn(want, block)
        self.assertLess(block.index("$Conda = $oaConda"), block.index('if (-not $Conda) { Die "-OnlyAnuga needs the conda'))
        self.assertEqual(block.count("try {"), block.count("} catch {"))       # every read of the record is guarded
        # it asks for the ndanuga packages only
        self.assertIn("if ($OnlyAnuga) { $Roles = @('ndanuga'); if (Test-Path (Join-Path $OaBase 'envs\\ndanuga\\conda-meta')) { $Roles = @() } }", ps)
        self.assertIn("  if ($OnlyAnuga) { continue }          # -OnlyAnuga: Miniforge and Ollama are not needed to add ANUGA", ps)
        self.assertLess(ps.index('if ($OnlyAnuga) { Die "$miss ANUGA package(s) are missing'),
                        ps.index("download-all-windows.ps1') @dl"))
        self.assertLess(ps.index("if ($OnlyAnuga) { Die '-OnlyAnuga: no conda was found"), ps.index("$mfArgs = @("))
        a = ps.index("# 2b. -OnlyAnuga")
        self.assertLess(ps.index("Die 'QGIS does not import in env ndqgis"), a)
        mode = ps[ps.index("if ($OnlyAnuga) {", a):ps.index("# 3. plugins (Core first)")]
        self.assertIn("  Stop-Transcript | Out-Null\n  exit 0\n}\n", mode)
        for want in ('s.setValue("Processing/Configuration/NDBREACH_ANUGA_PYTHON", anuga)',
                     'if which == "damsafety":\n    s.setValue("ndsuite/anuga_python", anuga)',
                     "if (Set-CmdVar $oaCmd.FullName 'NDBREACH_ANUGA_PYTHON' \"$AnugaPy\") { Ok $oaCmd.FullName }",
                     "try { Set-InstalledAnuga (Join-Path $Prefix 'INSTALLED.txt') \"$AnugaPy\" }",
                     "try { Set-JsonAnuga $oaJson \"$AnugaPy\"; Ok $oaJson }",
                     # exit 0 only when ANUGA imports and its python is in the settings
                     'if ($OaNoImport) { Die "anuga and gmsh do not import in $oaEnv, so ANUGA was not added',
                     'Die "ANUGA was not added: the ndanuga env could not be built in $oaEnv',
                     'if ($oaSet -eq 0) { Die "ANUGA is built and imports ($AnugaPy), but that python was written into no QGIS settings file',
                     'if ($oaFail.Count) { Die "ANUGA is built and imports ($AnugaPy), but that python could not be written'):
            self.assertIn(want, mode)
        self.assertLess(mode.index("if ($oaSet -eq 0) { Die"), mode.index("Set-CmdVar $oaCmd.FullName"))
        self.assertEqual(len(re.findall(r"s\.setValue\(", mode)), 2)
        # the in-place edits are functions (a test can run them where pwsh is installed), and write through a new file
        for name, wants in (("Put-File", ("$old = [IO.File]::ReadAllBytes($file)", "try { [IO.File]::Copy($new, $file, $true) }",
                                          "catch { [IO.File]::WriteAllBytes($file, $old); throw }")),
                            ("Set-CmdVar", ("-match ('^\\s*set \"' + [regex]::Escape($name) + '=')", '"set `"$name=$value`""',
                                            "if (-not $hit) { return $false }", "[IO.File]::WriteAllLines($new, $lines); Put-File $new $file")),
                            ("Set-InstalledAnuga", ("IndexOf(' | ANUGA python ')", "$rec | Set-Content -LiteralPath $new; Put-File $new $file")),
                            ("Set-JsonAnuga", ("ConvertFrom-Json", "$obj.anuga_skipped = $false",
                                               "(New-Object System.Text.UTF8Encoding($false))); Put-File $new $file }"))):
            fn = ps_func(ps, name)
            for want in wants:
                self.assertIn(want, fn, name)
            self.assertNotIn("-replace", fn, name)
        for never in ("Install-Set", "Write-Settings $", "Make-Launcher", "Make-PackBuilder", "Make-DeskShortcut",
                      "download-all", "dams_folder", "Remove-Item -Recurse", "Expand-Archive", "Copy-Item", "-replace"):
            self.assertNotIn(never, mode)

    @unittest.skipUnless(shutil.which("pwsh"), "no pwsh")
    def test_windows_in_place_edits_run(self):
        """Put-File, Set-CmdVar, Set-InstalledAnuga and Set-JsonAnuga of install-all-windows.ps1, run where pwsh is
        installed (up to 2026-12-01 this logic was inline, so nothing could run it): only the one launcher line, the
        ANUGA part of the record and the two ANUGA keys change, a file without the line is not written, the new
        file beside each is gone afterwards, and a copy that fails leaves the file as it was. The new path has a $
        and an &: it is never used as a regex replacement."""
        import json, tempfile
        ps = slurp(SI, "install-all-windows.ps1")
        funcs = "\n".join(ps_func(ps, n) for n in ("Put-File", "Set-CmdVar", "Set-InstalledAnuga", "Set-JsonAnuga"))
        new = "C:\\Users\\a b\\envs\\nd$anuga&1\\python.exe"
        rec = {"schema": 1, "stamp": "dam-suite install-all test", "installed_at": "2026-12-01T10:00:00.0000000+00:00",
               "prefix": "C:\\Users\\a b\\dam-suite", "anuga_python": "", "anuga_skipped": True, "lisflood_skipped": False,
               "profiles": {"damit": {"name": "damit", "installed": True, "qgis_launcher": ""}},
               "shortcuts": ["C:\\Users\\a b\\Desktop\\DamIT Desk.lnk"], "none": [], "sandbox": ""}
        launcher = ["@echo off", "set NDBREACH_ANUGA_MESHER=gmsh", 'set "NDBREACH_ANUGA_PYTHON="',
                    'set "NDBREACH_LISFLOOD=C:\\x\\lisflood.exe"', 'start "" qgis.exe --profile damit %*']
        record = ["Installed by x", "  platform win-64 | QGIS 3.34.4 | ANUGA python none (skipped) | LISFLOOD-FP not installed",
                  "  DamIT     -> profile damit"]
        with tempfile.TemporaryDirectory() as t:
            f, other, inst, kept = (os.path.join(t, n) for n in ("open-damit-qgis.cmd", "other.cmd", "INSTALLED.txt", "kept.cmd"))
            ij = os.path.join(t, "installed.json")
            with open(ij, "w", encoding="utf-8") as fh:
                json.dump(rec, fh, indent=2)
            for path, lines in ((f, launcher), (other, launcher[:2] + launcher[3:]), (inst, record), (kept, launcher)):
                with open(path, "w", newline="") as fh:
                    fh.write("\n".join(lines) + "\n")
            before = slurp(other)
            script = "\n".join([
                "$ErrorActionPreference = 'Stop'", funcs,
                "$a = Set-CmdVar '%s' 'NDBREACH_ANUGA_PYTHON' '%s'" % (f, new),
                "$b = Set-CmdVar '%s' 'NDBREACH_ANUGA_PYTHON' '%s'" % (other, new),
                "Set-InstalledAnuga '%s' '%s'" % (inst, new),
                "Set-JsonAnuga '%s' '%s'" % (ij, new),
                # a copy that cannot be made (the new file is not there): it throws, and the file is as it was
                "$c = 'no error'",
                "try { Put-File '%s' '%s' } catch { $c = 'threw' }" % (os.path.join(t, "not-there.new"), kept),
                'Write-Output "$a $b $c"'])
            r = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(r.stdout.strip(), "True False threw")
            self.assertEqual(slurp(f).splitlines(), launcher[:2] + ['set "NDBREACH_ANUGA_PYTHON=%s"' % new] + launcher[3:])
            self.assertEqual(slurp(other), before)
            self.assertEqual(slurp(kept).splitlines(), launcher)
            self.assertEqual(slurp(inst).splitlines(), [record[0], record[1].replace("none (skipped)", new), record[2]])
            # installed.json: the two ANUGA keys, every other key, its type and the order as they were; no BOM
            with open(ij, "rb") as fh:
                raw = fh.read()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "a BOM")
            rec2 = json.loads(raw.decode("utf-8"))
            self.assertEqual(list(rec2), list(rec))
            for key in rec:
                if key != "installed_at":       # pwsh 7 reads it as a date; the same moment is written back
                    self.assertEqual(rec2[key], dict(rec, anuga_python=new, anuga_skipped=False)[key], key)
            m = re.match(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:\d\d)?$", rec2["installed_at"])
            self.assertTrue(m, rec2["installed_at"])
            if m.group(2):
                import datetime
                self.assertEqual(datetime.datetime.fromisoformat(m.group(1) + m.group(2).replace("Z", "+00:00")),
                                 datetime.datetime.fromisoformat("2026-12-01T10:00:00+00:00"))
            self.assertEqual(sorted(os.listdir(t)), ["INSTALLED.txt", "installed.json", "kept.cmd", "open-damit-qgis.cmd", "other.cmd"])

    def test_launcher_value_is_replaced_in_place(self):
        """The launchers were written with printf %q: a path with a space is one word with the space escaped, an
        empty value is ''. Only that word is replaced; the rest of the line, the file's mode and a symlink stay.
        The new path may hold & | and backslashes, so it must never be put into a sed expression."""
        import tempfile
        sh = slurp(SI, "install-all.sh")
        func = bash_func(sh, "put_text") + "\n" + bash_func(sh, "set_launcher_var")
        new = "/opt/my conda/envs/ndanuga/bin/an&uga|x\\y"
        quoted = subprocess.run(["bash", "-c", 'printf %q "$1"', "x", new], capture_output=True, text=True).stdout
        head = "#!/bin/bash\n# NDBREACH_ANUGA_PYTHON=/in/a/comment stays\nexport XNDBREACH_ANUGA_PYTHON=/not/this/one\n"
        tail = '\necho "started $*" >/dev/null\n'
        lines = {"plain": ("/a/b/python", "/x/bin/lisflood"), "escaped": ("/a/my\\ dir/python", "/x/my\\ bin/lisflood"),
                 "empty": ("''", "''")}

        def edit(path, value):
            return subprocess.run(["bash", "-c", "set -eo pipefail\n" + func +
                                   '\nset_launcher_var "$1" NDBREACH_ANUGA_PYTHON "$2"', "x", path, value],
                                  capture_output=True, text=True)
        with tempfile.TemporaryDirectory() as t:
            for name, (old, lf) in lines.items():
                f = os.path.join(t, name + ".sh")
                line = "export NDBREACH_ANUGA_MESHER=gmsh NDBREACH_ANUGA_PYTHON=%s NDBREACH_LISFLOOD=%s"
                with open(f, "w") as fh:
                    fh.write(head + line % (old, lf) + tail)
                os.chmod(f, 0o750)
                r = edit(f, new)
                self.assertEqual(r.returncode, 0, name + r.stderr)
                self.assertEqual(slurp(f), head + line % (quoted, lf) + tail, name)
                self.assertEqual(os.stat(f).st_mode & 0o777, 0o750, name)
                got = subprocess.run(["bash", "-c", '. "$1"; printf "%s\\n%s" "$NDBREACH_ANUGA_PYTHON" "$NDBREACH_LISFLOOD"',
                                      "x", f], capture_output=True, text=True).stdout.split("\n")
                self.assertEqual(got[0], new, name)                      # bash reads the new path back whole
                self.assertEqual(got[1], {"empty": ""}.get(name, lf.replace("\\ ", " ")), name)
            # a file that has no such variable is left exactly as it is
            f = os.path.join(t, "none.sh")
            with open(f, "w") as fh:
                fh.write(head + "export NDBREACH_LISFLOOD=/x/bin/lisflood" + tail)
            before = os.stat(f).st_mtime_ns
            self.assertEqual(edit(f, new).returncode, 1)
            self.assertEqual(slurp(f), head + "export NDBREACH_LISFLOOD=/x/bin/lisflood" + tail)
            self.assertEqual(os.stat(f).st_mtime_ns, before)
            self.assertEqual(edit(os.path.join(t, "not-there.sh"), new).returncode, 1)
            # a symlinked launcher stays a symlink, and the file it points at gets the value (here: back to empty)
            link = os.path.join(t, "link.sh")
            os.symlink(os.path.join(t, "plain.sh"), link)
            self.assertEqual(edit(link, "").returncode, 0)
            self.assertTrue(os.path.islink(link))
            self.assertIn(" NDBREACH_ANUGA_PYTHON='' NDBREACH_LISFLOOD=/x/bin/lisflood\n", slurp(t, "plain.sh"))
            self.assertEqual(sorted(os.listdir(t)), ["empty.sh", "escaped.sh", "link.sh", "none.sh", "plain.sh"])   # no file left beside them

    def test_a_write_that_fails_leaves_the_launcher_as_it_was(self):
        """Up to 2026-12-01 the launcher and INSTALLED.txt were written back through a truncating redirect: with a
        full disk (likely right after a 1.7 GB env was built) the file was emptied, and the warning said it "was
        not changed". An emptied open-*-qgis.sh can only be brought back by a full install, which this mode
        promises not to need. A file-size limit of 0 stands in for the full disk."""
        import tempfile
        sh = slurp(SI, "install-all.sh")
        funcs = "\n".join(bash_func(sh, n) for n in ("put_text", "set_launcher_var", "set_installed_anuga"))
        launcher = ("#!/bin/bash\nexport NDBREACH_ANUGA_MESHER=gmsh NDBREACH_ANUGA_PYTHON='' NDBREACH_LISFLOOD=/x/bin/lisflood\n"
                    'exec /q/bin/qgis --profile damit "$@"')            # no newline at the end: byte for byte means this too
        record = "Installed by x\n  platform linux-64 | QGIS 3.34.4 | ANUGA python none (skipped) | LISFLOOD-FP not installed\n"
        code = ("set -eo pipefail\n" + funcs + "\ntrap '' XFSZ; ulimit -f 0\n"
                'if set_launcher_var "$1" NDBREACH_ANUGA_PYTHON /new/python; then echo changed; else echo "launcher $?"; fi\n'
                'if set_installed_anuga "$2" /new/python; then echo changed; else echo "record $?"; fi\n')
        with tempfile.TemporaryDirectory() as t:
            f, g = os.path.join(t, "open-damit-qgis.sh"), os.path.join(t, "INSTALLED.txt")
            for path, text in ((f, launcher), (g, record)):
                with open(path, "w") as fh:
                    fh.write(text)
            os.chmod(f, 0o750)
            r = subprocess.run(["bash", "-c", code, "x", f, g], capture_output=True, text=True)
            self.assertEqual(r.stdout.split("\n"), ["launcher 1", "record 1", ""], r.stderr)   # 1: not changed (2: damaged)
            self.assertEqual((slurp(f), slurp(g)), (launcher, record))
            self.assertEqual(os.stat(f).st_mode & 0o777, 0o750)
            self.assertEqual(sorted(os.listdir(t)), ["INSTALLED.txt", "open-damit-qgis.sh"])     # the new file beside it is gone
            # without the limit the same two calls do change them
            r = subprocess.run(["bash", "-c", code.replace("trap '' XFSZ; ulimit -f 0\n", ""), "x", f, g], capture_output=True, text=True)
            self.assertEqual(r.stdout.split("\n"), ["changed", "changed", ""], r.stderr)
            self.assertIn("NDBREACH_ANUGA_PYTHON=/new/python NDBREACH_LISFLOOD=/x/bin/lisflood\n", slurp(f))
            self.assertIn("| ANUGA python /new/python | LISFLOOD-FP not installed\n", slurp(g))
        # the caller says what is true in both cases
        self.assertIn('else warn "$OA was not changed (it sets no NDBREACH_ANUGA_PYTHON, or it cannot be written)"; fi', sh)
        self.assertIn('if [ $? = 2 ]; then warn "$OA could not be written and its old text could not be put back', sh)
        self.assertNotIn('printf \'%s\' "$out" > "$f"', sh)             # the truncating write is gone

    def test_json_str_reads_a_plain_value_and_nothing_else(self):
        """The shell's own read of installed.json, used before any python is known (--only-anuga looks for the conda
        the install recorded). A value with a JSON escape is not undone by the shell: it gives nothing, and the
        caller goes on as if the key were not there."""
        import json, tempfile
        func = bash_func(slurp(SI, "install-all.sh"), "json_str")
        rec = {"schema": 1, "stamp": 'a "b"', "conda_exe": "/opt/my conda/bin/conda", "back": "C:\\x", "uni": "/home/jos\u00e9/c",
               "profiles": {"damit": {"name": "damit", "conda_exe": "/nested"}}, "sandbox": "/the/last one"}
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "installed.json")
            with open(f, "w", encoding="utf-8") as fh:
                json.dump(rec, fh, indent=2)
                fh.write("\n")
            code = ("set -eo pipefail\n" + func + '\nfor k in conda_exe sandbox stamp back uni schema name nope; do '
                    'printf "%s=[%s]\\n" "$k" "$(json_str "$1" "$k")"; done; printf "nofile=[%s]\\n" "$(json_str "$1.no" conda_exe)"')
            r = subprocess.run(["bash", "-c", code, "x", f], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.splitlines(), ["conda_exe=[/opt/my conda/bin/conda]", "sandbox=[/the/last one]", "stamp=[]", "back=[]",
                                                     "uni=[]", "schema=[]", "name=[]", "nope=[]", "nofile=[]"])

    def test_installed_txt_keeps_everything_but_the_anuga_part(self):
        import tempfile
        sh = slurp(SI, "install-all.sh")
        func = bash_func(sh, "put_text") + "\n" + bash_func(sh, "set_installed_anuga")
        text = ("Installed by x on a day\n  platform linux-64 | QGIS 3.34.4 | numpy 1.26.4 | ANUGA python none (skipped)"
                " | LISFLOOD-FP not installed\n  DamIT     -> profile damit\n")
        with tempfile.TemporaryDirectory() as t:
            f = os.path.join(t, "INSTALLED.txt")
            with open(f, "w") as fh:
                fh.write(text)
            subprocess.run(["bash", "-c", func + '\nset_installed_anuga "$1" "$2"', "x", f, "/a b/envs/nd&anuga/bin/python"],
                           check=True)
            self.assertEqual(slurp(f), text.replace("none (skipped)", "/a b/envs/nd&anuga/bin/python"))

    def test_only_anuga_option_errors(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            home = os.path.join(t, "home"); os.makedirs(home)
            prefix = os.path.join(t, "suite")
            for extra, word in ((["--qgis-env", t], "--qgis-env"), (["--skip-anuga"], "--skip-anuga"), (["--check"], "--check")):
                for args in (["--only-anuga", "--prefix", prefix] + extra, extra + ["--prefix", prefix, "--only-anuga"]):
                    r = self.run_installer(*args, home=home)
                    self.assertEqual(r.returncode, 2, args)
                    self.assertEqual(r.stdout, "", args)
                    self.assertEqual(len(r.stderr.strip().splitlines()), 1, r.stderr)     # a one-line reason
                    self.assertIn("--only-anuga cannot be combined with " + word, r.stderr)
            self.assertEqual(os.listdir(home), [])
            self.assertFalse(os.path.exists(prefix))

    def test_only_anuga_without_conda_says_to_run_the_full_install_first(self):
        """No conda: it stops before anything is written (not even the log folder) and never installs Miniforge."""
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            home = os.path.join(t, "home"); os.makedirs(home)
            prefix = os.path.join(t, "suite"); os.makedirs(prefix)
            for place in (["--prefix", prefix], ["--sandbox", os.path.join(t, "sb")], ["--root", os.path.join(t, "root")]):
                r = self.run_installer("--only-anuga", *place, home=home)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("--only-anuga needs the conda (Miniforge) of the install", r.stderr)
                self.assertIn("none was found", r.stderr)
                self.assertIn("It never installs Miniforge.", r.stderr)
                self.assertIn("Run the full install first", r.stderr)
                self.assertEqual(r.stdout, "", place)
            self.assertEqual(os.listdir(prefix), [])
            self.assertEqual(os.listdir(home), [])
            self.assertEqual(sorted(os.listdir(t)), ["home", "suite"])
            # a conda, but no install in that folder, or an install whose QGIS env is not this conda's ndqgis
            conda = fake_conda(os.path.join(t, "conda"), ndqgis=False)
            r = self.run_installer("--only-anuga", "--prefix", prefix, home=home, DAMSUITE_CONDA=conda)
            self.assertEqual(r.returncode, 1)
            self.assertIn("there is no dam suite install in " + prefix, r.stderr)
            self.assertIn("Run the full install first", r.stderr)
            open(os.path.join(prefix, "INSTALLED.txt"), "w").close()
            r = self.run_installer("--only-anuga", "--prefix", prefix, home=home, DAMSUITE_CONDA=conda)
            self.assertEqual(r.returncode, 1)
            self.assertIn("the QGIS env of that install is not at " + os.path.join(t, "conda", "envs", "ndqgis"), r.stderr)
            self.assertIn("--anuga-env", r.stderr)
            self.assertEqual(os.listdir(prefix), ["INSTALLED.txt"])
            self.assertEqual(os.listdir(home), [])
            # no conda found, but the install recorded one that is not there any more: still the same clear stop
            with open(os.path.join(prefix, "installed.json"), "w") as fh:
                fh.write('{\n  "schema": 1,\n  "conda_exe": "%s"\n}\n' % os.path.join(t, "gone", "bin", "conda"))
            r = self.run_installer("--only-anuga", "--prefix", prefix, home=home)
            self.assertEqual(r.returncode, 1)
            self.assertIn("none was found", r.stderr)
            self.assertIn("DAMSUITE_MINIFORGE or DAMSUITE_CONDA", r.stderr)
            os.remove(os.path.join(prefix, "installed.json"))

    def test_only_anuga_with_no_settings_file_stops_before_anything_is_written(self):
        """--only-anuga with a forgotten --qgis-profiles-path (or --root, or a profile name) found no QGIS settings
        file, wrote the ANUGA python into the launchers and the record only, and still ended "ANUGA is installed"
        with exit 0, although the Runners read it from the settings. It now stops first: exit 1, nothing written."""
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            home = os.path.join(t, "home"); os.makedirs(home)
            prefix = os.path.join(t, "suite"); os.makedirs(prefix)
            conda = fake_conda(os.path.join(t, "conda"))
            with open(os.path.join(prefix, "INSTALLED.txt"), "w") as fh:
                fh.write("  platform linux-64 | QGIS 3.34 | ANUGA python none (skipped) | LISFLOOD-FP not installed\n")
            launcher = "export NDBREACH_ANUGA_MESHER=gmsh NDBREACH_ANUGA_PYTHON='' NDBREACH_LISFLOOD=''\n"
            with open(os.path.join(prefix, "open-damit-qgis.sh"), "w") as fh:
                fh.write(launcher)
            real = os.path.join(t, "q", "profiles")
            with open(os.path.join(prefix, "installed.json"), "w") as fh:
                fh.write('{\n  "schema": 1,\n  "qgis_profiles": "%s",\n  "sandbox": ""\n}\n' % real)
            before = tree(prefix, skip=())
            for place in ([], ["--qgis-profiles-path", os.path.join(t, "elsewhere")], ["--damit-profile", "other"]):
                r = self.run_installer("--only-anuga", "--prefix", prefix, *place, home=home, DAMSUITE_CONDA=conda)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertEqual(r.stdout, "", place)                       # not even the log line
                self.assertIn("--only-anuga: no QGIS settings file of that install is in ", r.stderr)
                self.assertIn("Nothing was changed.", r.stderr)
                self.assertIn("installed.json says that install's profiles are in " + real + ".", r.stderr)
                self.assertIn("Give the same --qgis-profiles-path / --root / --sandbox and profile-name options as the install.", r.stderr)
                self.assertNotIn("ANUGA is installed", r.stdout + r.stderr)
            self.assertIn("(looked for damsafety/", r.stderr)
            self.assertIn(" and other/", r.stderr)
            self.assertEqual(tree(prefix, skip=()), before)                 # no logs folder, no launcher edit, no record edit
            self.assertEqual(os.listdir(home), [])
            self.assertFalse(os.path.exists(os.path.join(t, "conda", "create.calls")), "no env may be built")


@unittest.skipUnless(shutil.which("bash") and shutil.which("unzip") and this_platform(), "needs bash, unzip, Linux x86_64 or macOS")
class TestInstallThenOnlyAnuga(unittest.TestCase):
    """The whole of install-all.sh on stand-ins (see FAKE_MAMBA): a --sandbox install with --skip-anuga from a fake
    damit checkout, then --only-anuga on it. Checked on the first: installed.json, kit/, the DamIT Desk shortcuts,
    INSTALLED.txt, and that nothing is written outside the sandbox. On the second: the missing packages are named
    and nothing is fetched; with the packages there, only the ANUGA values change."""

    KEYS = {"schema", "stamp", "installed_at", "platform", "prefix", "package_dir", "kit_dir", "conda_exe", "mamba",
            "qgis_env", "anuga_python", "anuga_skipped", "lisflood_exe", "lisflood_platform", "lisflood_skipped",
            "lisflood_why", "qgis_profiles", "profiles", "desk", "sandbox"}

    def make_world(self, t):
        import hashlib, zipfile
        repo, _env, home = TestCheckoutInstall.make_tree(None, t)
        pkg = os.path.join(repo, "suite_install")
        with open(os.path.join(pkg, "VERSION"), "w") as fh:
            fh.write("2026-12-01 (stand-in)\n")
        # two ANUGA "packages" (noarch, so the same lock serves every platform); their files are added later
        self.pkgs = {"anuga-4.1.0-standin_0.conda": b"anuga stand-in", "gmsh-4.15.0-standin_0.conda": b"gmsh stand-in"}
        for p in PLATFORMS:
            os.makedirs(os.path.join(pkg, "locks", p))
            open(os.path.join(pkg, "locks", p, "ndqgis.lock"), "w").close()
            with open(os.path.join(pkg, "locks", p, "ndanuga.lock"), "w") as fh:
                for name, data in sorted(self.pkgs.items()):
                    fh.write("https://conda.anaconda.org/conda-forge/noarch/%s %s %s\n"
                             % (name, hashlib.sha256(data).hexdigest(), hashlib.md5(data).hexdigest()))
        open(os.path.join(pkg, "locks", "extra.lock"), "w").close()
        # the nine DamSafety zips, as a package made by tools/make_package.sh has them (a checkout has none)
        os.makedirs(os.path.join(pkg, "plugins", "damsafety"))
        for name in DS_NAMES.split():
            with zipfile.ZipFile(os.path.join(pkg, "plugins", "damsafety", name + "_1_0_0.zip"), "w") as z:
                z.writestr(name + "/metadata.txt", "[general]\nversion=1.0.0\n")
        # no damit_desk/share: make_package.sh does not ship the desk's icons, so a real package has none either
        for rel, text in (("damit_desk/app/desktop/run.py", "print('desk')\n"), ("damit_desk/damit_catalog/handoff.py", "# rule\n"),
                          ("lisflood/linux-x64/lisflood", "shipped stand-in\n"), ("lisflood/LICENSE", "GPL-3\n"),
                          ("offline/conda/README.txt", "the conda packages go here\n"),
                          ("download-all.sh", 'echo called > "$(dirname "$0")/DOWNLOAD-ALL-WAS-CALLED"\n')):
            os.makedirs(os.path.dirname(os.path.join(pkg, rel)), exist_ok=True)
            with open(os.path.join(pkg, rel), "w") as fh:
                fh.write(text)
        self.base = os.path.join(t, "my conda")           # a space: the ANUGA python is then an escaped word
        self.conda = fake_conda(self.base)
        return pkg, home

    def run_it(self, pkg, home, *args, **more):
        """install-all.sh with a clean environment. conda=None: no DAMSUITE_CONDA (a new terminal)."""
        env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C", "FAKE_PLUGINS": DAMIT_NAMES,
               "DAMSUITE_ALLOW_ROOT": "1", "DAMSUITE_CONDA": self.conda}
        if "conda" in more and more.pop("conda") is None:
            del env["DAMSUITE_CONDA"]
        env.update(more)
        return subprocess.run(["bash", os.path.join(pkg, "install-all.sh"), *args],
                              env=env, capture_output=True, text=True, timeout=300)

    def add_packages(self, pkg):
        """The two ANUGA package files, where the lock says they are."""
        for name, data in self.pkgs.items():
            f = os.path.join(pkg, "offline", "conda", this_platform(), "noarch", name)
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "wb") as fh:
                fh.write(data)

    def broken_env(self):
        """An ndanuga env that is there but has no anuga in it (a build that was stopped). Returns its folder."""
        import sys
        env = os.path.join(self.base, "envs", "ndanuga")
        os.makedirs(os.path.join(env, "conda-meta")); os.makedirs(os.path.join(env, "bin"))
        with open(os.path.join(env, "bin", "python"), "w") as fh:
            fh.write('#!/bin/bash\nexec "%s" "$@"\n' % sys.executable)
        os.chmod(os.path.join(env, "bin", "python"), 0o755)
        return env

    def hint(self, out):
        """The options of the "add it later" call the install printed, as a shell would read them."""
        import shlex
        lines = [l for l in out.splitlines() if l.startswith("  ANUGA was skipped. To add it later, with nothing else changed:  ")]
        self.assertEqual(len(lines), 1, out[-3000:])
        return shlex.split(lines[0].split(":  bash install-all.sh ", 1)[1])

    def desk_line(self, out):
        lines = [l for l in out.splitlines() if l.startswith("  DamIT Desk: ")]
        self.assertEqual(len(lines), 1, out[-3000:])
        return lines[0]

    def record(self, prefix):
        import json
        with open(os.path.join(prefix, "installed.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def test_sandbox_install_with_skip_anuga_then_only_anuga(self):
        import datetime, tempfile
        P = this_platform()
        mac = P.startswith("osx")
        with tempfile.TemporaryDirectory() as t:
            t = os.path.realpath(t)
            pkg, home = self.make_world(t)
            sbx = os.path.join(t, "my sb")
            profiles = os.path.join(sbx, "qgis_profile", "profiles")
            ini = os.path.join(profiles, "damit", "qgis.org" if mac else "QGIS", "QGIS3.ini")
            ds_ini = os.path.join(profiles, "damsafety", "qgis.org" if mac else "QGIS", "QGIS3.ini")
            # both plugin sets, as a real install has them: the DamSafety half must be written too
            r = self.run_it(pkg, home, "--sandbox", sbx, "--skip-anuga", "--no-ai", "--skip-lisflood", "--offline")
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            self.assertIn("ANUGA skipped (--skip-anuga): the ANUGA tier is off", out)
            self.assertNotIn("no ANUGA tier", out)
            self.assertIn("Done: all checks passed.", out)          # a skipped ANUGA is not a failed check
            self.assertNotIn("not written (", out)
            # the call it prints finds this install again: every option that places it is in it
            self.assertEqual(self.hint(out), ["--sandbox", sbx, "--only-anuga"])
            self.assertFalse(os.path.exists(os.path.join(self.base, "create.calls")), "no env may be built")
            # nothing outside the sandbox: not the home folder, not ~/.local/share/applications or ~/Applications
            self.assertEqual(os.listdir(home), [])
            self.assertEqual(sorted(os.listdir(t)), ["home", "my conda", "my sb", "qgisenv", "repo"])

            inst = slurp(sbx, "INSTALLED.txt")
            self.assertIn("| ANUGA python none (skipped) | LISFLOOD-FP not installed (skipped)\n", inst)
            self.assertIn("  Without LISFLOOD-FP: a DamSafety Runner run whose flood model is LISFLOOD-FP (the default) stops", inst)
            self.assertIn("  installed.json (for DamIT Desk and other tools): " + os.path.join(sbx, "installed.json"), inst)

            rec = self.record(sbx)
            self.assertLessEqual(self.KEYS, set(rec))
            self.assertEqual(rec["schema"], 1)
            self.assertEqual(rec["stamp"], "dam-suite install-all 2026-12-01 (stand-in)")
            datetime.datetime.fromisoformat(rec["installed_at"])
            want = {"platform": P, "prefix": sbx, "package_dir": pkg, "kit_dir": os.path.join(sbx, "kit"),
                    "conda_exe": self.conda, "mamba": os.path.join(self.base, "bin", "mamba"),
                    "qgis_env": os.path.join(self.base, "envs", "ndqgis"), "anuga_python": "", "anuga_skipped": True,
                    "lisflood_exe": "", "lisflood_skipped": True, "lisflood_why": "", "sandbox": sbx,
                    "lisflood_platform": "" if mac else "linux-x64",      # the folder of the shipped binary in the kit
                    "qgis_profiles": profiles,
                    "desk": {"dir": os.path.join(sbx, "damit_desk"), "launcher_us": os.path.join(sbx, "open-damit-desk.sh"),
                             "launcher_nd": os.path.join(sbx, "open-damit-desk-nd.sh")}}
            for key, value in want.items():
                self.assertEqual(rec[key], value, key)
            self.assertEqual(rec["profiles"], {
                "damsafety": {"name": "damsafety", "dir": os.path.join(profiles, "damsafety"), "installed": True, "settings": ds_ini,
                              "qgis_launcher": os.path.join(sbx, "open-damsafety-qgis.sh"),
                              "qgis_process": os.path.join(sbx, "qgis-process-damsafety.sh")},
                "damit": {"name": "damit", "dir": os.path.join(profiles, "damit"), "installed": True, "settings": ini,
                          "qgis_launcher": os.path.join(sbx, "open-damit-qgis.sh"),
                          "qgis_process": os.path.join(sbx, "qgis-process-damit.sh")}})
            for path in [rec["package_dir"], rec["kit_dir"], rec["qgis_env"], rec["desk"]["launcher_nd"], ini, ds_ini,
                         rec["profiles"]["damsafety"]["qgis_process"], rec["profiles"]["damit"]["qgis_process"]]:
                self.assertTrue(os.path.isabs(path) and os.path.exists(path), path)

            kit = os.path.join(sbx, "kit")
            for rel in ["README.txt", "VERSION", "locks/extra.lock"] + ["locks/%s/ndanuga.lock" % p for p in PLATFORMS]:
                self.assertTrue(os.path.isfile(os.path.join(kit, rel)), rel)
            self.assertEqual(os.path.isfile(os.path.join(kit, "lisflood", "linux-x64", "lisflood")), P == "linux-64")
            self.assertFalse(os.path.exists(os.path.join(kit, "offline")), "the conda packages are not copied")
            readme = slurp(kit, "README.txt")
            self.assertLessEqual(len(readme.splitlines()), 4)
            self.assertIn("Adding ANUGA still needs the package folder", readme)   # the kit alone does not add an engine

            if mac:
                made = [os.path.join(sbx, n + ".app") for n in ("DamIT Desk", "DamIT Desk (North Dakota)")]
                self.assertTrue(os.access(os.path.join(made[1], "Contents", "MacOS", "damit-desk-nd"), os.X_OK))
            else:
                made = [os.path.join(sbx, n + ".desktop") for n in ("damit-desk", "damit-desk-nd")]
                entry = slurp(made[1])
                self.assertIn("Name=DamIT Desk (North Dakota)\n", entry)
                self.assertIn('Exec="%s"\n' % os.path.join(sbx, "open-damit-desk-nd.sh"), entry)
                self.assertIn("Icon=damit-desk\n", entry)       # a package has no damit_desk/share: the icon by its name
            self.assertEqual(rec["shortcuts"], made)
            for m in made:
                self.assertIn("  DamIT Desk shortcut           " + m + "\n", inst)
            self.assertTrue(self.desk_line(out).endswith("are in " + sbx + ("" if mac else " (none was put in the application menu)")))
            r = self.run_it(pkg, home, "--sandbox", sbx, "--check")
            self.assertIn("  installed.json: " + os.path.join(sbx, "installed.json") + "\n", r.stdout)

            # --only-anuga, the packages not there yet: they are named, nothing is fetched, nothing changes. The
            # other locks name files that are not there either (the compiler packages, Miniforge): none is asked for.
            with open(os.path.join(pkg, "locks", P, "ndbuild.lock"), "w") as fh:
                fh.write("https://conda.anaconda.org/conda-forge/%s/gcc-13-standin_0.conda %s %s\n" % (P, "0" * 64, "0" * 32))
            with open(os.path.join(pkg, "locks", "extra.lock"), "w") as fh:
                fh.write("%s miniforge offline/miniforge/Miniforge3-standin.sh x %s\n" % (P, "0" * 64))
            before = tree(sbx)
            r = self.run_it(pkg, home, "--sandbox", sbx, "--only-anuga")
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 1, out[-3000:])
            self.assertIn("Missing (2):", out)
            for name in self.pkgs:
                self.assertIn("  offline/conda/%s/noarch/%s\n" % (P, name), out)
            self.assertNotIn("gcc-13-standin", out)
            self.assertNotIn("Miniforge3-standin", out)
            self.assertIn("2 ANUGA package(s) are missing from offline/conda/" + P, out)
            self.assertIn("bash download-all.sh --platform %s --no-models --no-library " % P, out)   # not the 25 GB of models
            self.assertIn("Nothing was changed.", out)
            self.assertFalse(os.path.exists(os.path.join(pkg, "DOWNLOAD-ALL-WAS-CALLED")))
            self.assertFalse(os.path.exists(os.path.join(self.base, "create.calls")))
            self.assertEqual(tree(sbx), before)

            # an ndanuga env that is there and does not import: exit 1 (never "ANUGA is installed"), nothing changes
            anuga_env = self.broken_env()
            py = os.path.join(anuga_env, "bin", "python")
            r = self.run_it(pkg, home, "--sandbox", sbx, "--only-anuga")
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 1, out[-3000:])
            self.assertIn("anuga and gmsh do not import in " + anuga_env + ", so ANUGA was not added and nothing else was changed.", out)
            self.assertNotIn("ANUGA is installed", out)
            self.assertEqual(tree(sbx), before)
            shutil.rmtree(anuga_env)

            # the packages are there, but no QGIS settings file can be written: the env is built and imports, and
            # still it is exit 1, with the launchers and the record as they were (the Runners read the settings)
            self.add_packages(pkg)
            r = self.run_it(pkg, home, "--sandbox", sbx, "--only-anuga", FAKE_QSETTINGS_FAIL="1")
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 1, out[-3000:])
            self.assertIn("ANUGA is built and imports (%s), but that python was written into no QGIS settings file in %s " % (py, profiles), out)
            self.assertIn("The launchers and the record were not changed.", out)
            self.assertNotIn("ANUGA is installed", out)
            self.assertEqual(tree(sbx), before)
            self.assertEqual(slurp(self.base, "create.calls").splitlines(), [anuga_env])
            spec = slurp(self.base, "last.spec").splitlines()
            self.assertEqual(spec[0], "@EXPLICIT")
            self.assertEqual(len(spec), 3)

            # the settings can be written: only the ANUGA values change, in both profiles; the env is not built again
            ini_before = {f: slurp(f).splitlines() for f in (ini, ds_ini)}
            plugins_mtime = os.stat(os.path.join(profiles, "damit", "python", "plugins", "damit_core")).st_mtime_ns
            r = self.run_it(pkg, home, "--sandbox", sbx, "--only-anuga")
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            self.assertIn("ANUGA is installed: " + py, out)
            self.assertIn("ANUGA 4.1.0 | gmsh 4.15.0", out)
            self.assertNotIn("DamIT plugins ->", out)
            self.assertNotIn("DamSafety plugins ->", out)
            self.assertEqual(slurp(self.base, "create.calls").splitlines(), [anuga_env])
            self.assertFalse(os.path.exists(os.path.join(pkg, "DOWNLOAD-ALL-WAS-CALLED")))
            after = tree(sbx)
            changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
            launchers = ["open-damit-qgis.sh", "qgis-process-damit.sh", "open-damsafety-qgis.sh", "qgis-process-damsafety.sh"]
            if mac:
                launchers += ["open-damit-qgis.command", "open-damsafety-qgis.command"]
            self.assertEqual(changed, sorted(["INSTALLED.txt", "installed.json", os.path.relpath(ini, sbx),
                                              os.path.relpath(ds_ini, sbx)] + launchers))
            self.assertEqual(os.stat(os.path.join(profiles, "damit", "python", "plugins", "damit_core")).st_mtime_ns, plugins_mtime)
            for name in launchers:
                got = subprocess.run(["bash", "-c", 'eval "$(grep "NDBREACH_ANUGA_PYTHON=" "$1")"; printf %s "$NDBREACH_ANUGA_PYTHON"',
                                      "x", os.path.join(sbx, name)], capture_output=True, text=True).stdout
                self.assertEqual(got, py, name)
                self.assertTrue(os.access(os.path.join(sbx, name), os.X_OK), name)
            # each settings file gains its ANUGA lines and loses none (the DamSafety one has the suite's own key too)
            for f, gained in ((ini, ["Processing/Configuration/NDBREACH_ANUGA_PYTHON=" + py]),
                              (ds_ini, ["Processing/Configuration/NDBREACH_ANUGA_PYTHON=" + py, "ndsuite/anuga_python=" + py])):
                now = slurp(f).splitlines()
                self.assertEqual(sorted(set(now) - set(ini_before[f])), gained, f)
                self.assertEqual(set(ini_before[f]) - set(now), set(), f)
            self.assertIn("| ANUGA python " + py + " | LISFLOOD-FP not installed (skipped)\n", slurp(sbx, "INSTALLED.txt"))
            rec2 = self.record(sbx)
            self.assertEqual(rec2, dict(rec, anuga_python=py, anuga_skipped=False))
            self.assertEqual(list(rec2), list(rec))                              # the same keys in the same order

            # again, as from a new terminal (no DAMSUITE_CONDA): the conda is the one installed.json names. The env
            # is kept, nothing is built twice, nothing changes
            r = self.run_it(pkg, home, "--sandbox", sbx, "--only-anuga", conda=None)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("  OK  conda: " + self.conda + "\n", r.stdout)
            self.assertIn("conda env ndanuga already exists (kept)", r.stdout)
            self.assertEqual(slurp(self.base, "create.calls").splitlines(), [anuga_env])
            self.assertEqual(tree(sbx), after)
            self.assertEqual(os.listdir(home), [])

            # an install from before 2026-12-01 has no installed.json: a warning, not an error, and none is made up
            os.remove(os.path.join(sbx, "installed.json"))
            r = self.run_it(pkg, home, "--sandbox", sbx, "--only-anuga")
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            self.assertIn("no %s (the install is from before 2026-12-01)" % os.path.join(sbx, "installed.json"), out)
            self.assertIn("ANUGA is installed: " + py, out)
            self.assertFalse(os.path.exists(os.path.join(sbx, "installed.json")))
            self.assertEqual(os.listdir(home), [])

    def test_a_later_full_install_with_skip_anuga_says_what_is_there(self):
        """--skip-anuga skips the build of the env, nothing more. On an install that has ANUGA it is still used and
        recorded; with the env removed the settings must not go on naming a python that is gone (a python that is
        still on disk is the user's and is kept); an env that is there and does not import is a failed check, not a
        skipped one, and nothing then says "add it later with --only-anuga" (which would only keep that env)."""
        import sys, tempfile
        with tempfile.TemporaryDirectory() as t:
            t = os.path.realpath(t)
            pkg, home = self.make_world(t)
            sbx = os.path.join(t, "sb")
            full = ("--sandbox", sbx, "--skip-anuga", "--no-ai", "--skip-lisflood", "--offline")
            self.add_packages(pkg)
            for args in (full, ("--sandbox", sbx, "--only-anuga")):
                r = self.run_it(pkg, home, *args)
                self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-3000:])
            anuga_env = os.path.join(self.base, "envs", "ndanuga")
            py = os.path.join(anuga_env, "bin", "python")
            rec = self.record(sbx)
            ini, ds_ini = rec["profiles"]["damit"]["settings"], rec["profiles"]["damsafety"]["settings"]
            key = "Processing/Configuration/NDBREACH_ANUGA_PYTHON="

            # 1. the env is there: nothing is built, and it is used
            r = self.run_it(pkg, home, *full)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            self.assertIn("conda env ndanuga already exists (kept)", out)
            self.assertNotIn("ANUGA skipped (--skip-anuga)", out)
            self.assertNotIn("ANUGA was skipped. To add it later", out)
            self.assertIn("Done: all checks passed.", out)
            self.assertIn("| ANUGA python " + py + " |", slurp(sbx, "INSTALLED.txt"))
            rec = self.record(sbx)
            self.assertEqual((rec["anuga_python"], rec["anuga_skipped"]), (py, False))
            for f in (ini, ds_ini):
                self.assertIn(key + py, slurp(f).splitlines(), f)
            self.assertEqual(slurp(self.base, "create.calls").splitlines(), [anuga_env])

            # 2. the env was removed. The DamSafety settings still name its python: taken out. The DamIT settings
            # were pointed by hand at a python that exists: kept.
            shutil.rmtree(anuga_env)
            text = slurp(ini)
            self.assertIn(key + py + "\n", text)
            with open(ini, "w", encoding="utf-8") as fh:
                fh.write(text.replace(key + py + "\n", key + sys.executable + "\n"))
            r = self.run_it(pkg, home, *full)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            self.assertIn("ANUGA skipped (--skip-anuga): the ANUGA tier is off", out)
            self.assertIn("  took out of the settings the ANUGA python that is no longer there: " + py + "\n", out)
            self.assertIn("Done: all checks passed.", out)
            ds_lines = slurp(ds_ini).splitlines()
            self.assertIn(key, ds_lines)                                   # empty now
            self.assertIn("ndsuite/anuga_python=", ds_lines)
            self.assertNotIn(py, slurp(ds_ini))
            self.assertIn(key + sys.executable, slurp(ini).splitlines())
            self.assertIn("| ANUGA python none (skipped) |", slurp(sbx, "INSTALLED.txt"))
            rec = self.record(sbx)
            self.assertEqual((rec["anuga_python"], rec["anuga_skipped"]), ("", True))
            self.assertEqual(self.hint(out), ["--sandbox", sbx, "--only-anuga"])
            self.assertEqual(slurp(self.base, "create.calls").splitlines(), [anuga_env])     # nothing was built again

            # 3. an env that is there and does not import
            self.broken_env()
            r = self.run_it(pkg, home, *full)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            self.assertIn("anuga/gmsh do not import in " + anuga_env, out)
            self.assertIn("no ANUGA tier", out)
            self.assertIn("Done, with warnings", out)
            self.assertNotIn("ANUGA skipped (--skip-anuga)", out)
            self.assertNotIn("To add it later", out)
            self.assertIn("| ANUGA python none |", slurp(sbx, "INSTALLED.txt"))
            rec = self.record(sbx)
            self.assertEqual((rec["anuga_python"], rec["anuga_skipped"]), ("", False))
            self.assertEqual(os.listdir(home), [])

    def test_the_lisflood_record_matches_what_is_in_bin(self):
        """Both Runners take the first executable in <suite folder>/bin without running it. Up to 2026-12-01 a shipped
        binary that does not run here stayed there after the "NO LISFLOOD-FP INSTALLED" warning, and --skip-lisflood
        on an install that has a usable LISFLOOD-FP wrote "not installed (skipped)" while --check called it OK."""
        import tempfile
        linux = this_platform() == "linux-64"
        with tempfile.TemporaryDirectory() as t:
            t = os.path.realpath(t)
            pkg, home = self.make_world(t)
            sbx = os.path.join(t, "sb")
            exe = os.path.join(sbx, "bin", "lisflood")
            # 1. the shipped stand-in is no program (macOS ships none), and there is no source to build from
            r = self.run_it(pkg, home, "--sandbox", sbx, "--skip-anuga", "--no-ai", "--offline")
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            if linux:
                self.assertIn("the shipped LISFLOOD-FP does not run here", out)       # it was copied to bin/ and tried
            self.assertIn("NO LISFLOOD-FP INSTALLED: ", out)
            self.assertIn("Done, with warnings", out)
            self.assertFalse(os.path.lexists(exe), "a LISFLOOD-FP that does not run must not stay where the Runners look")
            inst = slurp(sbx, "INSTALLED.txt")
            self.assertIn("| LISFLOOD-FP not installed\n  NO LISFLOOD-FP: ", inst)
            self.assertIn("\n  Without LISFLOOD-FP: a DamSafety Runner run whose flood model is LISFLOOD-FP (the default) stops", inst)
            rec = self.record(sbx)
            self.assertEqual((rec["lisflood_exe"], rec["lisflood_skipped"]), ("", False))
            self.assertTrue(rec["lisflood_why"])
            # 2. a usable one is in bin/ (from an earlier install), and this install is asked to skip LISFLOOD-FP
            usable = '#!/bin/sh\n# inittm_depth; nd-breach-runner: SGC arrival depth\necho "LISFLOOD-FP 8.3 (stand-in)"\n'
            with open(exe, "w") as fh:
                fh.write(usable)
            os.chmod(exe, 0o755)
            r = self.run_it(pkg, home, "--sandbox", sbx, "--skip-anuga", "--no-ai", "--offline", "--skip-lisflood")
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            self.assertIn("LISFLOOD-FP skipped (--skip-lisflood): nothing was copied or built", out)
            self.assertIn("The one an earlier install left at " + exe + " is still there", out)
            self.assertIn("Done: all checks passed.", out)
            self.assertEqual(slurp(exe), usable)
            inst = slurp(sbx, "INSTALLED.txt")
            self.assertIn("| LISFLOOD-FP skipped (the one from an earlier install is still at " + exe + ")\n", inst)
            self.assertNotIn("not installed", inst)
            self.assertNotIn("Without LISFLOOD-FP", inst)
            rec = self.record(sbx)
            self.assertEqual((rec["lisflood_exe"], rec["lisflood_skipped"], rec["lisflood_why"]), (exe, True, ""))
            # --check and the record now say the same
            r = self.run_it(pkg, home, "--sandbox", sbx, "--check")
            self.assertIn("  LISFLOOD-FP: " + exe + " OK", r.stdout)
            self.assertEqual(os.listdir(home), [])

    def test_installs_outside_a_sandbox_keep_to_their_own_shortcuts_and_settings(self):
        """A normal install in a (temporary) home folder, then a --root and a --prefix install beside it. The two
        DamIT Desk names are fixed per user, so only the normal install may put them where the system looks; and
        --only-anuga for the --prefix install, with its --qgis-profiles-path left out, would have written its ANUGA
        python into the normal install's QGIS settings."""
        import tempfile
        mac = this_platform().startswith("osx")
        with tempfile.TemporaryDirectory() as t:
            t = os.path.realpath(t)
            pkg, home = self.make_world(t)
            menu = os.path.join(home, "Applications") if mac else os.path.join(home, ".local", "share", "applications")
            names = ["DamIT Desk.app", "DamIT Desk (North Dakota).app"] if mac else ["damit-desk.desktop", "damit-desk-nd.desktop"]
            common = ("--skip-anuga", "--no-ai", "--skip-lisflood", "--offline")

            # 1. the normal install: in the suite folder and where the system looks
            r = self.run_it(pkg, home, *common)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            suite = os.path.join(home, "dam-suite")
            rec = self.record(suite)
            self.assertEqual(sorted(rec["shortcuts"]), sorted(os.path.join(d, n) for d in (suite, menu) for n in names))
            self.assertLessEqual(set(names), set(os.listdir(menu)))
            if mac:
                self.assertTrue(self.desk_line(out).endswith("are in %s and in %s" % (menu, suite)))
            else:
                self.assertIn('"DamIT Desk" and "DamIT Desk (North Dakota)" are in the application menu', self.desk_line(out))
                self.assertIn('Exec="%s"\n' % os.path.join(suite, "open-damit-desk.sh"), slurp(menu, names[0]))
            self.assertNotIn("not written (", out)
            self.assertEqual(self.hint(out), ["--prefix", suite, "--only-anuga"])
            self.assertEqual(rec["sandbox"], "")
            home_before = tree(home, skip=())

            # 2. --root: its shortcuts stay in its own suite folder, the home folder is not touched
            root = os.path.join(t, "root one")
            r = self.run_it(pkg, home, "--root", root, *common)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            self.assertEqual(tree(home, skip=()), home_before)
            rs = os.path.join(root, "dam-suite")
            self.assertEqual(self.record(rs)["shortcuts"], [os.path.join(rs, n) for n in names])
            self.assertTrue(self.desk_line(out).endswith("are in " + rs + ("" if mac else " (none was put in the application menu)")))
            self.assertEqual(self.hint(out), ["--prefix", rs, "--qgis-profiles-path", os.path.join(root, "qgis"), "--only-anuga"])

            # 3. --prefix with --no-shortcuts: nothing in the home folder either
            p, q = os.path.join(t, "p two"), os.path.join(t, "q two")
            r = self.run_it(pkg, home, "--prefix", p, "--qgis-profiles-path", q, "--no-shortcuts", *common)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            self.assertEqual(tree(home, skip=()), home_before)
            rec_p = self.record(p)
            self.assertEqual(rec_p["shortcuts"], [os.path.join(p, n) for n in names])
            later = self.hint(out)
            self.assertEqual(later, ["--prefix", p, "--qgis-profiles-path", q, "--only-anuga"])

            # 4. --only-anuga for that install without its profiles path: the options then point at the settings
            # of the normal install. It stops before an env is built; neither install is changed
            self.add_packages(pkg)
            p_before, q_before = tree(p), tree(q, skip=())
            r = self.run_it(pkg, home, "--prefix", p, "--only-anuga")
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 1, out[-3000:])
            self.assertIn("--only-anuga: the options point at the QGIS settings " + rec["profiles"]["damsafety"]["settings"], out)
            self.assertIn("but %s says this install's are: %s " % (os.path.join(p, "installed.json"), rec_p["profiles"]["damsafety"]["settings"]), out)
            self.assertIn("Nothing was changed.", out)
            self.assertNotIn("ANUGA is installed", out)
            self.assertFalse(os.path.exists(os.path.join(self.base, "create.calls")), "no env may be built")
            self.assertEqual((tree(home, skip=()), tree(p), tree(q, skip=())), (home_before, p_before, q_before))
            # the call the install printed does it, and the normal install stays as it was
            r = self.run_it(pkg, home, *later)
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])
            py = os.path.join(self.base, "envs", "ndanuga", "bin", "python")
            self.assertIn("ANUGA is installed: " + py, out)
            for key in ("damit", "damsafety"):
                self.assertIn("Processing/Configuration/NDBREACH_ANUGA_PYTHON=" + py, slurp(rec_p["profiles"][key]["settings"]).splitlines())
            self.assertEqual(tree(home, skip=()), home_before)

    def test_what_could_not_be_written_is_said_again_under_done(self):
        """The kit, installed.json and the shortcuts are never fatal. Up to 2026-12-01 a failure of one was a warning
        some eighty lines above "Done: all checks passed", a half-written installed.json.tmp stayed in the suite
        folder, and the closing text still said the shortcuts were in the application menu."""
        import tempfile
        mac = this_platform().startswith("osx")
        with tempfile.TemporaryDirectory() as t:
            t = os.path.realpath(t)
            pkg, home = self.make_world(t)
            # a file where the menu folder would be made, and a folder where installed.json would be written
            blocker = os.path.join(home, "Applications") if mac else os.path.join(home, ".local")
            open(blocker, "w").close()
            p, q = os.path.join(t, "p"), os.path.join(t, "q")
            os.makedirs(os.path.join(p, "installed.json"))
            r = self.run_it(pkg, home, "--prefix", p, "--qgis-profiles-path", q, "--skip-anuga", "--no-ai", "--skip-lisflood", "--offline")
            out = r.stdout + r.stderr
            self.assertEqual(r.returncode, 0, out[-3000:])           # the install itself works
            self.assertEqual(out.count("could not make the DamIT Desk shortcut for "), 2)
            self.assertIn(os.path.join(p, "installed.json") + " could not be written", out)
            done = out.index("Done: all checks passed.")
            self.assertIn("not written (the warnings are above; the install itself works): installed.json, 2 DamIT Desk shortcut(s)\n",
                          out[done:])
            # only what was made is named: the two in the suite folder, and no application menu
            line = self.desk_line(out)
            self.assertTrue(line.endswith("are in " + p + ("" if mac else " (none was put in the application menu)")), line)
            self.assertNotIn("are in the application menu", out)
            inst = slurp(p, "INSTALLED.txt")
            self.assertEqual(inst.count("  DamIT Desk shortcut           "), 2)
            self.assertNotIn("installed.json", inst)                 # not named as written
            self.assertEqual(os.listdir(os.path.join(p, "installed.json")), [])
            self.assertEqual([n for n in os.listdir(p) if ".tmp" in n or ".new" in n], [])
            self.assertEqual(os.listdir(home), [os.path.basename(blocker)])
            self.assertTrue(os.path.isfile(blocker))


@unittest.skipUnless(shutil.which("bash"), "no bash")
class TestInstalledJsonAndKit(unittest.TestCase):
    """2026-12-01: DamIT Desk's "Install LISFLOOD-FP" and "Install ANUGA" buttons need the package folder, the locks,
    the conda and mamba used, the env prefixes, the profile folders and the qgis_process launchers. They had to read
    the install log and the launchers for that. A full install now writes PREFIX/installed.json (schema 1, by a real
    JSON writer) and PREFIX/kit/ (the locks, VERSION, the shipped LISFLOOD-FP; not the conda packages)."""

    @unittest.skipUnless(shutil.which("python3"), "no python3")
    def test_installed_json_writer_with_a_plain_python(self):
        """The writer runs through qpy (the QGIS env's python); here a plain python3 stands in for it. Paths with a
        space, a quote, a backslash and an equals sign must come out as they went in."""
        import json, tempfile
        sh = slurp(SI, "install-all.sh")
        script = ('set -eo pipefail\nqpy() { python3 "$@"; }\nenv_prefix() { echo "$CONDA_BASE/envs/$1"; }\n' +
                  bash_func(sh, "write_installed_json") + "\n" + bash_func(sh, "json_set_anuga") + "\n" +
                  'write_installed_json\ncp "$PREFIX/installed.json" "$PREFIX/first.json"\n'
                  'ANUGA_PY="$1"; json_set_anuga "$PREFIX/installed.json"\n')
        with tempfile.TemporaryDirectory() as t:
            prefix = os.path.join(t, 'dam "suite" a=b\\c')
            ds_dir, di_dir = os.path.join(t, "profiles", "ds one"), os.path.join(t, "profiles", "damit")
            os.makedirs(os.path.join(prefix, "damit_desk", "app", "desktop"))
            os.makedirs(os.path.join(ds_dir, "python", "plugins", "DamSafety_Core"))
            for f in (os.path.join(prefix, "damit_desk", "app", "desktop", "run.py"), os.path.join(prefix, "open-damit-desk.sh"),
                      os.path.join(prefix, "open-damsafety-qgis.sh"), os.path.join(prefix, "qgis-process-damsafety.sh"),
                      os.path.join(ds_dir, "python", "plugins", "DamSafety_Core", "metadata.txt")):
                open(f, "w").close()
            env = dict(os.environ, PREFIX=prefix, STAMP="dam-suite install-all test", P="osx-arm64", HERE=os.path.join(t, "pkg"),
                       KIT_DIR=os.path.join(prefix, "kit"), CONDA_EXE="/c/bin/conda", CONDA_BASE="/c", MAMBA="/c/bin/mamba",
                       QP="/c/envs/ndqgis", ANUGA_PY="", ANUGA_ENV="", QGIS_ENV="", ANUGA_SKIPPED="1", LISFLOOD_EXE="",
                       LFBIN="", LF_KEPT="",
                       SKIP_LISFLOOD="0", LF_WHY='it could not be built ("clang" failed).', PROFILES=os.path.join(t, "profiles"),
                       QGIS_PROFILES_PATH="", SANDBOX="", DS_PROFILE="ds one", DI_PROFILE="damit", DS_DIR=ds_dir, DI_DIR=di_dir,
                       QINI="qgis.org/QGIS3.ini", DESK_SHORTCUTS="/Users/x/Applications/DamIT Desk.app\n")
            r = subprocess.run(["bash", "-c", script, "x", "/c/envs/ndanuga/bin/python"], env=env, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(prefix, "first.json"), encoding="utf-8") as fh:
                rec = json.load(fh)
            self.assertLessEqual(TestInstallThenOnlyAnuga.KEYS, set(rec))
            self.assertEqual(rec["schema"], 1)
            self.assertEqual((rec["prefix"], rec["platform"], rec["anuga_python"], rec["anuga_skipped"], rec["lisflood_skipped"]),
                             (prefix, "osx-arm64", "", True, False))
            self.assertEqual(rec["lisflood_why"], 'it could not be built ("clang" failed).')
            self.assertEqual((rec["lisflood_exe"], rec["lisflood_platform"]), ("", ""))     # macOS: the package ships none
            self.assertEqual(rec["anuga_env"], "/c/envs/ndanuga")
            self.assertEqual(rec["profiles"]["damsafety"], {
                "name": "ds one", "dir": ds_dir, "installed": True, "settings": os.path.join(ds_dir, "qgis.org", "QGIS3.ini"),
                "qgis_launcher": os.path.join(prefix, "open-damsafety-qgis.sh"),
                "qgis_process": os.path.join(prefix, "qgis-process-damsafety.sh")})
            self.assertEqual(rec["profiles"]["damit"], {"name": "damit", "dir": di_dir, "installed": False,
                                                        "settings": os.path.join(di_dir, "qgis.org", "QGIS3.ini"),
                                                        "qgis_launcher": "", "qgis_process": ""})
            self.assertEqual(rec["desk"], {"dir": os.path.join(prefix, "damit_desk"),
                                           "launcher_us": os.path.join(prefix, "open-damit-desk.sh"), "launcher_nd": ""})
            self.assertEqual(rec["shortcuts"], ["/Users/x/Applications/DamIT Desk.app"])
            self.assertEqual(rec["sandbox"], "")
            for v in (True, False):
                self.assertIs(type(rec["anuga_skipped"]), bool)
            # --only-anuga's update: the two ANUGA keys, every other key and the order as they were
            with open(os.path.join(prefix, "installed.json"), encoding="utf-8") as fh:
                rec2 = json.load(fh)
            self.assertEqual(rec2, dict(rec, anuga_python="/c/envs/ndanuga/bin/python", anuga_skipped=False))
            self.assertEqual(list(rec2), list(rec))
            self.assertEqual(sorted(n for n in os.listdir(prefix) if n.startswith("installed")), ["installed.json"])
            # Linux, --skip-lisflood with an earlier install's LISFLOOD-FP still in bin/ (the Runners find it there),
            # and --skip-anuga given although the ANUGA env is there: the record says what is on disk. The folder of
            # the shipped binary is linux-x64, which is not the word in "platform" (linux-64).
            kept = os.path.join(prefix, "bin", "lisflood")
            r = subprocess.run(["bash", "-c", script, "x", "/c/envs/ndanuga/bin/python"], capture_output=True, text=True,
                               env=dict(env, P="linux-64", LFBIN="linux-x64", SKIP_LISFLOOD="1", LF_KEPT=kept, LF_WHY="",
                                        ANUGA_PY="/c/envs/ndanuga/bin/python", ANUGA_SKIPPED="0"))
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(prefix, "first.json"), encoding="utf-8") as fh:
                rec = json.load(fh)
            self.assertEqual((rec["platform"], rec["lisflood_platform"], rec["lisflood_exe"], rec["lisflood_skipped"]),
                             ("linux-64", "linux-x64", kept, True))
            self.assertEqual((rec["anuga_python"], rec["anuga_skipped"]), ("/c/envs/ndanuga/bin/python", False))
            # it cannot be written (a folder is in the way): the function fails, and no installed.json.tmp is left
            os.remove(os.path.join(prefix, "installed.json"))
            os.makedirs(os.path.join(prefix, "installed.json"))
            r = subprocess.run(["bash", "-c", script.replace("write_installed_json\ncp", "if write_installed_json; then echo made; else echo failed; fi\nexit 0\ncp"),
                                "x", ""], env=env, capture_output=True, text=True)
            self.assertEqual(r.stdout, "failed\n", r.stderr)
            self.assertIn("could not write " + os.path.join(prefix, "installed.json"), r.stderr)
            self.assertEqual(sorted(n for n in os.listdir(prefix) if n.startswith("installed")), ["installed.json"])
            self.assertEqual(os.listdir(os.path.join(prefix, "installed.json")), [])

    def test_json_is_written_by_a_json_writer_and_is_never_fatal(self):
        sh = slurp(SI, "install-all.sh")
        w = bash_func(sh, "write_installed_json")
        self.assertIn('qpy - "$PREFIX/installed.json"', w)
        self.assertIn("json.dump(rec, fh, indent=2)", w)
        self.assertIn('if write_installed_json; then IJ_OK=1; ok "installed.json: $PREFIX/installed.json"', sh)
        # the record names installed.json only when this run wrote it, and what was not written is said under Done
        self.assertIn('[ "$IJ_OK" = 1 ] && echo "  installed.json (for DamIT Desk and other tools): $PREFIX/installed.json"', sh)
        self.assertLess(sh.index('say "Done$('),
                        sh.index('[ -z "$NOT_MADE" ] || warn "not written (the warnings are above; the install itself works): ${NOT_MADE#, }"'))
        self.assertIn('else warn "$PREFIX/installed.json could not be written', sh)
        self.assertIn("if write_kit; then KIT_DIR=", sh)
        self.assertIn('else warn "the kit folder $PREFIX/kit could not be written', sh)
        # a missing installed.json is only a warning for --only-anuga
        self.assertIn('else warn "no $PREFIX/installed.json (the install is from before 2026-12-01)', sh)
        ps = slurp(SI, "install-all-windows.ps1")
        a = ps.index("$ijRec = [ordered]@{")
        block = ps[a:ps.index("$rec = @(", a)]
        for key in sorted(TestInstallThenOnlyAnuga.KEYS | {"name", "dir", "installed", "qgis_launcher", "qgis_process",
                                                           "launcher_us", "launcher_nd", "damsafety", "damit"}):
            self.assertRegex(block, r"\n\s+" + key + " = ", key)
        self.assertIn("schema = 1\n", block)
        # what the bash record says, in the same words: the package folder, the folder of the shipped binary (not
        # the conda platform word), a LISFLOOD-FP that -SkipLisflood left in place, and "skipped" only with no python
        for want in ('package_dir = "$Here"', "lisflood_platform = 'windows-x64'", 'lisflood_exe = "$Lisflood$LfKept"',
                     "anuga_skipped = [bool]($AnugaSkipped -and -not $AnugaPy)", "lisflood_skipped = [bool]$SkipLisflood",
                     "settings = (Join-Path $DsDir 'QGIS\\QGIS3.ini')", "settings = (Join-Path $DiDir 'QGIS\\QGIS3.ini')",
                     "$IjOk = $true\n", "$NotMade += 'installed.json' }"):
            self.assertIn(want, block)
        self.assertLess(block.index("[IO.File]::WriteAllText("), block.index("$IjOk = $true"))
        self.assertIn('try { if ($IjOk) { $rec += "  installed.json (for DamIT Desk and other tools): $Prefix\\installed.json" } } catch { }', ps)
        self.assertLess(ps.index("Say $(if ($Fail) {"),
                        ps.index("if ($NotMade.Count) { Warn \"not written (the warnings are above; the install itself works): $($NotMade -join ', ')\" }"))
        self.assertIn("($ijRec | ConvertTo-Json -Depth 8), (New-Object System.Text.UTF8Encoding($false)))", block)
        self.assertIn("[IO.File]::WriteAllText((Join-Path $Prefix 'installed.json')", block)
        self.assertNotIn("Set-Content", block)           # PowerShell 5.1: -Encoding UTF8 writes a BOM
        self.assertIn("} catch { Warn \"$Prefix\\installed.json could not be written", block)
        kit = ps[ps.index("$KitDir = ''"):a]
        for want in ("try {", "Remove-Item -Recurse -Force -LiteralPath $kitNew", "(Join-Path $Here 'locks')",
                     "(Join-Path $Here 'VERSION')", "'lisflood\\windows-x64'", "'README.txt'",
                     "} catch { Warn \"the kit folder $Prefix\\kit could not be written", "$NotMade += 'the kit folder' }",
                     "Adding ANUGA still needs the package folder"):
            self.assertIn(want, kit)
        self.assertNotIn("offline", kit.replace("offline\\conda", ""))

    def test_readme_says_what_the_kit_and_the_record_hold(self):
        readme = " ".join(slurp(SI, "README.md").split())
        for want in ("`lisflood_platform` (the folder name under `lisflood/` in the package and the kit: `linux-x64`, `windows-x64`, `\"\"` on macOS",
                     "which is enough to put LISFLOOD-FP back without the package folder. Adding ANUGA still needs the package folder",
                     "the conda packages are not copied, and `package_dir` says where they were",
                     "A failure to write them is a warning, not an error, and is named once more under the closing \"Done\" line."):
            self.assertIn(want, readme)
        for text in (readme, slurp(SI, "install-all.sh"), slurp(SI, "install-all-windows.ps1")):
            self.assertNotIn("what is needed to add an engine later", " ".join(text.replace("#", " ").split()))

    def test_kit_is_replaced_as_a_whole(self):
        import tempfile
        sh = slurp(SI, "install-all.sh")
        func = bash_func(sh, "write_kit")
        self.assertIn('rm -rf "${PREFIX:?}/kit"', func)          # guarded like the other rm -rf
        with tempfile.TemporaryDirectory() as t:
            here, prefix = os.path.join(t, "pkg dir"), os.path.join(t, "dam suite")
            for rel in ("locks/extra.lock", "locks/linux-64/ndanuga.lock", "locks/win-64/ndqgis.lock", "VERSION",
                        "lisflood/linux-x64/lisflood", "lisflood/windows-x64/lisflood.exe", "lisflood/LICENSE",
                        "offline/conda/linux-64/noarch/big-1-0.conda"):
                os.makedirs(os.path.dirname(os.path.join(here, rel)), exist_ok=True)
                with open(os.path.join(here, rel), "w") as fh:
                    fh.write(rel + "\n")
            os.makedirs(os.path.join(prefix, "kit", "locks", "old-platform"))
            open(os.path.join(prefix, "kit", "stale.txt"), "w").close()
            env = dict(os.environ, HERE=here, PREFIX=prefix, STAMP="test", LFBIN="linux-x64")
            subprocess.run(["bash", "-c", func + "\nwrite_kit"], env=env, check=True)
            got = sorted(os.path.relpath(os.path.join(d, f), os.path.join(prefix, "kit"))
                         for d, _dirs, files in os.walk(os.path.join(prefix, "kit")) for f in files)
            self.assertEqual(got, ["README.txt", "VERSION", "lisflood/LICENSE", "lisflood/linux-x64/lisflood",
                                   "locks/extra.lock", "locks/linux-64/ndanuga.lock", "locks/win-64/ndqgis.lock"])
            self.assertFalse(os.path.exists(os.path.join(prefix, "kit", "locks", "old-platform")))
            readme = slurp(prefix, "kit", "README.txt")
            self.assertIn("installed.json", readme)
            self.assertLessEqual(len(readme.splitlines()), 4)
            # the kit is not said to be enough for ANUGA: the conda packages are not in it
            self.assertIn("Adding ANUGA still needs the package folder", readme)
            # macOS ships no binary (it is built at install): the kit then has none, and that is not an error
            subprocess.run(["bash", "-c", func + "\nwrite_kit"], env=dict(env, LFBIN=""), check=True)
            self.assertFalse(os.path.exists(os.path.join(prefix, "kit", "lisflood")))
            # it cannot be written: the function fails (the caller only warns), it does not end the shell
            r = subprocess.run(["bash", "-c", "set -eo pipefail\n" + func + "\nif write_kit; then echo made; else echo failed; fi"],
                               env=dict(env, HERE=os.path.join(t, "no such package")), capture_output=True, text=True)
            self.assertEqual(r.stdout.strip(), "failed")

    def test_check_says_whether_installed_json_is_there(self):
        import tempfile
        ps = slurp(SI, "install-all-windows.ps1")
        a = ps.index("\nif ($Check) {\n")
        check = ps[a:ps.index("\n  exit 0\n}\n", a)]              # the -Check block itself: it only reports
        self.assertIn("Write-Host (\"  installed.json: \" + $(if (Test-Path (Join-Path $Prefix 'installed.json')) "
                      "{ Join-Path $Prefix 'installed.json' } else { 'not there (a full install writes it)' }))", check)
        self.assertLess(a, ps.index("Start-Transcript"))
        with tempfile.TemporaryDirectory() as t:
            home = os.path.join(t, "home"); os.makedirs(home)
            prefix = os.path.join(t, "dam suite"); os.makedirs(prefix)
            run = lambda: subprocess.run(["bash", os.path.join(SI, "install-all.sh"), "--check", "--prefix", prefix],
                                         env={"HOME": home, "PATH": "/usr/bin:/bin", "LANG": "C", "DAMSUITE_ALLOW_ROOT": "1"},
                                         capture_output=True, text=True, timeout=60)
            r = run()
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("  installed.json: not there (a full install writes it)\n", r.stdout)
            open(os.path.join(prefix, "installed.json"), "w").close()
            self.assertIn("  installed.json: " + os.path.join(prefix, "installed.json") + "\n", run().stdout)
            self.assertEqual(os.listdir(home), [])


@unittest.skipUnless(shutil.which("bash"), "no bash")
class TestDeskShortcuts(unittest.TestCase):
    """Recommendation R45 (2026-12-01): "the installer leaves no DamIT Desk icon". Each platform now gets a "DamIT
    Desk" and a "DamIT Desk (North Dakota)" shortcut with the names and bundle layout of the desk's own
    bin/install-launcher, but started through the suite's launchers (open-damit-desk.sh / -nd.sh): those activate
    the conda env and set DAMSUITE_PREFIX, DAMIT_ND_QGIS_PROCESS and DAMIT_DESK_PROFILE; bin/damit-desk does not."""

    def funcs(self):
        sh = slurp(SI, "install-all.sh")
        return SH_STUBS + "\n".join(bash_func(sh, n) for n in ("mk_desk_app", "mk_desk_entry", "desk_shortcuts")) + "\n"

    def make_prefix(self, t, name="dam suite", launchers=("open-damit-desk.sh", "open-damit-desk-nd.sh"), icons=True):
        prefix = os.path.join(t, name)
        os.makedirs(os.path.join(prefix, "damit_desk", "share"))
        for n in launchers:
            with open(os.path.join(prefix, n), "w") as fh:
                fh.write('#!/bin/bash\necho "desk %s started $*"\necho "to stderr" >&2\n' % n)
        if icons:
            for n in ("damit-desk.icns", "damit-desk.svg"):
                with open(os.path.join(prefix, "damit_desk", "share", n), "w") as fh:
                    fh.write(n)
        return prefix

    def test_mac_app_bundle(self):
        import plistlib, tempfile
        with tempfile.TemporaryDirectory() as t:
            prefix = self.make_prefix(t)
            apps = os.path.join(t, "Applications")
            env = dict(os.environ, PREFIX=prefix, STAMP="test")
            subprocess.run(["bash", "-c", "set -eo pipefail\n" + self.funcs() +
                            'mk_desk_app "$1" "DamIT Desk (North Dakota)" damit-desk-nd "$PREFIX/open-damit-desk-nd.sh"',
                            "x", apps], env=env, check=True)
            app = os.path.join(apps, "DamIT Desk (North Dakota).app")
            with open(os.path.join(app, "Contents", "Info.plist"), "rb") as fh:
                info = plistlib.load(fh)
            self.assertEqual(info["CFBundleName"], "DamIT Desk (North Dakota)")
            self.assertEqual(info["CFBundleExecutable"], "damit-desk-nd")      # no space: one fails on some Macs
            self.assertEqual(info["CFBundleIdentifier"], "org.damit.damit-desk-nd")
            self.assertEqual(info["CFBundleIconFile"], "damit-desk")
            self.assertEqual(info["CFBundlePackageType"], "APPL")
            self.assertEqual(slurp(app, "Contents", "Resources", "damit-desk.icns"), "damit-desk.icns")
            exe = os.path.join(app, "Contents", "MacOS", "damit-desk-nd")
            self.assertTrue(os.access(exe, os.X_OK))
            text = slurp(exe)
            self.assertIn("open-damit-desk-nd.sh", text)
            self.assertNotIn("bin/damit-desk", text)
            # run it: the suite launcher starts, and what it prints is appended to PREFIX/logs/
            for _ in range(2):
                r = subprocess.run([exe], capture_output=True, text=True)
                self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
            self.assertEqual(slurp(prefix, "logs", "damit-desk-nd.log"),
                             "desk open-damit-desk-nd.sh started \nto stderr\n" * 2)
            # no icon in the installed desk: the app is still made, without the icon key
            bare = self.make_prefix(t, "bare", icons=False)
            subprocess.run(["bash", "-c", self.funcs() + 'mk_desk_app "$1" "DamIT Desk" damit-desk "$PREFIX/open-damit-desk.sh"',
                            "x", apps], env=dict(env, PREFIX=bare), check=True)
            with open(os.path.join(apps, "DamIT Desk.app", "Contents", "Info.plist"), "rb") as fh:
                info = plistlib.load(fh)
            self.assertNotIn("CFBundleIconFile", info)
            self.assertEqual(info["CFBundleIdentifier"], "org.damit.damit-desk")

    @staticmethod
    def exec_program(value):
        """The program an Exec value names, read as the Desktop Entry spec says (and GLib does): the value is first
        unescaped as a string (\\\\ is one backslash), then its first argument, in double quotes, as a quoted
        argument (a backslash before " ` $ or a backslash is dropped). None when a rule is broken."""
        out, i = [], 0
        while i < len(value):                      # 1. the string level
            if value[i] == "\\":
                if value[i + 1:i + 2] not in ("\\", "s", "n", "t", "r"):
                    return None
                out.append({"s": " ", "n": "\n", "t": "\t", "r": "\r"}.get(value[i + 1], "\\"))
                i += 2
            else:
                out.append(value[i])
                i += 1
        text = "".join(out)
        if not text.startswith('"'):
            return None
        out, i = [], 1
        while i < len(text):                       # 2. the quoted argument
            c = text[i]
            if c == "\\":
                if text[i + 1:i + 2] not in ('"', "`", "$", "\\"):
                    return None
                out.append(text[i + 1])
                i += 2
            elif c == '"':
                return "".join(out) if i == len(text) - 1 else None
            elif c in "`$%":
                return None                        # must be escaped; a % would start a field code
            else:
                out.append(c)
                i += 1
        return None

    def test_linux_desktop_entry(self):
        """Up to 2026-12-01 Exec was escaped for one of the two levels the spec unescapes, so a suite folder with a
        " $ ` or backslash in its name gave an entry that GLib refuses ("Key file contains key Exec which has a
        value that cannot be interpreted") and the menu hides. A % cannot be written at all (GLib looks for the
        program before it undoes %%): no entry is made then, and the caller warns."""
        import tempfile
        self.assertEqual(self.exec_program('"/a b/x.sh"'), "/a b/x.sh")
        self.assertIsNone(self.exec_program('"/a \\$b/x.sh"'))                 # the one-level escape of before
        with tempfile.TemporaryDirectory() as t:
            dest = os.path.join(t, "share", "applications")
            f = os.path.join(dest, "damit-desk.desktop")
            call = 'mk_desk_entry "$1" "DamIT Desk" damit-desk "$PREFIX/open-damit-desk.sh"'
            for name in ('my $uite "x"', "back\\slash `tick` $(x)", "plain suite", "a'b & c;d"):
                prefix = self.make_prefix(t, name)
                subprocess.run(["bash", "-c", "set -eo pipefail\n" + self.funcs() + call, "x", dest],
                               env=dict(os.environ, PREFIX=prefix), check=True)
                self.assertTrue(os.access(f, os.X_OK))
                lines = slurp(f).splitlines()
                self.assertEqual(lines[:3], ["[Desktop Entry]", "Type=Application", "Name=DamIT Desk"])
                value = [l for l in lines if l.startswith("Exec=")]
                self.assertEqual(len(value), 1, name)
                self.assertEqual(self.exec_program(value[0][len("Exec="):]), os.path.join(prefix, "open-damit-desk.sh"), name)
                self.assertIn("Icon=" + os.path.join(prefix, "damit_desk", "share", "damit-desk.svg"), lines)
            # the text itself, for one name: " and $ get two backslashes
            prefix = self.make_prefix(t, 'q $uite "x"')
            subprocess.run(["bash", "-c", "set -eo pipefail\n" + self.funcs() + call, "x", dest],
                           env=dict(os.environ, PREFIX=prefix), check=True)
            lines = slurp(f).splitlines()
            self.assertIn('Exec="' + os.path.join(t, 'q \\\\$uite \\\\"x\\\\"', "open-damit-desk.sh") + '"', lines)
            # a % in the path: no entry and no folder; the function returns 1 and does not end the shell
            prefix = self.make_prefix(t, "100% suite")
            none = os.path.join(t, "none", "applications")
            r = subprocess.run(["bash", "-c", "set -eo pipefail\n" + self.funcs() + "if " + call + "; then echo made; else echo \"not made $?\"; fi",
                                "x", none], env=dict(os.environ, PREFIX=prefix), capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout), (0, "not made 1\n"), r.stderr)
            self.assertFalse(os.path.exists(os.path.join(t, "none")))
            self.assertIn("Terminal=true", lines)                 # the desk is a local server: Ctrl+C there closes it
            self.assertIn("Categories=Science;Engineering;", lines)
            # no icon file in the installed desk (a package made by tools/make_package.sh has none): the icon by name
            bare = self.make_prefix(t, "bare", icons=False)
            subprocess.run(["bash", "-c", self.funcs() + call, "x", dest], env=dict(os.environ, PREFIX=bare), check=True)
            self.assertIn("Icon=damit-desk\n", slurp(f))

    def places(self, t, os_name, launchers=("open-damit-desk.sh", "open-damit-desk-nd.sh"), blocked="", **more):
        """desk_shortcuts in a fresh prefix and home: (the shortcuts it reports, the prefix, the home folder).
        self.counts is then (how many it made where the system looks, how many it could not make), self.warned
        what it warned. blocked: a path under the home folder where a file is put first, so no folder can be made."""
        n = len(os.listdir(t))
        home = os.path.join(t, "home%d" % n); os.makedirs(home)
        if blocked:
            open(os.path.join(home, blocked), "w").close()
        prefix = self.make_prefix(t, "suite%d" % n, launchers=launchers)
        env = dict({"HOME": home, "PATH": "/usr/bin:/bin", "PREFIX": prefix, "STAMP": "test", "OS": os_name,
                    "SANDBOX": "", "NO_SHORTCUTS": "0"}, **more)
        if env["SANDBOX"]:
            env["SANDBOX"] = prefix
        r = subprocess.run(["bash", "-c", "set -eo pipefail\n" + self.funcs() +
                            'desk_shortcuts; printf "%s%s %s\\n" "$DESK_SHORTCUTS" "$DESK_IN_MENU" "$DESK_NOT_MADE"'],
                           env=env, capture_output=True, text=True, cwd=t)
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        self.counts = tuple(int(x) for x in lines[-1].split())
        self.warned = r.stderr
        return lines[:-1], prefix, home

    def test_where_the_shortcuts_go(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            made, prefix, home = self.places(t, "Linux")
            apps = os.path.join(home, ".local", "share", "applications")
            self.assertEqual(made, [os.path.join(d, n) for n in ("damit-desk.desktop", "damit-desk-nd.desktop")
                                    for d in (prefix, apps)])
            self.assertEqual(self.counts, (2, 0))
            for m in made:
                self.assertIn('Exec="' + prefix + "/open-damit-desk", slurp(m))
            self.assertIn("Name=DamIT Desk (North Dakota)\n", slurp(apps, "damit-desk-nd.desktop"))
            xdg = os.path.join(t, "xdg data")
            made, prefix, home = self.places(t, "Linux", XDG_DATA_HOME=xdg)
            self.assertEqual(made[1], os.path.join(xdg, "applications", "damit-desk.desktop"))
            self.assertEqual(os.listdir(home), [])
            shutil.rmtree(xdg)
            # XDG_DATA_HOME counts only as an absolute path (the XDG rule): a relative one is not used, and no
            # folder of that name is made where the installer happens to run
            made, prefix, home = self.places(t, "Linux", XDG_DATA_HOME="relative data")
            self.assertEqual(made[1], os.path.join(home, ".local", "share", "applications", "damit-desk.desktop"))
            self.assertFalse(os.path.exists(os.path.join(t, "relative data")))
            made, prefix, home = self.places(t, "Darwin")
            self.assertEqual(made, [os.path.join(d, n + ".app") for n in ("DamIT Desk", "DamIT Desk (North Dakota)")
                                    for d in (prefix, os.path.join(home, "Applications"))])
            self.assertEqual(self.counts, (2, 0))
            for m in made:
                self.assertTrue(os.path.isfile(os.path.join(m, "Contents", "Info.plist")), m)
            # the system folder cannot be made (a file is in the way): the two in the suite folder are still made,
            # the two others are counted as not made and warned about, and none is reported as made
            for os_name, blocked, ext in (("Linux", ".local", ".desktop"), ("Darwin", "Applications", ".app")):
                made, prefix, home = self.places(t, os_name, blocked=blocked)
                self.assertEqual(self.counts, (0, 2), os_name)
                self.assertEqual(len(made), 2, os_name)
                self.assertTrue(all(os.path.dirname(m) == prefix and m.endswith(ext) for m in made), made)
                self.assertEqual(self.warned.count("could not make the DamIT Desk shortcut for "), 2, os_name)
                self.assertIn("(open the desk with %s/open-damit-desk-nd.sh)" % prefix, self.warned)
                self.assertEqual(os.listdir(home), [blocked])
            # --sandbox and --no-shortcuts: in the suite folder only, nothing in the home folder
            for os_name, ext in (("Linux", ".desktop"), ("Darwin", ".app")):
                for more in ({"SANDBOX": "yes"}, {"NO_SHORTCUTS": "1"}):
                    made, prefix, home = self.places(t, os_name, **more)
                    self.assertEqual(len(made), 2, more)
                    self.assertTrue(all(os.path.dirname(m) == prefix and m.endswith(ext) for m in made), made)
                    self.assertEqual(os.listdir(home), [], more)
                    self.assertEqual(self.counts, (0, 0), more)
            # only the launchers that exist get one; none at all is not an error
            made, prefix, home = self.places(t, "Linux", launchers=("open-damit-desk-nd.sh",), NO_SHORTCUTS="1")
            self.assertEqual(made, [os.path.join(prefix, "damit-desk-nd.desktop")])
            made, prefix, home = self.places(t, "Darwin", launchers=())
            self.assertEqual(made, [])

    def test_bash_installer_makes_them_after_the_desk_and_names_them(self):
        sh = slurp(SI, "install-all.sh")
        call = sh.index('desk_shortcuts || warn "the DamIT Desk shortcuts could not be made')     # never fatal
        self.assertLess(sh.index('ok "DamIT Desk (open: $PREFIX/open-damit-desk.sh'), call)
        self.assertLess(call, sh.index("# 6. the local AIs"))
        self.assertIn('if [ -z "$SANDBOX" ] && [ "$NO_SHORTCUTS" != 1 ]; then', bash_func(sh, "desk_shortcuts"))
        self.assertIn('echo "  DamIT Desk shortcut           $DESK_S"', sh)                       # INSTALLED.txt
        closing = sh[sh.index('say "Done$('):]
        self.assertIn('are in the application menu', closing)
        # the closing text goes by what was made (DESK_IN_MENU), not by the folder that was tried
        self.assertIn('elif [ "$DESK_IN_MENU" -gt 0 ]; then', closing)
        self.assertIn('are in $PREFIX (none was put in the application menu)"', closing)
        self.assertNotIn('if [ -n "$DESK_SHORTCUT_DIR" ]; then', closing)
        self.assertIn('[ "$DESK_NOT_MADE" = 0 ] || NOT_MADE="$NOT_MADE, $DESK_NOT_MADE DamIT Desk shortcut(s)"', sh)
        # --root (a test install beside the normal one) and --no-shortcuts: in the suite folder only
        self.assertIn("--no-shortcuts) NO_SHORTCUTS=1 ;;", sh)
        self.assertIn("DO_HEIM=0; DO_VOR=0; NO_SHORTCUTS=1 ;;", sh[sh.index("        --root) PREFIX="):sh.index("    -h|--help)")])
        readme = " ".join(slurp(SI, "README.md").split())
        self.assertIn("DamIT Desk shortcuts", readme)
        for want in ("`--no-shortcuts` makes none outside the suite folder; `--sandbox` and `--root` never do.",
                     # Windows has no copy in the suite folder: said as it is
                     "On Windows `-NoShortcuts` makes none at all, `-Sandbox` puts them in the sandbox folder only and `-Root` in the suite folder only.",
                     "The DamIT Desk shortcuts of a `--root` install are made in `DIR/dam-suite` only",
                     "(`tools/make_package.sh` does not ship the desk's `share/` folder)",
                     "a suite folder with a `%` in its path gets no menu entry"):
            self.assertIn(want, readme)
        self.assertNotIn("a copy is always in the suite folder too", readme)
        # still true of the packager: the day it ships share/, the sentence above and the fixture of the
        # end-to-end test (no damit_desk/share) are both to be changed
        desk_files = re.search(r'\(cd "\$DESK" && git ls-files ([^)]*)\)', slurp(SI, "tools", "make_package.sh")).group(1).split()
        self.assertIn("app/desktop", desk_files)
        self.assertNotIn("share", desk_files)

    def test_windows_shortcuts(self):
        ps = slurp(SI, "install-all-windows.ps1")
        a = ps.index("function Make-DeskShortcut")
        fn = ps[a:ps.index("\n}\n", a)]
        for want in ("try {", "New-Object -ComObject WScript.Shell", '$ws.CreateShortcut((Join-Path $dir "$name.lnk"))',
                     "$lnk.TargetPath = $target; $lnk.WorkingDirectory = $Prefix", "$lnk.IconLocation =", "$lnk.Save()",
                     "} catch { Warn \"could not make the shortcut"):
            self.assertIn(want, fn)
        block = ps[ps.index("# 5b. DamIT Desk shortcuts"):ps.index("# 6. the local AIs")]
        code = "\n".join(l for l in block.splitlines() if not l.lstrip().startswith("#"))
        for want in ("\ntry {\n", "'open-damit-desk.cmd'", "'open-damit-desk-nd.cmd'", "'DamIT Desk'", "'DamIT Desk (North Dakota)'",
                     "if ($Sandbox) { $dskDirs = @($Sandbox) }",          # -Sandbox: in the sandbox folder only
                     # -Root: in its own suite folder only, so the normal install's shortcuts are not replaced
                     "elseif ($Root -and -not $NoShortcuts) { $dskDirs = @($Prefix) }",
                     '$DeskShortcuts += "$dskMade"; Ok "$dskMade" } else { $DeskNotMade = $DeskNotMade + 1 }',
                     "elseif (-not $NoShortcuts) { $dskDirs = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) }",
                     "'damit_desk\\share\\damit-desk.ico'", "Make-DeskShortcut $dskDir $dskPair[0] $dskPair[1] $dskIco",
                     '} catch { Warn "the DamIT Desk shortcuts could not be made'):
            self.assertIn(want, code)
        self.assertNotIn("bin\\damit-desk.cmd", code)       # the suite's launcher, not the desk's own
        self.assertLess(ps.index('Ok "DamIT Desk (open: $Prefix\\open-damit-desk.cmd'), ps.index("# 5b. DamIT Desk shortcuts"))
        self.assertIn('$rec += "  DamIT Desk shortcut           $dskMade"', ps)
        self.assertIn("the shortcuts 'DamIT Desk' and 'DamIT Desk (North Dakota)' are ", ps)
        # the closing text names the folders of the shortcuts that were made, and counts those that were not
        closing = ps[ps.index("Say $(if ($Fail) {"):]
        self.assertIn('$dskIn = @($DeskShortcuts | ForEach-Object { Split-Path -Parent "$_" } | Select-Object -Unique)', closing)
        self.assertIn("are in \" + ($dskIn -join ' and in ') + '.')", closing)
        self.assertNotIn("on the Desktop and in the Start menu", closing)
        self.assertIn('if ($DeskNotMade) { $NotMade += "$DeskNotMade DamIT Desk shortcut(s)" }', closing)


def ps_code(text):
    """PowerShell source with its comments and strings blanked out (the code inside "$( )" goes with its string),
    so that operators can be looked for in what is left. A rough reader, enough for install-all-windows.ps1."""
    def quoted(i):                      # the index just after the string that starts at i
        q, i = text[i], i + 1
        while i < len(text):
            c = text[i]
            if q == '"' and c == "`":
                i += 2
            elif c == q and text[i + 1:i + 2] == q:
                i += 2
            elif c == q:
                return i + 1
            elif q == '"' and text[i:i + 2] == "$(":
                i = code(i + 2, True)
            else:
                i += 1
        return i

    def code(i, sub=False, out=None):   # the index just after the ")" that ends a $( ), or the end of the text
        depth = 0
        while i < len(text):
            c, two = text[i], text[i:i + 2]
            if two == "<#":
                j = text.find("#>", i) + 2
            elif c == "#" and (i == 0 or text[i - 1] in " \t\n({;,|"):
                j = text.find("\n", i) if "\n" in text[i:] else len(text)
            elif two in ("@'", '@"') and text[i + 2:i + 3] == "\n":
                j = text.index("\n" + two[1] + "@", i) + 3
            elif c in "'\"":
                j = quoted(i)
            else:
                if sub and c == "(":
                    depth += 1
                elif sub and c == ")":
                    if depth == 0:
                        return i + 1
                    depth -= 1
                if out is not None:
                    out.append(c)
                i += 2 if c == "`" else 1
                continue
            if out is not None:
                out.append(re.sub(r"[^\n]", " ", text[i:j]))
            i = j
        return i
    out = []
    code(0, out=out)
    return "".join(out)


class TestWindowsScriptText(unittest.TestCase):
    """install-all-windows.ps1 runs on Windows PowerShell 5.1. That reads a script without a BOM as ANSI, so the file
    stays plain ASCII with LF line ends; and it has none of PowerShell 7's operators, which pwsh's own parser (the one
    test_powershell_scripts_parse uses, where pwsh is installed) accepts without a word."""

    def test_plain_ascii_lf_no_bom(self):
        with open(os.path.join(SI, "install-all-windows.ps1"), "rb") as fh:
            raw = fh.read()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), "a BOM")
        self.assertNotIn(b"\r", raw)
        raw.decode("ascii")
        self.assertTrue(raw.endswith(b"\n"))

    def test_no_powershell_7_only_syntax_and_balanced_brackets(self):
        code = ps_code(slurp(SI, "install-all-windows.ps1"))
        self.assertNotIn("Write-Host", ps_code('"a $(Write-Host \')\') b" # Write-Host\n<# Write-Host #>'))   # the reader itself
        self.assertIn("function Make-DeskShortcut", code)
        for pat, what in ((r"\?\?", "??"), (r"\?\.", "?."), (r"&&", "&&"), (r"\|\|", "||"), (r"-Parallel\b", "-Parallel"),
                          (r"\s\?\s[^\n]*\s:\s", "a ternary")):
            for n, line in enumerate(code.splitlines(), 1):
                self.assertNotRegex(line, pat, "line %d: %s is PowerShell 7 only" % (n, what))
        pairs, stack = {")": "(", "}": "{", "]": "["}, []
        for n, line in enumerate(code.splitlines(), 1):
            for c in line:
                if c in "({[":
                    stack.append((c, n))
                elif c in pairs:
                    self.assertTrue(stack and stack[-1][0] == pairs[c], "line %d: %s closes nothing" % (n, c))
                    stack.pop()
        self.assertEqual(stack, [], "never closed")


if __name__ == "__main__":
    unittest.main()
