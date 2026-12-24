"""The built-in detectors, the user config and slk.toml [scan]."""

import contextlib
import io
import json
import os
import unittest
from unittest import mock

from helpers import TmpCase

from slk import checks, config
from slk.cli import main
from slk.manifest import Manifest, load_file


class UserConfigCase(TmpCase):
    """Runs with a fixed host and user name, and SLK_CONFIG pointing into the temp folder."""

    def setUp(self):
        super().setUp()
        self.cfg = self.root / "cfg" / "config.toml"
        patches = [mock.patch.dict(os.environ, {"SLK_CONFIG": str(self.cfg)}),
                   mock.patch("socket.gethostname", return_value="x"),
                   mock.patch("getpass.getuser", return_value="x")]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def scan(self, text, m=None):
        return self.rules(checks.scan_text(text, "f.txt", m or Manifest()))


class Detectors(UserConfigCase):
    def test_home_paths(self):
        for text in ("/home/jdoe/run", "/var/home/jdoe/run", "/Users/jdoe/Desktop", r"C:\Users\jdoe\x",
                     r'"C:\\Users\\jdoe\\x"', "d:/users/jdoe/x", "/mnt/c/Users/jdoe/x",
                     r"C:\Documents and Settings\jdoe\x"):
            self.assertEqual(self.scan(text), ["PD1"], text)

    def test_default_machine_names(self):
        for text in ("on DESKTOP-4F2KQ9Z", "on LAPTOP-AB12CD34", "on WIN-ABCDEF12345", "on janes-MacBook-Pro.local",
                     "host Jane-Does-iMac"):
            self.assertEqual(self.scan(text), ["PD1"], text)

    def test_email(self):
        self.assertEqual(self.scan("mail j.doe+lab@uni.example.edu"), ["PD1"])

    def test_token_shapes(self):
        for text in ("ghp_" + "a" * 36, "github_pat_" + "A1_" * 20, "xoxb-1234567890-abcdef", "AIza" + "B" * 35,
                     "hf_" + "c" * 34, "sk-ant-" + "d" * 30, "AKIA" + "E" * 16,
                     "eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0.SflKxwRJSMeKKF2QT4",
                     "https://x.blob.example/c?sv=2025&sig=abcdefghijklmnopqrstuvwxyz0123",
                     "Authorization: Bearer abcdefghijklmnopqrstuvwxyz"):
            self.assertIn("KY1", self.scan(text), text)

    def test_hashes_and_science_are_clean(self):
        for text in ("code_sha256: " + "ab" * 32, "commit " + "c" * 40, "E_h = 27.211386245988 eV",
                     "risk-assessment-of-the-proton-transfer-route", "see Table 2, p. 11; T = 298.15 K",
                     "WIN-1 and DESKTOP alone", "the tokens are counted"):
            self.assertEqual(self.scan(text), [], text)

    def test_short_hits_are_masked(self):
        self.cfg.parent.mkdir(parents=True)
        self.cfg.write_text('[scan]\nextra = ["jdoe7"]\n', encoding="utf-8")
        f = checks.scan_text("by jdoe7", "f.txt", Manifest())[0]
        self.assertNotIn("jdoe7", f.message)


class UserConfig(UserConfigCase):
    def write_cfg(self, text):
        self.cfg.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.write_text(text, encoding="utf-8")

    def test_extra_strings_are_words(self):
        self.write_cfg('[scan]\nextra = ["jdoe", "BENCH-PC"]\n')
        self.assertEqual(self.scan("owner jdoe"), ["PD1"])
        self.assertEqual(self.scan("ran on bench-pc today"), ["PD1"])
        self.assertEqual(self.scan("jdoes and jdoe2 are other words"), [])
        f = checks.scan_text("owner jdoe", "f.txt", Manifest())[0]
        self.assertIn("your user config", f.message)

    def test_patterns_and_allow(self):
        self.write_cfg('[scan]\npatterns = [\'lab-node-\\d+\']\nallow = ["me@lab.example.org"]\n')
        self.assertEqual(self.scan("on lab-node-12"), ["PD1"])
        self.assertEqual(self.scan("write to me@lab.example.org"), [])

    def test_older_table_name(self):
        self.write_cfg('[personal]\nextra = ["jdoe"]\n')
        self.assertEqual(self.scan("owner jdoe"), ["PD1"])

    def test_no_config_is_a_note(self):
        fs = checks.scan_setup(Manifest())
        self.assertEqual([(f.level, f.rule) for f in fs], [("note", "UC0")])
        self.assertIn("slk config --init", fs[0].message)

    def test_note_gives_counts_not_strings(self):
        self.write_cfg('[scan]\nextra = ["jdoe", "BENCH-PC"]\npatterns = ["x+"]\n')
        fs = checks.scan_setup(Manifest())
        self.assertIn("2 strings, 1 patterns", fs[0].message)
        self.assertNotIn("jdoe", fs[0].message)

    def test_broken_config_is_an_error(self):
        self.write_cfg("[scan\nextra = 1\n")
        self.assertIn("PD9", self.rules(checks.scan_setup(Manifest())))
        self.write_cfg('[scan]\npatterns = ["("]\n')
        self.assertIn("PD9", self.rules(checks.scan_setup(Manifest())))
        self.assertEqual(self.scan("a ( b"), [])  # the bad pattern is skipped, never raised

    def test_changes_are_picked_up(self):
        self.write_cfg('[scan]\nextra = ["alpha1"]\n')
        self.assertEqual(self.scan("alpha1 beta2"), ["PD1"])
        self.write_cfg('[scan]\nextra = ["alpha1", "beta2"]\n')
        os.utime(self.cfg, (1, 2))  # a different mtime, even on a coarse clock
        self.assertEqual(self.scan("alpha1 beta2"), ["PD1", "PD1"])

    def test_empty_env_means_none(self):
        with mock.patch.dict(os.environ, {"SLK_CONFIG": ""}):
            self.assertIsNone(config.default_path())
            self.assertIn("SLK_CONFIG is set but empty", checks.scan_setup(Manifest())[0].message)

    def test_default_locations(self):
        env = {k: v for k, v in os.environ.items() if k != "SLK_CONFIG"}
        with mock.patch.dict(os.environ, env, clear=True):
            p = config.default_path()
        self.assertEqual(p.parts[-2:], ("slk", "config.toml"))
        if os.name != "nt":
            with mock.patch.dict(os.environ, {**env, "XDG_CONFIG_HOME": "/xdg"}, clear=True):
                self.assertEqual(config.default_path().as_posix(), "/xdg/slk/config.toml")

    def test_cli_init_and_show(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["config", "--init"]), 0)
            self.assertEqual(main(["config", "--init"]), 0)
        text = out.getvalue()
        self.assertIn("wrote a template", text)
        self.assertIn("exists; left as it is", text)
        self.assertTrue(config.load_user(self.cfg).path)
        self.assertEqual(config.load_user(self.cfg).extra, [])


