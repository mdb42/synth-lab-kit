"""replay.yaml: well formed, the published keys and value forms, and the files it names present (synthetic data)."""

import unittest

from helpers import TmpCase

from slk import replay
from slk.findings import ERROR, NOTE, WARNING

GOOD = """\
# a synthetic replay manifest
python: "3.12"
requirements: requirements.txt
run: python run.py --seed 7
inputs:
  - data/input.csv
outputs: outputs/results.json
gpu: false
timeout_seconds: 600
"""

PINNED = "numpy==2.1.0\nscipy==1.14.1  # a comment\n"
OTHERS = ("run.py", "data/input.csv", "outputs/results.json")


class Replay(TmpCase):
    def check(self, text, others=OTHERS, reqs=PINNED):
        files = {"replay.yaml": self.write("replay.yaml", text)}
        for name in others:
            files[name] = self.write(name, "x\n")
        if reqs is not None:
            files["requirements.txt"] = self.write("requirements.txt", reqs)
        return replay.check_replay(files)

    def levels(self, fs):
        return sorted((f.rule, f.level) for f in fs)

    def rules(self, fs, rule):
        return [f.message for f in fs if f.rule == rule]

    def test_good_is_a_note_only(self):
        fs = self.check(GOOD)
        self.assertEqual(self.levels(fs), [("RP0", NOTE)], fs)

    def test_optional_keys_may_be_left_out(self):
        text = GOOD.replace("gpu: false\n", "").replace("timeout_seconds: 600\n", "")
        text = text.replace("inputs:\n  - data/input.csv\n", "")
        self.assertEqual(self.levels(self.check(text)), [("RP0", NOTE)])

    def test_no_manifest_says_nothing(self):
        self.assertEqual(replay.check_replay({"run.py": self.write("run.py", "x")}), [])

    def test_replay_yml_is_a_warning(self):
        fs = replay.check_replay({"replay.yml": self.write("replay.yml", GOOD)})
        self.assertEqual(self.levels(fs), [("RP2", WARNING)])

    def test_manifest_below_the_top_is_a_warning(self):
        fs = replay.check_replay({"code/replay.yaml": self.write("code/replay.yaml", GOOD)})
        self.assertEqual(self.levels(fs), [("RP2", WARNING)])
        self.assertIn("top of the hand-in", fs[0].message)

    def test_tab_and_duplicate_and_stray_line_are_errors(self):
        text = GOOD.replace("  - data/input.csv", "\t- data/input.csv") + "run: python other.py\nstray words\n"
        rp1 = [f for f in self.check(text) if f.rule == "RP1"]
        self.assertEqual(len(rp1), 3, rp1)
        self.assertTrue(all(f.level == ERROR for f in rp1))

    def test_old_keys_and_missing_required(self):
        text = GOOD.replace("run: python run.py --seed 7\n", "tests: python -m unittest\nplants: []\n")
        msgs = self.rules(self.check(text), "RP2")
        self.assertEqual(len(msgs), 3, msgs)
        self.assertTrue(any("'tests'" in m for m in msgs))
        self.assertTrue(any("'plants'" in m for m in msgs))
        self.assertTrue(any("no `run`" in m for m in msgs))

    def test_named_files_missing(self):
        fs = self.check(GOOD, others=("run.py",), reqs=None)
        missing = sorted(m.split(" names ")[1].split(",")[0] for m in self.rules(fs, "RP3"))
        self.assertEqual(missing, ["data/input.csv", "outputs/results.json", "requirements.txt"])

    def test_python_version_range(self):
        for v, bad in (('"3.9"', False), ('"3.13"', False), ("3.12", False), ('"3.14"', True), ('"3.8"', True),
                       ('"3"', True), ("[3.11, 3.12]", True)):
            fs = self.check(GOOD.replace('python: "3.12"', f"python: {v}"))
            self.assertEqual(bool(self.rules(fs, "RP4")), bad, (v, fs))

    def test_run_is_one_line(self):
        text = GOOD.replace("run: python run.py --seed 7", "run:\n  - python prep.py\n  - python run.py")
        self.assertTrue(any("one line" in m for m in self.rules(self.check(text), "RP4")))
        text = GOOD.replace("run: python run.py --seed 7", "run: |\n  python prep.py\n  python run.py")
        self.assertTrue(any("one line" in m for m in self.rules(self.check(text), "RP4")))

    def test_outputs_one_json_file(self):
        for v in ("outputs/results.csv", "[a.json, b.json]", "out/*.json"):
            fs = self.check(GOOD.replace("outputs: outputs/results.json", f"outputs: {v}"),
                            others=("run.py", "data/input.csv", "outputs/results.csv", "a.json", "b.json",
                                    "out/x.json"))
            self.assertTrue(any(".json" in m for m in self.rules(fs, "RP4")), (v, fs))

    def test_input_that_is_the_outputs_file(self):
        text = GOOD.replace("  - data/input.csv", "  - data/input.csv\n  - ./outputs/results.json")
        self.assertTrue(any("outputs file" in m for m in self.rules(self.check(text), "RP4")))

    def test_gpu_and_timeout(self):
        fs = self.check(GOOD.replace("gpu: false", "gpu: maybe").replace("timeout_seconds: 600",
                                                                         "timeout_seconds: 20000"))
        msgs = self.rules(fs, "RP4")
        self.assertEqual(len(msgs), 2, msgs)
        for t in ("30", "14400", '"900"'):
            fs = self.check(GOOD.replace("timeout_seconds: 600", f"timeout_seconds: {t}"))
            self.assertEqual(self.rules(fs, "RP4"), [], t)
        fs = self.check(GOOD.replace("timeout_seconds: 600", "timeout_seconds: 29"))
        self.assertEqual(len(self.rules(fs, "RP4")), 1)

    def test_requirements_pinned(self):
        reqs = "numpy==2.1.0\nscipy>=1.0\nase\n# comment\n-r other.txt\nrich[jupyter]==13.9.4\n"
        msgs = self.rules(self.check(GOOD, reqs=reqs), "RP4")
        self.assertEqual(len(msgs), 1, msgs)
        self.assertIn("scipy>=1.0, ase", msgs[0])

    def test_flow_mapping_is_not_read(self):
        fs = self.check('{python: "3.12", run: "python run.py"}\n')
        self.assertEqual(self.levels(fs), [("RP0", NOTE)])
        self.assertIn("does not read", fs[0].message)


if __name__ == "__main__":
    unittest.main()
