import unittest

from helpers import TmpCase

from slk import drafts
from slk.findings import ERROR, WARNING

LINE = "I, A. Person (@ap), donated the hardware and the AI subscription; I did not write or verify the {subject}"
TOML = f'[credit]\nline = "{LINE}"\nsubject = "physics"\nnames = ["A. Person", "@ap"]\n'
GOOD = ("aiModels: [\"X\"]\n\n## aiUse\n\nClaude did the work. I, A. Person (@ap), donated the hardware and the AI\n"
        "subscription; I did not write or verify the physics.\n\n## note\n\nThe ledger owner's plan was followed.\n")


class Drafts(TmpCase):
    def run_on(self, text, toml=TOML):
        (self.root / ".git").mkdir()
        self.write("slk.toml", toml)
        p = self.write("step/handin-drafts.md", text)
        return drafts.check_drafts(text, "d.md", drafts.find_credit(p))

    def rules(self, fs, level):
        return sorted(f.rule for f in fs if f.level == level)

    def test_good(self):
        fs = self.run_on(GOOD)
        self.assertEqual(self.rules(fs, ERROR) + self.rules(fs, WARNING), [], fs)

    def test_reworded(self):
        fs = self.run_on(GOOD.replace("donated the hardware", "gave the hardware"))
        self.assertIn("CR1", self.rules(fs, ERROR))

    def test_other_subject_is_a_note(self):
        fs = self.run_on(GOOD.replace("the physics.", "the statistics."))
        self.assertEqual(self.rules(fs, ERROR), [])

    def test_not_last(self):
        fs = self.run_on(GOOD.replace("the physics.", "the physics. Then more."))
        self.assertIn("CR2", self.rules(fs, ERROR))

    def test_owner_named_elsewhere(self):
        fs = self.run_on(GOOD.replace("Claude did the work.", "A. Person chose the step; Claude did the work."))
        self.assertIn("CR3", self.rules(fs, WARNING))

    def test_note_voice(self):
        fs = self.run_on(GOOD.replace("The ledger owner's plan was followed.", "I followed your plan; `I` is fine."))
        self.assertEqual(self.rules(fs, WARNING), ["CR4"])

    def test_nearest_subject_wins(self):
        (self.root / ".git").mkdir()
        self.write("slk.toml", TOML)
        p = self.write("step/slk.toml", '[credit]\nsubject = "statistics"\n')
        c = drafts.find_credit(p)
        self.assertTrue(c.sentence().endswith("verify the statistics"))
        self.assertEqual(c.names, ["A. Person", "@ap"])

    def test_no_table(self):
        (self.root / ".git").mkdir()
        p = self.write("d.md", GOOD)
        fs = drafts.check_drafts(GOOD, "d.md", drafts.find_credit(p))
        self.assertEqual(self.rules(fs, ERROR), [])
        self.assertIn("CR0", [f.rule for f in fs])


if __name__ == "__main__":
    unittest.main()
