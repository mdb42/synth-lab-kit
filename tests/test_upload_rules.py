"""The upload's stated rules (December 2026): accepted kinds, the 2 MB / 20 MB / 60-file limits, DECLARATION.json."""

import unittest

from helpers import TmpCase

from slk import checks, handin
from slk.findings import ERROR, NOTE, WARNING
from slk.manifest import Manifest, load
from slk.stage import check_step, run_checks, stage, upload_name_problem

LOCK_OFF = '[lock]\nrequired = false\nreason = "standard library only"\n'


class Kinds(TmpCase):
    def test_named_kinds_pass(self):
        for name in ("notes.txt", "run.log", "data.csv", "conf.yaml", "nb.ipynb", "r.md", "x.py", "LICENSE"):
            self.write(name, "text\n")
        self.assertNotIn("TY2", self.rules(checks.check_files(self.root)))

    def test_other_text_kind_is_a_warning(self):
        self.write("trace.dat", "1 2 3\n")
        fs = checks.check_files(self.root)
        self.assertEqual([(f.rule, f.level) for f in fs if f.rule.startswith("TY")], [("TY2", WARNING)])

    def test_refused_kind_is_not_also_ty2(self):
        self.write("a.zip", b"PK\3\4")
        self.assertEqual([f.rule for f in checks.check_files(self.root) if f.rule.startswith("TY")], ["TY1"])


class Sizes(TmpCase):
    def test_between_decimal_and_binary_megabytes_is_a_warning(self):
        self.write("big.txt", "x" * (checks.MAX_FILE_DECIMAL + 1))
        fs = checks.check_files(self.root)
        self.assertEqual([(f.rule, f.level) for f in fs if f.rule.startswith("SZ")], [("SZ4", WARNING)])

    def test_at_the_decimal_limit_is_clean(self):
        self.write("big.txt", "x" * checks.MAX_FILE_DECIMAL)
        self.assertFalse([f for f in checks.check_files(self.root) if f.rule.startswith("SZ")])

    def test_over_the_binary_limit_is_an_error(self):
        self.write("big.txt", "x" * (checks.MAX_FILE + 1))
        fs = checks.check_files(self.root)
        self.assertEqual([(f.rule, f.level) for f in fs if f.rule.startswith("SZ")], [("SZ1", ERROR)])

    def test_total_between_readings_is_a_warning(self):
        fs = checks.total_findings(checks.MAX_TOTAL_DECIMAL + 1, 3)
        self.assertEqual([(f.rule, f.level) for f in fs], [("SZ4", WARNING)])
        self.assertEqual([f.rule for f in checks.total_findings(checks.MAX_TOTAL + 1, 61)], ["SZ2", "SZ3"])



class Declaration(TmpCase):
    def test_stage_leaves_it_out_and_check_on_a_folder_errs(self):
        step = self.root / "s"
        self.write("slk.toml", LOCK_OFF, step)
        self.write("run.py", "print(1)\n", step)
        self.write("DECLARATION.json", {"choices": []}, step)
        r = stage(step, self.root / "out")
        self.assertNotIn("DECLARATION.json", [p for p, _ in r.files])
        self.assertIn("DECLARATION.json", [p for p, _ in r.left_out])
        self.assertNotIn("DC1", self.rules(check_step(step, load(step))))
        self.write("DECLARATION.json", {"choices": []}, r.out)
        fs = run_checks(r.out, load(step))
        self.assertEqual([(f.rule, f.level) for f in fs if f.rule == "DC1"], [("DC1", ERROR)])

    def test_never_an_upload_name(self):
        self.assertIsNotNone(upload_name_problem("DECLARATION.json"))
        self.assertIsNone(upload_name_problem("inputs/declaration-notes.md"))


class Results(TmpCase):
    def test_platform_definition(self):
        for name in ("run.py", "nb.ipynb", "a.js", "go.sh", "pyproject.toml", "replay.yaml", "requirements-lock.txt"):
            self.assertFalse(handin.is_result(name), name)
        for name in ("README.md", "inputs.json", "run.log", "x.err", "data.csv", "plot.png", "notes",
                     "out/run.py", "results/conf.toml", "output/a.yml"):
            self.assertTrue(handin.is_result(name), name)

    def test_note_counts_results(self):
        fs = handin.check_handin(["run.py", "README.md", "result.json"], Manifest())
        dc0 = [f for f in fs if f.rule == "DC0"]
        self.assertEqual(len(dc0), 1)
        self.assertEqual(dc0[0].level, NOTE)
        self.assertIn("2 of 3 files", dc0[0].message)

    def test_code_only_has_no_note(self):
        self.assertNotIn("DC0", self.rules(handin.check_handin(["run.py", "requirements.txt"], Manifest())))


class FilesCheck(TmpCase):
    def fl1(self, names, m=None):
        return [f for f in handin.check_handin(names, m or Manifest()) if f.rule == "FL1"]

    def test_complete_hand_in_is_clean(self):
        self.assertEqual(self.fl1(["run.py", "requirements-lock.txt", "result.json", "run.log"]), [])

    def test_missing_log_and_environment(self):
        [f] = self.fl1(["run.py", "result.json"])
        self.assertEqual(f.level, WARNING)
        self.assertIn("environment", f.message)
        self.assertIn("a log", f.message)
        self.assertNotIn("outputs (", f.message)
        self.assertNotIn("; outputs;", f.message)

    def test_lock_off_with_reason_counts_as_environment(self):
        m = Manifest(lock_required=False, lock_reason="standard library only")
        self.assertEqual(self.fl1(["run.py", "result.json", "run.log"], m), [])

    def test_declared_outputs_must_be_there(self):
        m = Manifest(outputs=["result.json"], outputs_explicit=True)
        [f] = self.fl1(["run.py", "requirements.txt", "inputs.json", "run.log"], m)
        self.assertIn("lacks outputs (a file matching [provenance] outputs)", f.message)

    def test_no_code_no_check(self):
        self.assertEqual(self.fl1(["README.md", "inputs.json"]), [])


if __name__ == "__main__":
    unittest.main()
