import unittest

from helpers import TmpCase

from slk import drafts
from slk.findings import ERROR, NOTE, WARNING

LINE = "I, A. Person (@ap), donated the hardware and the AI subscription; I did not write or verify the {subject}"
TOML = f'[credit]\nline = "{LINE}"\nsubject = "physics"\nnames = ["A. Person", "@ap"]\n'
GOOD = ("aiModels: [{\"model\": \"X\", \"role\": \"wrote\"}]\n\n## aiUse\n\nClaude did the work. I, A. Person (@ap), donated the hardware and the AI\n"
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



def drafts_with(models='[{"model": "X", "role": "wrote"}]', aiuse="Model X wrote and ran the code here.",
                note="The plan was followed.", extra=""):
    return f"aiModels: {models}\n{extra}\n## aiUse\n\n{aiuse}\n\n## note\n\n{note}\n"


class Fields(TmpCase):
    def run_on(self, text):
        return drafts.check_fields(text, "d.md")

    def pairs(self, fs):
        return sorted((f.rule, f.level) for f in fs)

    def test_clean(self):
        self.assertEqual(self.run_on(drafts_with()), [])

    def test_lengths(self):
        self.assertEqual(self.pairs(self.run_on(drafts_with(aiuse="Too short."))), [("HF1", ERROR)])
        self.assertEqual(self.pairs(self.run_on(drafts_with(aiuse="x" * 4001))), [("HF1", ERROR)])
        self.assertEqual(self.run_on(drafts_with(aiuse="x" * 4000)), [])
        self.assertEqual(self.pairs(self.run_on(drafts_with(note="y" * 4001))), [("HF2", ERROR)])
        text = drafts_with() + "\n## changed\n\n" + "z" * 2001 + "\n"
        self.assertEqual(self.pairs(self.run_on(text)), [("HF3", ERROR)])

    def test_models_shape(self):
        self.assertEqual(self.pairs(self.run_on(drafts_with(models='["X"]'))), [("HF4", ERROR)])
        self.assertEqual(self.pairs(self.run_on(drafts_with(models="[oops"))), [("HF4", ERROR)])
        bad_role = '[{"model": "X", "role": "reviewed"}]'
        self.assertEqual(self.pairs(self.run_on(drafts_with(models=bad_role))), [("HF4", ERROR)])
        nine = "[" + ", ".join('{"model": "M%d", "role": "other"}' % i for i in range(9)) + "]"
        self.assertEqual(self.pairs(self.run_on(drafts_with(models=nine))), [("HF4", ERROR)])
        extra = '[{"model": "X", "role": "wrote", "temperature": 0}]'
        self.assertEqual(self.pairs(self.run_on(drafts_with(models=extra))), [("HF4", WARNING)])

    def test_models_over_lines(self):
        models = '[\n  {"model": "X", "role": "wrote"},\n  {"model": "Y", "role": "checked"}\n]'
        self.assertEqual(self.run_on(drafts_with(models=models)), [])

    def test_independent_never_true(self):
        models = '[{"model": "X", "role": "wrote"}, {"model": "Y", "role": "checked", "independent": true}]'
        self.assertEqual(self.pairs(self.run_on(drafts_with(models=models))), [("HF4", ERROR)])

    def test_same_family_check_wants_independent_false(self):
        same = '[{"model": "Alpha Large 3", "role": "wrote"}, {"model": "Alpha Small 2", "role": "checked"}]'
        self.assertEqual(self.pairs(self.run_on(drafts_with(models=same))), [("HF5", WARNING)])
        said = same.replace('"checked"}', '"checked", "independent": false}')
        self.assertEqual(self.run_on(drafts_with(models=said)), [])
        other = '[{"model": "Alpha Large 3", "role": "ran"}, {"model": "Beta 1", "role": "checked"}]'
        self.assertEqual(self.run_on(drafts_with(models=other)), [])
        provider = ('[{"model": "Alpha", "provider": "Lab A", "role": "wrote"},'
                    ' {"model": "Gamma", "provider": "lab a", "role": "checked"}]')
        self.assertEqual(self.pairs(self.run_on(drafts_with(models=provider))), [("HF5", WARNING)])

    def test_submission_id(self):
        self.assertEqual(self.run_on(drafts_with(extra="submissionId: step-1.try:2_a\n")), [])
        self.assertEqual(self.pairs(self.run_on(drafts_with(extra="submissionId: has space\n"))), [("HF6", ERROR)])
        self.assertEqual(self.pairs(self.run_on(drafts_with(extra="submissionId: " + "a" * 101 + "\n"))),
                         [("HF6", ERROR)])

    def test_house_rule_hints(self):
        fs = self.run_on(drafts_with(note="The authors are wrong about Table 2. The question is resolved."))
        self.assertEqual(self.pairs(fs), [("HR2", NOTE), ("HR3", NOTE)])
        fs = self.run_on(drafts_with(note="Is the value in Table 2 a typo in the paper? Two readings; unresolved."))
        self.assertEqual(fs, [])

    def test_template_drafts_are_clean(self):
        from slk import scaffold
        text = scaffold.DRAFTS.format(credit="I, A. Person, did not write the analysis.")
        self.assertEqual([f for f in self.run_on(text) if f.level != NOTE], [])


if __name__ == "__main__":
    unittest.main()
