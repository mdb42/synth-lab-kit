"""slk init: a new step folder."""

import contextlib
import io
import json
import tomllib
import unittest

from helpers import TmpCase

from slk import drafts, scaffold
from slk.cli import main
from slk.findings import UsageError
from slk.manifest import load_file
from slk.stage import check_step

CREDIT = ('[credit]\nline = "I, A. Example (@a-example), read and approved these texts; I did not write or verify '
          'the {subject}"\nsubject = "analysis"\nnames = ["A. Example", "@a-example"]\n')


class Init(TmpCase):
    def setUp(self):
        super().setUp()
        (self.root / ".git").mkdir()

    def test_files_and_their_shape(self):
        self.write("slk.toml", CREDIT)
        step = self.root / "ledger" / "NEW-STEP"
        written = scaffold.init(step)
        self.assertEqual([p.name for p in written], ["slk.toml", "README.md", "handin-drafts.md"])
        with (step / "slk.toml").open("rb") as fh:
            tomllib.load(fh)  # parses
        m = load_file(step / "slk.toml")
        self.assertIn("handin-drafts.md", m.exclude)
        readme = (step / "README.md").read_text(encoding="utf-8")
        for heading in ("# NEW-STEP", "## Status", "## Files", "## Replay", "## Reviews", "## AI use"):
            self.assertIn(heading, readme)
        d = (step / "handin-drafts.md").read_text(encoding="utf-8")
        self.assertTrue(d.startswith("aiModels:"))
        sec = drafts.sections(d)
        self.assertEqual(set(sec), {"aiuse", "note"})
        self.assertIn("I did not write or verify the analysis.", sec["aiuse"][1])
        fs = drafts.check_drafts(d, "handin-drafts.md", drafts.find_credit(step))
        self.assertEqual([f for f in fs if f.level != "note"], [])
        self.assertTrue(all(b"\r" not in p.read_bytes() for p in written))

    def test_stage_leaves_out_the_drafts_and_checksum_lists(self):
        step = self.root / "S"
        scaffold.init(step)
        self.write("run.py", "print(1)\n", step)
        self.write("SHA256SUMS", "x\n", step)
        self.write("first-upload-SHA256SUMS", "x\n", step)
        fs = check_step(step, load_file(step / "slk.toml"))
        ck = next(f for f in fs if f.rule == "CK1")
        self.assertIn("checked the 2 files", ck.message)  # README.md and run.py

    def test_without_credit_table(self):
        step = self.root / "S"
        scaffold.init(step)
        self.assertIn("slk credit", (step / "handin-drafts.md").read_text(encoding="utf-8"))

    def test_refuses_to_overwrite_and_writes_nothing(self):
        step = self.root / "S"
        self.write("README.md", "mine\n", step)
        with self.assertRaises(UsageError):
            scaffold.init(step)
        self.assertEqual(sorted(p.name for p in step.iterdir()), ["README.md"])
        self.assertEqual((step / "README.md").read_text(encoding="utf-8"), "mine\n")

    def test_gaps_left_from_the_templates_warn_until_filled(self):
        self.write("slk.toml", CREDIT)
        step = self.root / "S"
        scaffold.init(step)
        fs = check_step(step, load_file(step / "slk.toml"))
        gaps = sorted({(f.file, f.level) for f in fs if f.rule == "IN1"})
        self.assertEqual(gaps, [("README.md", "warning"), ("handin-drafts.md", "warning")])
        self.write("README.md", "# S: a filled title\n\nThe step asks for k. Files: step-plan-snapshot-v<N>.txt\n"
                                "<!-- a comment --> and a formula x < y > z.\n", step)
        self.write("handin-drafts.md", "aiModels: []\n\n## aiUse\n\nModel X did it.\n\n## note\n\nDone.\n", step)
        fs = check_step(step, load_file(step / "slk.toml"))
        self.assertNotIn("IN1", [f.rule for f in fs])

    def test_a_declared_output_that_does_not_exist_warns(self):
        step = self.root / "S"
        scaffold.init(step)
        self.write("slk.toml", '[lock]\nrequired = false\nreason = "standard library only"\n'
                               '[provenance]\noutputs = ["result.json"]\n', step)
        fs = check_step(step, load_file(step / "slk.toml"))
        self.assertEqual([f.level for f in fs if f.rule == "PV8"], ["warning"])
        self.write("result.json", '{"code_sha256": "%s", "environment": {}}\n' % ("0" * 64), step)
        fs = check_step(step, load_file(step / "slk.toml"))
        self.assertNotIn("PV8", [f.rule for f in fs])
        (step / "result.json").unlink()
        self.write("slk.toml", '[lock]\nrequired = false\nreason = "standard library only"\n', step)
        fs = check_step(step, load_file(step / "slk.toml"))  # outputs not set: nothing is expected
        self.assertNotIn("PV8", [f.rule for f in fs])

    def test_cli(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["init", str(self.root / "S"), "--json"]), 0)
            doc = json.loads(out.getvalue())
            self.assertEqual(doc["created"], ["slk.toml", "README.md", "handin-drafts.md"])
            self.assertEqual(main(["init", str(self.root / "S")]), 2)


if __name__ == "__main__":
    unittest.main()
