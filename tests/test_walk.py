"""Regression tests from the second real use (docs/evidence.md): the walk, check on a step folder, --text."""

import contextlib
import io
import os
import unittest
from unittest import mock

from helpers import TmpCase, sha

from slk import checks
from slk.cli import main
from slk.manifest import Manifest
from slk.stage import stage

SCRIPT = b"print(1)\n"


class Walk(TmpCase):
    def make_step(self, manifest="[lock]\nrequired = false\nreason = \"stdlib only\"\n"):
        step = self.root / "STEP"
        self.write("run.py", SCRIPT, step)
        self.write("out.json", {"code_sha256": sha(SCRIPT), "environment": {}}, step)
        self.write(".venv/pyvenv.cfg", "home = /usr/bin\n", step)
        self.write(".venv/bin/python", b"\0ELF", step)
        self.write(".venv/lib/site.py", "x\n", step)
        self.write("__pycache__/run.cpython-314.pyc", b"\0", step)
        if manifest is not None:
            self.write("slk.toml", manifest, step)
        return step

    def test_unstatable_venv_entries_never_touched(self):
        # Issue 1: Linux symlinks in a WSL-made venv raise WinError 1920 when stat'ed from Windows. Simulate that
        # for everything under .venv, and one unreadable file outside it.
        step = self.make_step()
        self.write("odd.txt", "x", step)
        seen = []
        real = checks._lstat

        def fake(entry):
            seen.append(entry.path)
            if ".venv" in entry.path or entry.name == "odd.txt":
                raise OSError(22, "The file cannot be accessed by the system")
            return real(entry)

        with mock.patch.object(checks, "_lstat", fake):
            r = stage(step, self.root / "out")
            fs = checks.check_files(step)
        self.assertFalse([p for p in seen if ".venv" in p], "the venv was entered or stat'ed")
        self.assertIn((".venv/", "virtualenv, cache or tool folder, not entered"), r.left_out)
        self.assertTrue(any(p == "odd.txt" and w.startswith("unreadable") for p, w in r.left_out), r.left_out)
        self.assertEqual(sorted(p for p, _ in r.files), ["out.json", "run.py"])
        self.assertIn(("EX2", "odd.txt"), [(f.rule, f.file) for f in fs])

    def test_real_symlinks_not_followed(self):
        step = self.make_step()
        try:
            os.symlink(step / "run.py", step / "link.py")
            os.symlink(step / ".venv" / "lib", step / ".venv" / "lib64", target_is_directory=True)
            os.symlink(step / ".venv", step / "envlink", target_is_directory=True)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlinks not available here: {e}")
        r = stage(step, self.root / "out")
        self.assertEqual(sorted(p for p, _ in r.files), ["out.json", "run.py"])
        self.assertIn(("link.py", "a link; links are never followed"), r.left_out)
        self.assertIn(("envlink", "a link; links are never followed"), r.left_out)
        os.remove(step / "slk.toml")
        rules = [(f.rule, f.file) for f in checks.check_files(step)]
        self.assertIn(("EX2", "link.py"), rules)

    def test_env_found_by_marker_not_name(self):
        step = self.make_step()
        self.write("env/pyvenv.cfg", "home = /usr/bin\n", step)
        self.write("env/lib/a.py", "x\n", step)
        self.write("configs/env/settings.txt", "a = 1\n", step)  # an ordinary folder that happens to be named env
        names = [p for p, _ in stage(step, self.root / "out").files]
        self.assertNotIn("env/lib/a.py", names)
        self.assertIn("configs/env/settings.txt", names)

    def test_check_plain_folder_reports_venv_once(self):
        # Issue 2: one EX1 for the venv, not one per file inside it.
        step = self.make_step(manifest=None)
        for i in range(200):
            self.write(f".venv/lib/pkg/m{i}.py", "x\n", step)
        ex1 = [f.file for f in checks.check_files(step) if f.rule == "EX1"]
        self.assertEqual(sorted(ex1), [".venv/", "__pycache__/"])

    def test_heavy_generated_folders_not_entered(self):
        # A VS Code test download, build leftovers and other version-control folders are never entered.
        step = self.make_step()
        heavy = [".vscode-test", "pkg.egg-info", ".eggs", ".hypothesis", ".direnv", ".hg", ".svn", "node_modules",
                 ".git"]
        for d in heavy:
            self.write(f"{d}/deep/inner/file.txt", "x\n", step)
        entered = []
        real = os.scandir

        def spy(path="."):
            entered.append(str(path))
            return real(path)

        with mock.patch.object(checks.os, "scandir", spy):
            w = checks.walk(step)
        self.assertFalse([p for p in entered if any(d in p for d in heavy)], entered)
        self.assertTrue({d + "/" for d in heavy} <= set(w.never), w.never)
        r = stage(step, self.root / "out")
        self.assertEqual(sorted(p for p, _ in r.files), ["out.json", "run.py"])
        # A file merely named like one of these folders is still handed in.
        self.write("node_modules", "a file, not a folder\n", self.root / "plain")
        self.assertEqual([p.name for p in checks.walk(self.root / "plain").files], ["node_modules"])

    def test_check_step_folder_applies_stage_rules(self):
        # Issue 2: `check` on a raw step folder reports on what stage would hand in.
        step = self.make_step()
        self.write("sources/paper.pdf", b"%PDF", step)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["check", str(step)])
        text = out.getvalue()
        self.assertEqual(code, 0, text)
        self.assertNotIn("EX1", text)
        self.assertNotIn("TY1", text)
        self.assertIn("CK1", text)
        self.assertIn("checked the 2 files", text)


class TextManifest(TmpCase):
    def setUp(self):
        super().setUp()
        self.step = self.root / "STEP"
        self.write("slk.toml", '[seal]\nforbidden_patterns = ["occupation"]\n', self.step)
        self.write("notes/note.md", "The occupation is 0.3.\n", self.step)
        self.cwd = os.getcwd()
        os.chdir(self.root)

    def tearDown(self):
        os.chdir(self.cwd)
        super().tearDown()

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["check", *args])
        return code, out.getvalue()

    def test_text_finds_the_steps_manifest(self):
        # Issue 4: without --manifest the note was not scanned for the step's forbidden patterns.
        code, text = self.run_cli("--text", str(self.step / "notes" / "note.md"))
        self.assertEqual(code, 1, text)
        self.assertIn("SL1", text)
        self.assertIn("MF0", text)
        self.assertIn("STEP/slk.toml", text)

    def test_search_stops_at_repository_root(self):
        self.write("repo/.git/HEAD", "ref: refs/heads/main\n")
        self.write("repo/note.md", "The occupation is 0.3.\n")
        self.write("slk.toml", '[seal]\nforbidden_patterns = ["occupation"]\n')  # above the repository
        code, text = self.run_cli("--text", str(self.root / "repo" / "note.md"))
        self.assertEqual(code, 0, text)
        self.assertIn("no slk.toml found", text)

    def test_explicit_manifest_wins(self):
        self.write("other.toml", "[seal]\nforbidden_patterns = []\n")
        code, text = self.run_cli("--text", str(self.step / "notes" / "note.md"), "--manifest",
                                  str(self.root / "other.toml"))
        self.assertEqual(code, 0, text)
        self.assertIn("given with --manifest", text)


class Matching(unittest.TestCase):
    def test_never_dirs_only_for_folders(self):
        from pathlib import Path
        self.assertTrue(checks.is_never(Path("venv/x.py")))
        self.assertFalse(checks.is_never(Path("data/venv")))
        self.assertTrue(checks.is_never(Path("data/venv"), is_dir=True))


if __name__ == "__main__":
    unittest.main()
