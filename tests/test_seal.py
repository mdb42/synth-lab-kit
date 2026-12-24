"""[seal] state and allow, and CK1's count of the files stage adds."""

import unittest

from helpers import TmpCase, sha

from slk import checks
from slk.manifest import Manifest, load_file
from slk.stage import check_step, run_checks


class SealState(TmpCase):
    def test_opened_keeps_the_record_and_stops_the_scan(self):
        self.write("slk.toml", '[seal]\nforbidden_keys = ["k_rate"]\nforbidden_patterns = ["0\\\\.04\\\\d+"]\n'
                               'state = "opened"\nopened = "2031-03-01"\n')
        m = load_file(self.root / "slk.toml")
        self.assertEqual(m.forbidden_patterns, ["0\\.04\\d+"])
        self.write("README.md", "k = 0.0417 per minute\n")
        self.write("out.json", '{"k_rate": 0.0417}')
        fs = run_checks(self.root, m)
        self.assertNotIn("SL1", self.rules(fs))
        sl0 = next(f for f in fs if f.rule == "SL0")
        self.assertIn("opened on 2031-03-01", sl0.message)

    def test_unknown_state_is_an_error(self):
        fs = checks.seal_setup(Manifest(seal_state="open"))
        self.assertEqual(self.rules(fs), ["SL8"])

    def test_sealed_is_the_default(self):
        self.write("README.md", "k = 0.0417\n")
        self.assertIn("SL1", self.rules(run_checks(self.root, Manifest(forbidden_patterns=[r"0\.04\d+"]))))


class SealAllow(TmpCase):
    PATTERN = [r"2\.4\d"]

    def m(self, *allow):
        return Manifest(forbidden_patterns=self.PATTERN, seal_allow=list(allow))

    def test_one_hit_allowed_with_reason(self):
        self.write("README.md", "The bond length 2.45 A of Table 1 is a geometry, not the reading.\nAlso 2.47.\n")
        m = self.m({"file": "README.md", "match": "bond length 2.45", "reason": "a bond length, not the reading"})
        fs = run_checks(self.root, m)
        self.assertEqual(sorted((f.rule, f.line) for f in fs if f.rule in ("SL1", "SL2")), [("SL1", 2), ("SL2", 1)])
        sl2 = next(f for f in fs if f.rule == "SL2")
        self.assertIn("a bond length, not the reading", sl2.message)

    def test_other_file_is_not_allowed(self):
        self.write("notes/README.md", "bond length 2.45\n")
        self.write("other.md", "bond length 2.45\n")
        m = self.m({"file": "README.md", "match": "bond length 2.45", "reason": "r"})
        fs = run_checks(self.root, m)
        self.assertEqual(sorted((f.rule, f.file.replace("\\", "/")) for f in fs if f.rule in ("SL1", "SL2")),
                         [("SL1", "other.md"), ("SL2", "notes/README.md")])

    def test_missing_reason_is_an_error_and_not_applied(self):
        self.write("README.md", "bond length 2.45\n")
        fs = run_checks(self.root, self.m({"file": "README.md", "match": "bond length 2.45"}))
        self.assertIn("SL8", self.rules(fs))
        self.assertIn("SL1", self.rules(fs))

    def test_stale_allowance_is_a_warning(self):
        self.write("README.md", "nothing sealed here\n")
        fs = run_checks(self.root, self.m({"file": "README.md", "match": "bond length 2.45", "reason": "r"}))
        self.assertIn("SL7", self.rules(fs))

    def test_text_mode_does_not_warn_stale(self):
        m = self.m({"file": "README.md", "match": "x", "reason": "r"})
        self.assertEqual(self.rules(checks.seal_setup(m)), [])

    def test_from_slk_toml(self):
        self.write("slk.toml", '[seal]\nforbidden_patterns = ["2\\\\.4\\\\d"]\n'
                               'allow = [{ file = "README.md", match = "bond length 2.45", reason = "a geometry" }]\n')
        m = load_file(self.root / "slk.toml")
        self.assertEqual(m.seal_allow[0]["reason"], "a geometry")


class CheckCountsWhatStageAdds(TmpCase):
    def test_ck1_counts_lock_and_extra(self):
        (self.root / ".git").mkdir()
        self.write("requirements-lock.txt", "numpy==2.5.1\n")
        self.write("other/input.json", '{"x": 1}')
        step = self.root / "ledger" / "S"
        self.write("run.py", "print(1)\n", step)
        self.write("out.json", {"code_sha256": sha(b"print(1)\n"), "environment": {}}, step)
        self.write("slk.toml", '[stage]\nextra = [{ from = "../../other/input.json", as = "inputs/input.json" }]\n',
                   step)
        fs = check_step(step, load_file(step / "slk.toml"))
        self.assertNotIn("LK1", self.rules(fs))
        ck = next(f for f in fs if f.rule == "CK1")
        self.assertIn("checked the 2 files", ck.message)
        self.assertIn("add 2", ck.message)
        self.assertIn("requirements-lock.txt", ck.message)
        self.assertIn("inputs/input.json", ck.message)


if __name__ == "__main__":
    unittest.main()
