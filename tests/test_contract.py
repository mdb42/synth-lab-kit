"""The output contract every command keeps: exit codes 0/1/2 and the --json envelope."""

import contextlib
import io
import json
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

from helpers import TmpCase

from slk import __version__
from slk.cli import main
from slk.findings import SCHEMA_VERSION

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "example-step"
ENVELOPE = ["schema_version", "command", "version", "ok", "counts", "findings"]
FINDING = {"level", "rule", "message", "file", "line"}


class Contract(TmpCase):
    def setUp(self):
        super().setUp()
        (self.root / ".git").mkdir()
        self.step = self.root / "example-step"
        shutil.copytree(EXAMPLE, self.step)

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def envelope(self, command, *args, code=0):
        c, out, _ = self.cli(command, *args, "--json")
        self.assertEqual(c, code, out)
        doc = json.loads(out)
        for k in ENVELOPE:
            self.assertIn(k, doc)
        self.assertEqual((doc["schema_version"], doc["command"], doc["version"]), (SCHEMA_VERSION, command,
                                                                                  __version__))
        self.assertEqual(set(doc["counts"]), {"error", "warning", "note"})
        self.assertEqual(doc["ok"], doc["counts"]["error"] == 0)
        for f in doc["findings"]:
            self.assertEqual(set(f), FINDING)
            self.assertIn(f["level"], ("error", "warning", "note"))
            self.assertNotIn("\\", f["file"] or "")
        return doc

    def test_every_command_has_the_envelope(self):
        doc = self.envelope("check", str(self.step))
        self.assertEqual((doc["mode"], doc["root"]), ("step", str(self.step.resolve())))
        self.assertEqual(self.envelope("check", "--drafts", str(self.step / "handin-drafts.md"))["mode"], "drafts")
        self.assertEqual(self.envelope("check", "--text", str(self.step / "README.md"))["mode"], "text")
        doc = self.envelope("stage", str(self.step), "--out", str(self.root / "out"))
        self.assertEqual(len(doc["files"]), 5)
        self.assertEqual(doc["out"], doc["root"])
        doc = self.envelope("verify", str(self.step / "SHA256SUMS"))
        self.assertEqual(doc["files"][0]["status"], "server")
        self.assertEqual(self.envelope("credit", str(self.step))["subject"], "analysis")
        self.assertEqual(self.envelope("init", str(self.root / "NEW"))["created"][0], "slk.toml")
        cfg = self.root / "cfg.toml"
        with mock.patch.dict(os.environ, {"SLK_CONFIG": str(cfg)}):
            self.assertFalse(self.envelope("config")["exists"])
            cfg.write_text("[scan\n", encoding="utf-8")
            doc = self.envelope("config", code=1)
            self.assertEqual(doc["findings"][0]["rule"], "PD9")

    def test_errors_exit_1(self):
        with (self.step / "run.log").open("a", encoding="utf-8") as fh:
            fh.write("from /home/jdoe/x\n")
        doc = self.envelope("check", str(self.step), code=1)
        self.assertFalse(doc["ok"])
        self.assertEqual(self.cli("check", str(self.step))[0], 1)

    def test_usage_problems_exit_2(self):
        cases = [("check", str(self.root / "missing")),
                 ("check", "--text", str(self.root / "missing.md")),
                 ("stage", str(self.root / "missing")),
                 ("verify", str(self.root / "missing.json")),
                 ("credit", str(self.root)),
                 ("init", str(self.step))]
        for args in cases:
            code, out, err = self.cli(*args)
            self.assertEqual(code, 2, args)
            self.assertTrue(err.strip(), args)
            code, out, _ = self.cli(*args, "--json")
            self.assertEqual(code, 2, args)
            doc = json.loads(out)
            self.assertFalse(doc["ok"])
            self.assertTrue(doc["error"])

    def test_broken_manifest_is_a_usage_problem(self):
        (self.step / "slk.toml").write_text("[stage\n", encoding="utf-8")
        code, _, err = self.cli("check", str(self.step))
        self.assertEqual(code, 2)
        self.assertIn("could not be read", err)

    def test_stage_into_a_non_empty_folder(self):
        self.write("keep.txt", "x", self.root / "out")
        self.assertEqual(self.cli("stage", str(self.step), "--out", str(self.root / "out"))[0], 2)


if __name__ == "__main__":
    unittest.main()
