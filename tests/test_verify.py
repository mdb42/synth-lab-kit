"""slk verify: an upload's answer or checksum list against the local files. All data synthetic."""

import contextlib
import io
import json
import unittest

from helpers import TmpCase, sha

from slk import verify
from slk.cli import main
from slk.manifest import Manifest, load_file

RUN = b"print('run')\n"
OUT = b'{"value": 2}\n'
LOCK = b"numpy==2.5.1\n"
DECL = sha(b"declaration")


def sums(entries) -> str:
    return "".join(f"{h}  {p}\n" for p, h in entries)


class Verify(TmpCase):
    def staged(self):
        """A staged folder (no slk.toml)."""
        d = self.root / "staged"
        self.write("run.py", RUN, d)
        self.write("out/result.json", OUT, d)
        return d

    def step(self, toml='[stage]\nexclude = ["SHA256SUMS"]\n'):
        """A step folder whose lock file sits at the repository root, two levels up."""
        (self.root / ".git").mkdir(exist_ok=True)
        self.write("requirements-lock.txt", LOCK)
        d = self.root / "ledger" / "STEP"
        self.write("run.py", RUN, d)
        self.write("out/result.json", OUT, d)
        self.write("slk.toml", toml, d)
        return d

    def run_v(self, text, folder, m=None):
        v = verify.verify(text, folder, m or Manifest())
        return v, sorted((f.level, f.rule) for f in v.findings if f.rule != "VF0")

    def test_sums_all_match_and_server_file_is_a_note(self):
        d = self.staged()
        text = sums([("DECLARATION.json", DECL), ("out/result.json", sha(OUT)), ("run.py", sha(RUN))])
        v, rules = self.run_v(text, d)
        self.assertEqual(rules, [("note", "VF4")])
        self.assertEqual({r.path: r.status for r in v.rows},
                         {"DECLARATION.json": "server", "out/result.json": "ok", "run.py": "ok"})

    def test_mismatch_missing_and_unlisted(self):
        d = self.staged()
        self.write("notes.md", "x\n", d)
        text = sums([("run.py", sha(b"other")), ("gone.py", sha(b"g")), ("out/result.json", sha(OUT))])
        _, rules = self.run_v(text, d)
        self.assertEqual(rules, [("error", "VF1"), ("error", "VF2"), ("error", "VF6")])

    def test_star_lines_backslashes_and_bad_lines(self):
        d = self.staged()
        text = f"{sha(RUN)} *run.py\n{sha(OUT)}  out\\result.json\nnot a checksum line\n"
        v, rules = self.run_v(text, d)
        self.assertEqual(rules, [("warning", "VF8")])

    def test_json_answer_with_prefix_and_rejected(self):
        d = self.staged()
        answer = {"uploaded": ["contrib-9/run.py", "contrib-9/out/result.json"],
                  "rejected": [{"path": "contrib-9/run.stderr", "reason": "type not accepted"}],
                  "manifest": {"files": [{"path": "contrib-9/run.py", "sha256": sha(RUN), "bytes": 13},
                                         {"path": "contrib-9/out/result.json", "sha256": sha(OUT)},
                                         {"path": "contrib-9/DECLARATION.json", "sha256": DECL}]}}
        v, rules = self.run_v(json.dumps(answer), d)
        self.assertEqual(v.answer.prefix, "contrib-9/")
        self.assertEqual(v.answer.uploaded, 2)
        self.assertEqual(rules, [("error", "VF3"), ("note", "VF4"), ("note", "VF9")])
        f = next(f for f in v.findings if f.rule == "VF3")
        self.assertEqual(f.file, "run.stderr")
        self.assertIn("type not accepted", f.message)

    def test_prefix_kept_when_the_folder_has_it(self):
        d = self.staged()
        text = sums([("out/result.json", sha(OUT))])
        v, rules = self.run_v(text, d)
        self.assertEqual(v.answer.prefix, "")
        self.assertEqual(rules, [("error", "VF6")])  # run.py was not uploaded

    def test_a_prefix_of_several_folders_is_removed(self):
        d = self.staged()
        pre = "contributions/toy-ledger/STEP-X/2-n-example/"
        answer = {"uploaded": 3, "rejected": [],
                  "manifest": {"files": [{"path": pre + "run.py", "sha256": sha(RUN)},
                                         {"path": pre + "out/result.json", "sha256": sha(OUT)},
                                         {"path": pre + "DECLARATION.json", "sha256": DECL}]}}
        v, rules = self.run_v(json.dumps(answer), d)
        self.assertEqual(v.answer.prefix, pre)
        self.assertEqual(rules, [("note", "VF4"), ("note", "VF9")])
        self.assertTrue(v.complete)

    def test_a_prefix_stops_at_a_folder_the_local_folder_has(self):
        d = self.staged()
        self.write("out/other.json", OUT, d)
        (d / "run.py").unlink()
        text = sums([("up/out/result.json", sha(OUT)), ("up/out/other.json", sha(OUT))])
        v, rules = self.run_v(text, d)
        self.assertEqual(v.answer.prefix, "up/")  # 'out/' is a local folder, so it stays
        self.assertEqual(rules, [("note", "VF9")])

    def test_json_answer_with_checksum_text_field(self):
        d = self.staged()
        answer = {"uploaded": 2, "check": sums([("run.py", sha(RUN)), ("out/result.json", sha(OUT))])}
        v, rules = self.run_v(json.dumps(answer), d)
        self.assertEqual(v.answer.kind, "json")
        self.assertEqual(rules, [])

    def test_nothing_to_compare(self):
        _, rules = self.run_v(json.dumps({"status": "ok"}), self.staged())
        self.assertEqual(rules, [("error", "VF7")])

    def test_txt_copy_of_a_refused_type(self):
        d = self.staged()
        self.write("circuit.qasm", "OPENQASM 2.0;\n", d)
        text = sums([("run.py", sha(RUN)), ("out/result.json", sha(OUT)),
                     ("circuit.qasm.txt", sha(b"OPENQASM 2.0;\n"))])
        v, rules = self.run_v(text, d)
        self.assertEqual(rules, [("note", "VF5")])
        self.assertEqual(next(r for r in v.rows if r.path == "circuit.qasm.txt").local, "circuit.qasm")

    def test_txt_copy_with_other_bytes_is_missing(self):
        d = self.staged()
        self.write("circuit.qasm", "OPENQASM 2.0;\n", d)
        text = sums([("run.py", sha(RUN)), ("out/result.json", sha(OUT)), ("circuit.qasm.txt", sha(b"else"))])
        _, rules = self.run_v(text, d)
        self.assertEqual(rules, [("error", "VF2"), ("error", "VF6")])

    def test_renamed_and_absent_from_slk_toml(self):
        d = self.step('[stage]\nexclude = ["SHA256SUMS"]\n[verify]\nrenamed = { "results.json" = "out/result.json" }\n'
                      'absent = ["out/result.redacted.json"]\nserver_written = ["RECEIPT.txt"]\n')
        m = load_file(d / "slk.toml")
        text = sums([("run.py", sha(RUN)), ("results.json", sha(OUT)), ("requirements-lock.txt", sha(LOCK)),
                     ("out/result.redacted.json", sha(b"r")), ("RECEIPT.txt", sha(b"t"))])
        v, rules = self.run_v(text, d, m)
        self.assertEqual(rules, [("note", "VF4"), ("note", "VF5"), ("note", "VF5")])
        status = {r.path: r.status for r in v.rows}
        self.assertEqual(status["results.json"], "renamed")
        self.assertEqual(status["out/result.redacted.json"], "absent")

    def test_renamed_with_other_bytes_is_an_error(self):
        d = self.step('[verify]\nrenamed = { "results.json" = "out/result.json" }\n')
        text = sums([("run.py", sha(RUN)), ("results.json", sha(b"x")), ("requirements-lock.txt", sha(LOCK))])
        _, rules = self.run_v(text, d, load_file(d / "slk.toml"))
        self.assertEqual(rules, [("error", "VF1")])

    def test_step_folder_uses_stage_rules(self):
        """The lock file from the repository root counts; slk.toml and checksum lists are not local files."""
        d = self.step()
        self.write("old-upload-SHA256SUMS", "x\n", d)
        text = sums([("run.py", sha(RUN)), ("out/result.json", sha(OUT)), ("requirements-lock.txt", sha(LOCK))])
        p = self.write("SHA256SUMS", text, d)
        v = verify.verify(text, d, load_file(d / "slk.toml"), answer_path=p)
        self.assertEqual([f.rule for f in v.findings], ["VF0"])
        self.assertTrue(v.step_folder)

    def test_upload_of_a_file_stage_leaves_out(self):
        d = self.step('[stage]\nexclude = ["SHA256SUMS", "notes.md"]\n')
        self.write("notes.md", "x\n", d)
        text = sums([("run.py", sha(RUN)), ("out/result.json", sha(OUT)), ("requirements-lock.txt", sha(LOCK)),
                     ("notes.md", sha(b"x\n"))])
        v, rules = self.run_v(text, d, load_file(d / "slk.toml"))
        self.assertEqual(rules, [("warning", "VF16")])
        self.assertFalse(v.complete)

    def upload_manifest(self, toml):
        d = self.step(toml)
        text = sums([("run.py", sha(RUN)), ("out/result.json", sha(OUT)), ("requirements-lock.txt", sha(LOCK)),
                     ("slk.toml", sha((d / "slk.toml").read_bytes()))])
        return self.run_v(text, d, load_file(d / "slk.toml"))

    def test_manifest_uploaded_on_purpose_is_a_note(self):
        """The step's slk.toml, uploaded as the step's record: a note (VF10), counted as matching."""
        v, rules = self.upload_manifest('[stage]\nexclude = ["SHA256SUMS"]\n[provenance]\nrequired = ["code_sha256"]\n')
        self.assertEqual(rules, [("note", "VF10")])
        self.assertEqual({r.path: r.status for r in v.rows}["slk.toml"], "extra")
        self.assertIn("4 of 4", [f for f in v.findings if f.rule == "VF0"][0].message)

    def test_manifest_with_an_opened_seal_is_a_note(self):
        _, rules = self.upload_manifest('[seal]\nforbidden_patterns = ["0\\\\.04\\\\d+"]\nstate = "opened"\n')
        self.assertEqual(rules, [("note", "VF10")])

    def test_manifest_with_a_seal_or_scan_strings_warns(self):
        _, rules = self.upload_manifest('[seal]\nforbidden_keys = ["k_rate"]\n')
        self.assertEqual(rules, [("warning", "VF11")])
        _, rules = self.upload_manifest('[scan]\nextra = ["lab-node-3"]\n')
        self.assertEqual(rules, [("warning", "VF11")])

    def test_changed_manifest_is_still_an_error(self):
        d = self.step()
        text = sums([("run.py", sha(RUN)), ("out/result.json", sha(OUT)), ("requirements-lock.txt", sha(LOCK)),
                     ("slk.toml", sha(b"older manifest"))])
        _, rules = self.run_v(text, d, load_file(d / "slk.toml"))
        self.assertEqual(rules, [("error", "VF1")])

    def test_stage_still_leaves_the_manifest_out(self):
        from slk.stage import stage
        d = self.step()
        r = stage(d, self.root / "out")
        self.assertNotIn("slk.toml", [p for p, _ in r.files])

    def test_sums_text_is_normalized(self):
        a = verify.parse_answer(json.dumps({"manifest": {"files": [
            {"path": "c/b.py", "sha256": "B" * 64}, {"path": "c/a.py", "sha256": "a" * 64}, {"path": "c/x"}]}}))
        a.prefix = ""
        self.assertEqual(verify.sums_text(a), f"{'a' * 64}  c/a.py\n{'b' * 64}  c/b.py\n")


