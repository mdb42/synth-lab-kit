import unittest
from unittest import mock

from helpers import TmpCase, sha

from slk import checks
from slk.findings import ERROR
from slk.manifest import Manifest, load_file
from slk.stage import run_checks

SCRIPT = b"print('hello')\n"


def good_output():
    return {"value": 1.5, "code_sha256": sha(SCRIPT), "environment": {"python": "3.14"}}


class Files(TmpCase):
    def test_clean_folder_passes(self):
        self.write("run.py", SCRIPT)
        self.write("out.json", good_output())
        self.write("requirements-lock.txt", "numpy==2.5.1\n")
        fs = run_checks(self.root, Manifest())
        self.assertFalse([f for f in fs if f.level == ERROR], fs)

    def test_cache_binary_pdf_and_size(self):
        self.write("__pycache__/run.cpython-314.pyc", b"\0\1")
        self.write("paper.pdf", b"%PDF-1.7")
        self.write("data.bin.txt", b"abc\0def")
        self.write("big.txt", "x" * (checks.MAX_FILE + 1))
        rules = self.rules(checks.check_files(self.root))
        self.assertIn("EX1", rules)
        self.assertEqual(rules.count("TY1"), 2)
        self.assertIn("SZ1", rules)

    def test_too_many_files_is_a_warning(self):
        for i in range(61):
            self.write(f"f{i}.txt", "x")
        self.assertIn("SZ3", self.rules(checks.check_files(self.root)))

    def test_lock(self):
        self.write("a.txt", "x")
        self.assertEqual(self.rules(checks.check_lock(self.root, Manifest())), ["LK1"])
        self.assertEqual(self.rules(checks.check_lock(self.root, Manifest(lock_required=False))), ["LK2"])
        m = Manifest(lock_required=False, lock_reason="standard library only")
        self.assertEqual(self.rules(checks.check_lock(self.root, m)), ["LK0"])

    def test_lock_message_without_a_manifest_points_to_the_steps(self):
        self.write("a.txt", "x")
        [f] = checks.check_lock(self.root, Manifest())  # no slk.toml used: a staged folder
        self.assertIn("--manifest STEP/slk.toml", f.message)
        self.write("slk.toml", "[stage]\n")
        [f] = checks.check_lock(self.root, load_file(self.root / "slk.toml"))
        self.assertIn("set lock.required = false with a reason in slk.toml", f.message)
        self.assertNotIn("--manifest", f.message)


class Personal(TmpCase):
    def scan(self, text, m=None):
        with mock.patch("socket.gethostname", return_value="BENCH-7731"), \
             mock.patch("getpass.getuser", return_value="qwertz"):
            return self.rules(checks.scan_text(text, "x", m or Manifest()))

    def test_home_paths_machine_email(self):
        self.assertEqual(self.scan('"executable": "/home/qq/run/.venv/bin/python"'), ["PD1"])
        self.assertEqual(self.scan(r"C:\Users\someone\data"), ["PD1"])
        self.assertEqual(self.scan("ran on DESKTOP-AB12CD3"), ["PD1"])
        self.assertEqual(self.scan("write to a.b@example.org"), ["PD1"])

    def test_one_finding_per_detail(self):
        self.assertEqual(self.scan("/home/qwertz/run"), ["PD1"])

    def test_this_machine_and_user(self):
        self.assertEqual(self.scan("host BENCH-7731 done"), ["PD1"])
        self.assertEqual(self.scan("owner qwertz"), ["PD1"])
        self.assertEqual(self.scan("qwertzuiop is a longer word"), [])

    def test_allow_and_extra(self):
        m = Manifest(personal_allow=["authors@example.org"], personal_extra=["lab-node-3"])
        self.assertEqual(self.scan("contact authors@example.org", m), [])
        self.assertEqual(self.scan("ran on lab-node-3", m), ["PD1"])

    def test_keys(self):
        self.assertEqual(self.scan("api_key = abcdefgh12345678"), ["KY1"])
        self.assertEqual(self.scan("-----BEGIN RSA PRIVATE KEY-----"), ["KY1"])

    def test_plain_science_is_clean(self):
        self.assertEqual(self.scan("E_h = 27.211386245988 eV at T = 298.15 K; see Table 2, p. 11"), [])

    def test_hits_are_masked(self):
        with mock.patch("socket.gethostname", return_value="x"), mock.patch("getpass.getuser", return_value="x"):
            f = checks.scan_text("/home/averylongname/x", "x", Manifest())[0]
        self.assertNotIn("averylongname", f.message)


class Seal(TmpCase):
    def test_forbidden_keys_and_patterns(self):
        m = Manifest(forbidden_keys=["eigenvalues"], forbidden_patterns=[r"occupation\s*="])
        self.write("out.json", {"a": {"eigenvalues": [1, 2]}})
        self.write("README.md", "The occupation = 0.3 here\n")
        self.write("one.json", '{"x": {"eigenvalues": [1]}}')
        fs = checks.check_contents(self.root, m)
        sl = [f for f in fs if f.rule == "SL1"]
        self.assertEqual(sorted({f.file for f in sl}), ["README.md", "one.json", "out.json"])

    def test_keys_only_in_json(self):
        m = Manifest(forbidden_keys=["T_ii"])
        self.write("run.py", 'out["T_ii"] = value\n')
        self.write("out.json", {"T_ii": 1})
        files = {f.file for f in checks.check_contents(self.root, m) if f.rule == "SL1"}
        self.assertEqual(files, {"out.json"})

    def test_reminder_always_present(self):
        self.write("a.txt", "x")
        fs = run_checks(self.root, Manifest())
        self.assertIn("SL0", self.rules(fs))

    def test_bad_regex_reported(self):
        self.assertIn("SL9", self.rules(checks.seal_setup(Manifest(forbidden_patterns=["("]))))  # once per run


if __name__ == "__main__":
    unittest.main()