class ManifestScan(UserConfigCase):
    def test_scan_table_in_slk_toml(self):
        self.write("slk.toml", '[scan]\nextra = ["lab-node-3"]\npatterns = [\'run-\\d{4}-private\']\n'
                               'allow = ["authors@example.org"]\n')
        m = load_file(self.root / "slk.toml")
        self.assertEqual(self.scan("on lab-node-3", m), ["PD1"])
        self.assertEqual(self.scan("see run-2031-private", m), ["PD1"])
        self.assertEqual(self.scan("contact authors@example.org", m), [])
        f = checks.scan_text("on lab-node-3", "f.txt", m)[0]
        self.assertIn("slk.toml [scan]", f.message)

    def test_bad_manifest_pattern(self):
        self.assertIn("PD9", self.rules(checks.scan_setup(Manifest(personal_patterns=["["]))))


if __name__ == "__main__":
    unittest.main()


class CreditSentenceInDrafts(UserConfigCase):
    """A handle in the user config must not make the required credit sentence itself a PD1 error; elsewhere it is."""

    TOML = ('[credit]\nline = "I, A. Person (@ap-handle), read and approved these texts; I did not write or verify '
            'the {subject}"\nsubject = "analysis"\nnames = ["A. Person", "@ap-handle"]\n')

    def drafts(self, text):
        self.cfg.parent.mkdir(parents=True, exist_ok=True)
        self.cfg.write_text('[scan]\nextra = ["ap-handle"]\n', encoding="utf-8")
        (self.root / ".git").mkdir()
        self.write("slk.toml", self.TOML)
        p = self.write("step/handin-drafts.md", text)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["check", "--drafts", str(p), "--json"])
        return code, [(f["rule"], f["line"]) for f in json.loads(out.getvalue())["findings"] if f["rule"] == "PD1"]

    def test_inside_the_credit_sentence_is_not_reported(self):
        text = ("## aiUse\n\nModel X did the work. I, A. Person (@ap-handle), read and approved these texts; I did "
                "not write or verify the analysis.\n\n## note\n\nThe plan was followed.\n")
        self.assertEqual(self.drafts(text), (0, []))

    def test_a_sentence_broken_over_lines_and_another_subject(self):
        text = ("## aiUse\n\nModel X did the work. I, A. Person\n(@ap-handle), read and approved these texts; I did "
                "not write or verify the\nstatistics.\n\n## note\n\nThe plan was followed.\n")
        self.assertEqual(self.drafts(text), (0, []))

    def test_elsewhere_is_still_reported(self):
        text = ("## aiUse\n\nap-handle chose it. I, A. Person (@ap-handle), read and approved these texts; I did "
                "not write or verify the analysis.\n\n## note\n\nAsk ap-handle.\n")
        code, pd1 = self.drafts(text)
        self.assertEqual((code, pd1), (1, [("PD1", 3), ("PD1", 7)]))

    def test_a_reworded_sentence_is_not_exempt(self):
        text = ("## aiUse\n\nModel X did the work. I, A. Person (@ap-handle), approved these texts; I did "
                "not write or verify the analysis.\n\n## note\n\nThe plan was followed.\n")
        self.assertEqual(self.drafts(text), (1, [("PD1", 3)]))

    def test_the_sentence_outside_the_aiuse_is_not_exempt(self):
        text = ("## aiUse\n\nModel X did the work. I, A. Person (@ap-handle), read and approved these texts; I did "
                "not write or verify the analysis.\n\n## note\n\nI, A. Person (@ap-handle), read and approved "
                "these texts; I did not write or verify the analysis.\n")
        self.assertEqual(self.drafts(text)[1], [("PD1", 7)])