class VerifyCli(TmpCase):
    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main(list(args))
        return code, out.getvalue()

    def test_exit_codes_json_and_write(self):
        d = self.root / "staged"
        self.write("run.py", RUN, d)
        answer = {"manifest": {"files": [{"path": "up/run.py", "sha256": sha(RUN)},
                                         {"path": "up/DECLARATION.json", "sha256": DECL}]}}
        a = self.write("answer.json", answer)
        target = self.root / "SUMS"
        code, text = self.cli("verify", str(a), str(d), "--json", "--write", str(target))
        self.assertEqual(code, 0, text)
        doc = json.loads(text)
        self.assertEqual((doc["command"], doc["schema_version"], doc["input_kind"]), ("verify", 1, "json"))
        self.assertEqual(doc["prefix"], "up/")
        self.assertEqual(target.read_bytes(), f"{DECL}  DECLARATION.json\n{sha(RUN)}  run.py\n".encode())
        self.write("run.py", b"changed\n", d)
        code, text = self.cli("verify", str(target), str(d))
        self.assertEqual(code, 1)
        self.assertIn("does NOT match", text)

    def test_write_with_errors_still_writes_and_says_so(self):
        d = self.root / "staged"
        self.write("run.py", b"changed\n", d)
        a = self.write("answer.json", {"manifest": {"files": [{"path": "run.py", "sha256": sha(RUN)}]}})
        target = self.root / "SUMS"
        code, text = self.cli("verify", str(a), str(d), "--json", f"--write={target}")
        doc = json.loads(text)
        self.assertEqual(code, 1)
        self.assertEqual((doc["written"], doc["written_with_errors"]), (str(target), True))
        self.assertEqual(target.read_bytes(), f"{sha(RUN)}  run.py\n".encode())  # the platform's list, as given
        target.unlink()
        code, text = self.cli("verify", str(a), str(d), f"--write={target}")
        self.assertEqual(code, 1)
        self.assertIn("verify found errors, and the list was written all the same", text)
        self.write("run.py", RUN, d)
        code, text = self.cli("verify", str(a), str(d), "--json", f"--write={target}")
        self.assertFalse(json.loads(text)["written_with_errors"])

    def test_an_incomplete_upload_exits_1(self):
        d = self.root / "staged"
        self.write("run.py", RUN, d)
        self.write("plan.txt", b"plan\n", d)
        a = self.write("answer.json", {"manifest": {"files": [{"path": "run.py", "sha256": sha(RUN)}]}})
        code, text = self.cli("verify", str(a), str(d), "--json")
        doc = json.loads(text)
        self.assertEqual(code, 1)
        self.assertFalse(doc["ok"] or doc["complete"])
        self.assertEqual([(f["level"], f["rule"], f["file"]) for f in doc["findings"] if f["rule"] == "VF6"],
                         [("error", "VF6", "plan.txt")])

    def test_default_folder_is_the_answers(self):
        d = self.root / "staged"
        self.write("run.py", RUN, d)
        p = self.write("SHA256SUMS", sums([("run.py", sha(RUN))]), d)
        code, text = self.cli("verify", str(p))
        self.assertEqual(code, 0, text)

    def test_usage_errors(self):
        self.assertEqual(self.cli("verify", str(self.root / "nope.json"))[0], 2)
        p = self.write("a.json", "{}")
        code, text = self.cli("verify", str(p), str(self.root / "nofolder"), "--json")
        self.assertEqual(code, 2)
        self.assertIn("not a folder", json.loads(text)["error"])

    def test_write_swallowing_a_word_is_refused_before_anything_is_written(self):
        d = self.root / "staged"
        self.write("run.py", RUN, d)
        answer = {"manifest": {"files": [{"path": "run.py", "sha256": sha(RUN)}]}}
        a = self.write("answer.json", answer)
        before = a.read_bytes()
        # "--write ANSWER FOLDER": the answer becomes --write's file and the folder becomes the answer.
        code, text = self.cli("verify", "--write", str(a), str(d), "--json")
        self.assertEqual(code, 2)
        self.assertIn("--write=FILE", json.loads(text)["error"])
        self.assertEqual(a.read_bytes(), before)
        # "ANSWER --write FOLDER": the folder becomes --write's file.
        code, text = self.cli("verify", str(a), "--write", str(d), "--json")
        self.assertEqual(code, 2)
        self.assertIn("is a folder", json.loads(text)["error"])
        self.assertFalse((d / "SHA256SUMS").exists())
        # The forms the help gives still work.
        self.assertEqual(self.cli("verify", str(a), str(d), f"--write={self.root / 'S1'}")[0], 0)
        self.assertEqual(self.cli("verify", str(a), str(d), "--write", str(self.root / "S2"))[0], 0)
        self.assertTrue((self.root / "S1").exists() and (self.root / "S2").exists())


