import os
import subprocess
import sys
import unittest
from pathlib import Path

from helpers import TmpCase, sha

from slk.stage import stage

SCRIPT = b"print(1)\n"


class Stage(TmpCase):
    def make_step(self, manifest: str | None = None) -> Path:
        step = self.root / "ledger" / "STEP"
        self.write("ledger/requirements-lock.txt", "numpy==2.5.1\n")
        self.write("run.py", SCRIPT, step)
        self.write("out.json", {"code_sha256": sha(SCRIPT), "environment": {}}, step)
        self.write("README.md", "# Step\n", step)
        self.write("__pycache__/run.cpython-314.pyc", b"\0", step)
        self.write("sources/paper.pdf", b"%PDF", step)
        self.write("scratch/notes.txt", "draft\n", step)
        if manifest:
            self.write("slk.toml", manifest, step)
        return step

    def test_default_stage_is_clean_and_finds_lock(self):
        step = self.make_step()
        r = stage(step, self.root / "out")
        names = [p for p, _ in r.files]
        self.assertIn("requirements-lock.txt", names)
        self.assertNotIn("sources/paper.pdf", names)
        self.assertFalse(any("__pycache__" in p for p in names))
        self.assertIn("scratch/notes.txt", names)
        self.assertIn(("sources/paper.pdf", ".pdf files never go in"), r.left_out)
        self.assertFalse([f for f in r.findings if f.level == "error"], r.findings)

    def test_manifest_include_exclude_and_reason(self):
        step = self.make_step('[stage]\ninclude = ["*.py", "*.json", "README.md", "scratch/**"]\n'
                              'exclude = ["scratch/**"]\n[lock]\nrequired = false\nreason = "stdlib only"\n')
        r = stage(step, self.root / "out")
        self.assertEqual(sorted(p for p, _ in r.files), ["README.md", "out.json", "run.py"])
        self.assertIn("LK0", [f.rule for f in r.findings])
        self.assertIn(("scratch/notes.txt", "excluded in slk.toml"), r.left_out)

    def test_extra_files(self):
        step = self.make_step('[stage]\nextra = [{ from = "../requirements-lock.txt", as = "env/lock.txt" }]\n'
                              '[lock]\nfile = "env/lock.txt"\n')
        r = stage(step, self.root / "out")
        self.assertIn("env/lock.txt", [p for p, _ in r.files])
        self.assertFalse([f for f in r.findings if f.level == "error"])

    def test_refuses_non_empty_out(self):
        step = self.make_step()
        self.write("x.txt", "keep", self.root / "out")
        with self.assertRaises(SystemExit):
            stage(step, self.root / "out")

    @staticmethod
    def env(src: str) -> dict:
        e = {"PYTHONPATH": src, "SLK_CONFIG": ""}
        if os.name == "nt":
            e["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "C:\\Windows")
        return e

    def test_cli_exit_codes(self):
        step = self.make_step()
        env_src = str(Path(__file__).resolve().parents[1] / "src")
        ok = subprocess.run([sys.executable, "-m", "slk", "stage", str(step), "--out", str(self.root / "o1")],
                            capture_output=True, text=True, env=self.env(env_src))
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.write("README.md", "ran in /home/someone/x\n", step)
        bad = subprocess.run([sys.executable, "-m", "slk", "stage", str(step), "--out", str(self.root / "o2")],
                             capture_output=True, text=True, env=self.env(env_src))
        self.assertEqual(bad.returncode, 1, bad.stdout)
        self.assertIn("NOT READY", bad.stdout)


if __name__ == "__main__":
    unittest.main()
