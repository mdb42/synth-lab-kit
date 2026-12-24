"""The upload's stated rules (December 2026): accepted kinds, the 2 MB / 20 MB / 60-file limits, DECLARATION.json."""

import unittest

from helpers import TmpCase

from slk import checks
from slk.findings import ERROR, WARNING
from slk.manifest import load
from slk.stage import check_step, stage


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


if __name__ == "__main__":
    unittest.main()
