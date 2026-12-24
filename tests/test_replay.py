"""replay.yaml: well formed, the six keys the platform names, and the files it names present (synthetic data)."""

import unittest

from helpers import TmpCase

from slk import replay
from slk.findings import ERROR, NOTE, WARNING

GOOD = """\
# a synthetic replay manifest
python: "3.12"
requirements: requirements-lock.txt
tests: python -m unittest test_run.py
run: python run.py --seed 7
outputs:
  - result.json
plants: []
"""


class Replay(TmpCase):
    def check(self, text, others=("run.py", "test_run.py", "requirements-lock.txt", "result.json")):
        files = {"replay.yaml": self.write("replay.yaml", text)}
        for name in others:
            files[name] = self.write(name, "x\n")
        return replay.check_replay(files)

    def levels(self, fs):
        return sorted((f.rule, f.level) for f in fs)

    def test_good_is_a_note_only(self):
        fs = self.check(GOOD)
        self.assertEqual(self.levels(fs), [("RP0", NOTE)], fs)
        self.assertNotIn("not given", fs[0].message)

    def test_no_manifest_says_nothing(self):
        self.assertEqual(replay.check_replay({"run.py": self.write("run.py", "x")}), [])

    def test_replay_yml_is_a_warning(self):
        fs = replay.check_replay({"replay.yml": self.write("replay.yml", GOOD)})
        self.assertEqual(self.levels(fs), [("RP2", WARNING)])

    def test_tab_and_duplicate_and_stray_line_are_errors(self):
        text = GOOD.replace("  - result.json", "\t- result.json") + "run: python other.py\nstray words\n"
        fs = self.check(text)
        rp1 = [f for f in fs if f.rule == "RP1"]
        self.assertEqual(len(rp1), 3, fs)
        self.assertTrue(all(f.level == ERROR for f in rp1))

    def test_unknown_key_and_missing_run(self):
        fs = self.check(GOOD.replace("run: python run.py --seed 7\n", "").replace("plants:", "plantz:"))
        msgs = [f.message for f in fs if f.rule == "RP2"]
        self.assertEqual(len(msgs), 2, fs)
        self.assertTrue(any("plantz" in m for m in msgs))
        self.assertTrue(any("no `run`" in m for m in msgs))
        note = [f for f in fs if f.rule == "RP0"][0]
        self.assertIn("not given: run, plants", note.message)

    def test_named_files_missing(self):
        fs = self.check(GOOD, others=("run.py",))
        missing = sorted(f.message.split(" names ")[1].split(",")[0] for f in fs if f.rule == "RP3")
        self.assertEqual(missing, ["requirements-lock.txt", "result.json", "test_run.py"])

    def test_package_pins_and_flags_are_not_files(self):
        text = GOOD.replace("requirements: requirements-lock.txt", "requirements: [numpy==2.1.0, scipy]")
        text = text.replace("tests: python -m unittest test_run.py", "tests: |\n  python -m pytest -q\n")
        self.assertEqual([f for f in self.check(text) if f.rule == "RP3"], [])

    def test_output_glob_and_folder(self):
        text = GOOD.replace("  - result.json", "  - out/*.json\n  - logs")
        fs = self.check(text, others=("run.py", "test_run.py", "requirements-lock.txt", "out/a.json",
                                      "logs/run.log"))
        self.assertEqual([f for f in fs if f.rule == "RP3"], [])

    def test_flow_mapping_is_not_read(self):
        fs = self.check('{python: "3.12", run: "python run.py"}\n')
        self.assertEqual(self.levels(fs), [("RP0", NOTE)])
        self.assertIn("does not read", fs[0].message)


if __name__ == "__main__":
    unittest.main()