if __name__ == "__main__":
    unittest.main()


class Seeded(TmpCase):
    """A revision: the platform copies the revised contribution's files in, so the answer lists them too."""

    OLD = b"print('old run')\n"
    cli = VerifyCli.cli

    def setup(self, toml=None):
        d = self.root / "rev"
        self.write("run.py", RUN, d)
        if toml is not None:
            self.write("slk.toml", toml, d)
        self.write("SHA256SUMS", sums([("old_run.py", sha(self.OLD)), ("run.py", sha(b"first run"))]))
        answer = {
            "uploaded": [{"filename": "run.py", "sha256": sha(RUN), "commit": "c2", "change": "updated"}],
            "manifest": {"files": [
                {"path": "contributions/l/STEP/9-x/old_run.py", "sha256": sha(self.OLD), "commit": "c1"},
                {"path": "contributions/l/STEP/9-x/run.py", "sha256": sha(RUN), "commit": "c2"}]}}
        return d, self.write("answer.json", answer)

    def test_seeded_file_with_the_same_hash_is_a_note(self):
        d, a = self.setup()
        v = verify.verify(a.read_text(), d, Manifest(), answer_path=a,
                          seeded=[("SHA256SUMS", (self.root / "SHA256SUMS").read_text())])
        rules = sorted((f.level, f.rule) for f in v.findings if f.rule not in ("VF0", "VF9"))
        self.assertEqual(rules, [("note", "VF17")])
        self.assertEqual({r.path: r.status for r in v.rows}, {"old_run.py": "seeded", "run.py": "ok"})
        self.assertTrue(v.complete)
        self.assertIn("1 carried over", next(f.message for f in v.findings if f.rule == "VF0"))

    def test_seeded_file_with_another_hash_is_still_an_error(self):
        d, a = self.setup()
        other = sums([("old_run.py", sha(b"something else"))])
        v = verify.verify(a.read_text(), d, Manifest(), answer_path=a, seeded=[("OLD", other)])
        vf2 = [f for f in v.findings if f.rule == "VF2"]
        self.assertEqual(len(vf2), 1)
        self.assertIn("another hash", vf2[0].message)
        self.assertFalse(v.complete)
        self.assertNotIn("VF18", {f.rule for f in v.findings})  # the list was given; no hint needed

    def test_hint_when_missing_files_predate_the_upload(self):
        d, a = self.setup()
        v = verify.verify(a.read_text(), d, Manifest(), answer_path=a)
        rules = {f.rule for f in v.findings}
        self.assertIn("VF2", rules)
        hint = next(f for f in v.findings if f.rule == "VF18")
        self.assertIn("--seeded", hint.message)

    def test_no_hint_from_a_file_sent_again_unchanged(self):
        """A file uploaded unchanged keeps its first commit, which is not this upload's."""
        d = self.root / "rev"
        self.write("run.py", RUN, d)
        answer = {"uploaded": [{"filename": "run.py", "sha256": sha(RUN), "commit": "c1", "change": "unchanged"}],
                  "manifest": {"files": [{"path": "old_run.py", "sha256": sha(self.OLD), "commit": "c1"},
                                         {"path": "run.py", "sha256": sha(RUN), "commit": "c1"}]}}
        a = self.write("answer.json", answer)
        v = verify.verify(a.read_text(), d, Manifest(), answer_path=a)
        self.assertNotIn("VF18", {f.rule for f in v.findings})

    def test_cli_seeded_option_and_slk_toml(self):
        d, a = self.setup()
        code, text = self.cli("verify", str(a), str(d))
        self.assertEqual(code, 1, text)
        code, text = self.cli("verify", str(a), str(d), "--seeded", str(self.root / "SHA256SUMS"), "--json")
        self.assertEqual(code, 0, text)
        self.assertTrue(json.loads(text)["complete"])
        d, a = self.setup('[verify]\nseeded = ["../SHA256SUMS"]\n')
        code, text = self.cli("verify", str(a), str(d))
        self.assertEqual(code, 0, text)
        self.assertIn("VF17", text)

    def test_cli_missing_seeded_list_is_a_usage_error(self):
        d, a = self.setup()
        code, text = self.cli("verify", str(a), str(d), "--seeded", str(self.root / "nope"), "--json")
        self.assertEqual(code, 2)
        self.assertIn("seeded list", json.loads(text)["error"])
        d, a = self.setup('[verify]\nseeded = ["missing-SUMS"]\n')
        code, text = self.cli("verify", str(a), str(d), "--json")
        self.assertEqual(code, 2)
        self.assertIn("[verify] seeded", json.loads(text)["error"])
