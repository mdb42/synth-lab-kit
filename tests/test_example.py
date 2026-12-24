"""The quickstart's walk-through on examples/example-step, and what breaks it."""

import contextlib
import io
import json
import shutil
import unittest
from pathlib import Path

from helpers import TmpCase

from slk import drafts
from slk.cli import main
from slk.stage import stage

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "example-step"


class Example(TmpCase):
    def setUp(self):
        super().setUp()
        (self.root / ".git").mkdir()  # a repository root, so manifest and credit lookups stop here
        self.step = self.root / "example-step"
        shutil.copytree(EXAMPLE, self.step)

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(list(args))
        return code, out.getvalue()

    def test_check_is_clean(self):
        code, text = self.cli("check", str(self.step))
        self.assertEqual(code, 0, text)
        self.assertIn("checked the 5 files", text)

    def test_stage(self):
        r = stage(self.step, self.root / "out")
        self.assertEqual(sorted(p for p, _ in r.files),
                         ["README.md", "cooling.py", "inputs.json", "result.json", "run.log"])
        self.assertIn(("handin-drafts.md", "excluded in slk.toml"), r.left_out)
        self.assertIn(("sources/brew-kettle-2031.pdf", ".pdf files never go in"), r.left_out)
        self.assertFalse([f for f in r.findings if f.level == "error"], r.findings)
        self.assertFalse((r.out / "slk.toml").exists())

    def test_example_upload_answer_verifies_clean(self):
        answer = EXAMPLE.parent / "example-upload-answer.json"
        target = self.root / "written-SHA256SUMS"
        code, text = self.cli("verify", str(answer), str(self.step), f"--write={target}", "--json")
        doc = json.loads(text)
        self.assertEqual(code, 0, text)
        self.assertTrue(doc["complete"], text)
        self.assertEqual(doc["counts"], {"error": 0, "warning": 0, "note": 3}, text)
        self.assertIsNone(doc["prefix"])  # the platform's manifest paths are already relative
        self.assertEqual(target.read_bytes(), (EXAMPLE / "SHA256SUMS").read_bytes())  # the example's list
        self.assertFalse((EXAMPLE / "example-upload-answer.json").exists())  # outside the step folder

    def test_drafts_and_credit(self):
        code, text = self.cli("check", "--drafts", str(self.step / "handin-drafts.md"))
        self.assertEqual(code, 0, text)
        self.assertNotIn("WARNING", text)
        c = drafts.find_credit(self.step)
        self.assertTrue(c.sentence().endswith("did not write or verify the analysis"))

    def test_edited_script_makes_the_output_stale(self):
        p = self.step / "cooling.py"
        p.write_bytes(p.read_bytes() + b"# edited after the run\n")
        code, text = self.cli("check", str(self.step))
        self.assertEqual(code, 1)
        self.assertIn("PV2", text)

    def test_edited_input_makes_the_output_stale(self):
        p = self.step / "inputs.json"
        p.write_bytes(p.read_bytes().replace(b"85.0", b"85.1"))
        code, text = self.cli("check", str(self.step))
        self.assertEqual(code, 1)
        self.assertIn("PV1", text)

    def test_home_path_and_step_string(self):
        with (self.step / "run.log").open("a", encoding="utf-8") as fh:
            fh.write("warning from /home/jdoe/.venv/lib/x.py\n")
        with (self.step / "README.md").open("a", encoding="utf-8") as fh:
            fh.write("Run on mug-lab-node-2.\n")
        code, text = self.cli("check", str(self.step))
        self.assertEqual(code, 1)
        self.assertEqual(text.count("PD1"), 2, text)

    def test_drafts_voice(self):
        p = self.step / "handin-drafts.md"
        p.write_text(p.read_text(encoding="utf-8").replace("one question for the ledger owner",
                                                           "I have one question for you"), encoding="utf-8")
        code, text = self.cli("check", "--drafts", str(p))
        self.assertIn("CR4", text)


if __name__ == "__main__":
    unittest.main()
