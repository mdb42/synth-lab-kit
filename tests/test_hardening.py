"""Regression tests for the 2026-12-19 cross-family review (docs/reviews/TRIAGE.md). All data synthetic."""

import contextlib
import io
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from helpers import TmpCase, sha

from slk import checks, drafts, scaffold, verify
from slk.cli import main
from slk.findings import UsageError
from slk.manifest import Manifest, load_file
from slk.stage import check_step, stage

RUN = b"print(1)\n"
NOLOCK = '[lock]\nrequired = false\nreason = "standard library only"\n'


def can_symlink(root: Path) -> bool:
    try:
        os.symlink(root / "nowhere", root / "probe-link")
    except (OSError, NotImplementedError):
        return False
    os.remove(root / "probe-link")
    return True


class Base(TmpCase):
    def cli(self, *args, stdin=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            if stdin is not None:
                with mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8")), encoding="utf-8")):
                    code = main(list(args))
            else:
                code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def step(self, toml=NOLOCK, name="STEP", parent="ledger"):
        (self.root / ".git").mkdir(exist_ok=True)
        d = self.root / parent / name
        self.write("run.py", RUN, d)
        self.write("slk.toml", toml, d)
        return d


class DefaultStageFolder(Base):
    """R1: the default stage folder is new each time; nothing that exists is ever deleted."""

    def test_same_name_steps_get_their_own_folders(self):
        a = self.step(parent="a")
        b = self.step(parent="b")
        ra, rb = stage(a), stage(b)
        try:
            self.assertNotEqual(ra.out, rb.out)
            self.assertTrue((ra.out / "run.py").is_file(), "the first stage was deleted by the second")
            self.assertTrue(ra.out.name.startswith("slk-stage-STEP-"))
        finally:
            for r in (ra, rb):
                for p in sorted(r.out.rglob("*"), reverse=True):
                    p.unlink() if p.is_file() else p.rmdir()
                r.out.rmdir()

    def test_out_that_is_a_file_is_a_usage_problem(self):
        d = self.step()
        self.write("taken", "x")
        code, out, _ = self.cli("stage", str(d), "--out", str(self.root / "taken"), "--json")
        self.assertEqual(code, 2)
        self.assertIn("not a folder", json.loads(out)["error"])


class ExtraDestinations(Base):
    """R2, R6: an `extra` must land inside the staged folder, under a name of its own."""

    def stage_with(self, extra: str):
        self.write("ledger/input.json", '{"a": 1}\n')
        d = self.step(NOLOCK + f"[stage]\nextra = [{extra}]\n")
        out = self.root / "up" / "load"
        return d, stage(d, out), out

    def test_parent_and_absolute_destinations_refused(self):
        for as_ in ("../notes.txt", "../../escaped.txt", "/tmp/abs.txt", "C:/abs.txt", "a/../../x.txt"):
            with self.subTest(as_=as_):
                d, r, out = self.stage_with(f'{{ from = "../input.json", as = "{as_}" }}')
                self.assertIn("ST3", [f.rule for f in r.findings])
                self.assertFalse((self.root / "up" / "notes.txt").exists())
                self.assertFalse((self.root / "escaped.txt").exists())
                self.assertEqual(sorted(p for p, _ in r.files), ["run.py"])
                for p in sorted(out.rglob("*"), reverse=True):
                    p.unlink() if p.is_file() else p.rmdir()

    def test_collision_never_never_dir_and_manifest_refused(self):
        for as_ in ("run.py", "RUN.PY", ".git/info.txt", "slk.toml", "notes.pdf"):
            with self.subTest(as_=as_):
                d, r, out = self.stage_with(f'{{ from = "../input.json", as = "{as_}" }}')
                self.assertIn("ST3", [f.rule for f in r.findings], as_)
                self.assertEqual((out / "run.py").read_bytes(), RUN)
                for p in sorted(out.rglob("*"), reverse=True):
                    p.unlink() if p.is_file() else p.rmdir()

    def test_good_extra_still_staged_and_verify_agrees(self):
        d, r, out = self.stage_with('{ from = "../input.json", as = "inputs/input.json" }')
        self.assertNotIn("ST3", [f.rule for f in r.findings])
        self.assertEqual(sorted(p for p, _ in r.files), ["inputs/input.json", "run.py"])
        v = verify.verify("".join(f"{sha((out / p).read_bytes())}  {p}\n" for p, _ in r.files), d, load_file(
            d / "slk.toml"))
        self.assertTrue(v.complete, [(f.rule, f.message) for f in v.findings])

    def test_check_reports_missing_and_refused_extras(self):
        d = self.step(NOLOCK + '[stage]\nextra = [{ from = "../gone.json" }, { from = "run.py", as = "../x" }]\n')
        fs = check_step(d, load_file(d / "slk.toml"))
        self.assertIn("ST1", [f.rule for f in fs])
        self.assertIn("ST3", [f.rule for f in fs])


class CheckSeesWhatStageAdds(Base):
    """R5: `check` on a step folder scans the files `stage` adds from outside it."""

    def test_extra_and_parent_lock_are_scanned(self):
        self.write("requirements-lock.txt", "numpy==2.5.1  # built in /home/jdoe/env\n")
        self.write("ledger/input.json", '{"from": "/home/jdoe/data"}\n')
        d = self.step('[stage]\nextra = [{ from = "../input.json", as = "input.json" }]\n')
        fs = check_step(d, load_file(d / "slk.toml"))
        pd1 = sorted(f.file for f in fs if f.rule == "PD1")
        self.assertEqual(pd1, ["input.json", "requirements-lock.txt"])
        code, out, _ = self.cli("check", str(d), "--json")
        self.assertEqual(code, 1)


class Links(Base):
    """R4: links are never followed for the lock file or an extra."""

    def test_linked_lock_and_extra_not_copied(self):
        if not can_symlink(self.root):
            self.skipTest("symlinks not available")
        self.write("outside/secret.txt", "numpy==1\n")
        d = self.step('[stage]\nextra = [{ from = "link.json", as = "copy.json" }]\n')
        os.symlink(self.root / "outside" / "secret.txt", self.root / "requirements-lock.txt")
        os.symlink(self.root / "outside" / "secret.txt", d / "link.json")
        r = stage(d, self.root / "out")
        names = [p for p, _ in r.files]
        self.assertNotIn("requirements-lock.txt", names)
        self.assertNotIn("copy.json", names)
        self.assertIn("ST1", [f.rule for f in r.findings])


class VerifyContainment(Base):
    """R3: names in an upload answer never reach outside the folder."""

    def test_parent_absolute_and_drive_paths_not_read(self):
        d = self.step()
        self.write("ledger/private.txt", "secret\n")
        entries = ["../private.txt", "/etc/passwd", "C:/Windows/win.ini", "a/../../private.txt"]
        text = json.dumps({"files": [{"path": p, "sha256": sha(b"secret\n")} for p in entries]})
        with mock.patch.object(verify, "_sha", wraps=verify._sha) as hashed:
            v = verify.verify(text, d, load_file(d / "slk.toml"))
        self.assertEqual([f.rule for f in v.findings].count("VF12"), 4)
        self.assertFalse([c for c in hashed.call_args_list if "private" in str(c.args[0])])
        self.assertFalse([r for r in v.rows if r.local_sha256 and r.status == "outside"])
        self.assertFalse(v.complete)


class VerifyCompleteness(Base):
    """R7, R8: "matches" only when every file was compared by hash; --write never overwrites its input."""

    def test_unhashed_and_unlisted_are_not_a_match(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        self.write("result.json", "{}\n", d)
        code, out, _ = self.cli("verify", "-", str(d), stdin=json.dumps({"files": ["run.py"]}))
        self.assertEqual(code, 1)  # result.json is not in the upload: an incomplete upload is an error (VF6, 0.3.2)
        self.assertIn("VF13", out)
        self.assertNotIn("the upload matches", out)
        code, out, _ = self.cli("verify", "-", str(d), "--json", stdin=json.dumps({"files": ["run.py"]}))
        self.assertIs(json.loads(out)["complete"], False)

    def test_full_match_is_complete(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        code, out, _ = self.cli("verify", "-", str(d), stdin=f"{sha(RUN)}  run.py\n")
        self.assertIn("the upload matches the local files", out)

    def test_malformed_hash_is_not_compared_or_written(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        a = self.write("answer.json", json.dumps({"files": [{"path": "run.py", "sha256": "unfinished"},
                                                            {"path": "x\ny", "sha256": sha(RUN)}]}), self.root)
        code, out, _ = self.cli("verify", str(a), str(d), "--json")
        doc = json.loads(out)
        self.assertIn("VF13", [f["rule"] for f in doc["findings"]])
        self.assertIn("VF12", [f["rule"] for f in doc["findings"]])  # the path with a line break
        code, out, _ = self.cli("verify", str(a), str(d), "--write", str(self.root / "SUMS"), "--json")
        self.assertEqual(code, 2)  # nothing valid to write
        self.assertFalse((self.root / "SUMS").exists())

    def test_write_refuses_to_overwrite_its_input(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        sums = self.write("SHA256SUMS", f"{sha(RUN)}  run.py\nnot a line\n", d)
        before = sums.read_bytes()
        code, out, err = self.cli("verify", str(sums), "--write")
        self.assertEqual(code, 2, out + err)
        self.assertEqual(sums.read_bytes(), before)

    def test_only_sha256sums_names_are_lists(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        self.write("parseSHA256SUMS", "data\n", d)
        v = verify.verify(f"{sha(RUN)}  run.py\n", d, Manifest())
        self.assertIn("parseSHA256SUMS", [r.path for r in v.rows if r.status == "unlisted"])

    def test_manifest_with_scan_allow_warns(self):
        toml = NOLOCK + '[scan]\nallow = ["a.b@example.org"]\n'
        d = self.step(toml)
        text = f"{sha(RUN)}  run.py\n{sha(toml.encode())}  slk.toml\n"
        v = verify.verify(text, d, load_file(d / "slk.toml"))
        self.assertIn("VF11", [f.rule for f in v.findings])


class ManifestTypes(Base):
    """R12: valid TOML of the wrong type is a usage problem, never a silently different rule."""

    def test_wrong_types_exit_2(self):
        for body in ('[stage]\nexclude = "private.txt"\n', '[lock]\nrequired = "false"\n',
                     '[stage]\nextra = [{ as = "x" }]\n', '[provenance]\noutputs = "*.json"\n',
                     '[scan]\nextra = "name"\n', 'stage = 3\n', '[verify]\nrenamed = { a = 1 }\n'):
            with self.subTest(body=body):
                d = self.step(body)
                code, out, _ = self.cli("check", str(d), "--json")
                self.assertEqual(code, 2, out)
                self.assertIn("slk.toml", json.loads(out)["error"])

    def test_non_utf8_manifest_is_a_usage_problem(self):
        d = self.step()
        (d / "slk.toml").write_bytes(b"[lock]\nreason = \"\xff\"\n")
        with self.assertRaises(UsageError):
            load_file(d / "slk.toml")


class SealAllowancePerHit(Base):
    """R13: an allowance covers the hit inside its own text only."""

    def test_second_value_on_an_allowed_line_is_an_error(self):
        m = Manifest(forbidden_patterns=[r"\b2\.4\d\b"],
                     seal_allow=[{"file": "README.md", "match": "bond length 2.45", "reason": "a geometry"}])
        only = checks.scan_text("bond length 2.45 A\n", "README.md", m)
        both = checks.scan_text("bond length 2.45 A, gap 2.49 eV\n", "README.md", m)
        self.assertEqual([f.rule for f in only if f.rule.startswith("SL")], ["SL2"])
        self.assertEqual([f.rule for f in both if f.rule.startswith("SL")], ["SL1"])


class Provenance(Base):
    """R14: a hash that is not a SHA-256 is reported; upper-case hashes are compared."""

    def test_malformed_and_uppercase(self):
        d = self.step(NOLOCK + '[provenance]\noutputs = ["out.json"]\n')
        self.write("out.json", {"code_sha256": "unfinished", "environment": {}}, d)
        fs = check_step(d, load_file(d / "slk.toml"))
        self.assertIn("PV7", [f.rule for f in fs])
        self.write("out.json", {"code_sha256": sha(b"other\n").upper(), "environment": {}}, d)
        fs = check_step(d, load_file(d / "slk.toml"))
        self.assertIn("PV2", [f.rule for f in fs])
        self.write("out.json", {"code_sha256": sha(RUN).upper(), "environment": {}}, d)
        fs = check_step(d, load_file(d / "slk.toml"))
        self.assertFalse([f for f in fs if f.rule in ("PV2", "PV7")])


class Sizes(Base):
    """R16: an oversized file is not copied or read whole."""

    def test_oversized_not_copied(self):
        d = self.step()
        self.write("big.log", b"x" * (checks.MAX_FILE + 1), d)
        r = stage(d, self.root / "out")
        self.assertFalse((self.root / "out" / "big.log").exists())
        self.assertIn(("SZ1", "big.log"), [(f.rule, f.file) for f in r.findings])
        with mock.patch.object(checks, "read_text", wraps=checks.read_text) as read:
            fs = checks.check_files(d)
        self.assertIn("SZ1", [f.rule for f in fs])
        self.assertFalse([c for c in read.call_args_list if str(c.args[0]).endswith("big.log")])


class Failures(Base):
    """R11, R21: filesystem failures keep the JSON contract; init is all or nothing."""

    def test_os_error_is_an_envelope(self):
        d = self.step()
        with mock.patch.object(checks.Path, "read_bytes", side_effect=PermissionError(13, "Permission denied",
                                                                                     "run.py")):
            with mock.patch("slk.provenance.sha256", side_effect=PermissionError(13, "Permission denied", "run.py")):
                code, out, _ = self.cli("check", str(d), "--json")
        self.assertEqual(code, 2, out)
        self.assertIn("Permission denied", json.loads(out)["error"])

    def test_init_dangling_link_writes_nothing(self):
        if not can_symlink(self.root):
            self.skipTest("symlinks not available")
        d = self.root / "NEW"
        d.mkdir()
        os.symlink(self.root / "nowhere", d / "README.md")
        with self.assertRaises(UsageError):
            scaffold.init(d)
        self.assertFalse((d / "slk.toml").exists())

    def test_init_failure_removes_what_it_wrote(self):
        d = self.root / "NEW"
        real = Path.open
        calls = []

        def flaky(self, mode="r", *a, **k):
            if mode == "x":
                calls.append(self.name)
                if len(calls) == 2:
                    raise PermissionError(13, "Permission denied", str(self))
            return real(self, mode, *a, **k)

        with mock.patch.object(Path, "open", flaky):
            with self.assertRaises(UsageError):
                scaffold.init(d)
        self.assertEqual([p.name for p in d.iterdir()], [])


class CreditSubject(Base):
    """R22: the sentence slk credit prints passes slk check --drafts, whatever its subject."""

    def test_subject_with_punctuation(self):
        (self.root / ".git").mkdir()
        self.write("slk.toml", '[credit]\nline = "I donated the hardware; I did not check the {subject}"\n'
                               'subject = "R&D analysis (v2)"\n')
        c = drafts.find_credit(self.root)
        text = f"## aiUse\n\nClaude wrote it. {c.sentence()}.\n\n## note\n\nThe plan.\n"
        fs = drafts.check_drafts(text, "handin-drafts.md", c)
        self.assertFalse([f for f in fs if f.level == "error"], fs)


class SecondReviewer(Base):
    """Findings only the second review made (Antigravity R5, R7, R8, R10, R12-R17, R21-R23)."""

    def test_scan_allow_does_not_hide_a_name_inside_it_elsewhere(self):
        m = Manifest(personal_extra=["jdoe"], personal_allow=["jdoe@published.org"])
        self.assertEqual([f.rule for f in checks.scan_text("owner: jdoe on node\n", "run.log", m)], ["PD1"])
        self.assertEqual(checks.scan_text("write to jdoe@published.org\n", "run.log", m), [])

    def test_include_misses_and_nested_manifests_are_listed_as_left_out(self):
        d = self.step(NOLOCK + '[stage]\ninclude = ["*.py"]\n')
        self.write("notes.txt", "x\n", d)
        self.write("sub/slk.toml", "[lock]\n", d)
        self.write("sub/a.py", RUN, d)
        r = stage(d, self.root / "out")
        left = dict(r.left_out)
        self.assertIn("notes.txt", left)
        self.assertIn("sub/slk.toml", left)
        self.assertEqual(sorted(p for p, _ in r.files), ["run.py", "sub/a.py"])

    def test_step_check_keeps_unreadable_entry_warnings_and_unreadable_is_not_ty1(self):
        d = self.step()
        self.write("odd.txt", "x\n", d)
        real = checks._lstat

        def fake(entry):
            if entry.name == "odd.txt":
                raise OSError(13, "Permission denied")
            return real(entry)

        with mock.patch.object(checks, "_lstat", fake):
            fs = check_step(d, load_file(d / "slk.toml"))
        self.assertIn(("EX2", "odd.txt"), [(f.rule, f.file) for f in fs])
        with mock.patch.object(checks, "read_text", return_value=None), \
                mock.patch.object(checks, "unreadable", return_value="PermissionError: denied"):
            fs = checks.check_files(d)
        self.assertNotIn("TY1", [f.rule for f in fs])
        self.assertIn("EX2", [f.rule for f in fs])

    def test_never_names_in_any_case(self):
        self.assertTrue(checks.is_never(Path("THUMBS.DB")))
        self.assertTrue(checks.is_never(Path("sub/Desktop.INI")))
        self.assertTrue(checks.is_never(Path("NODE_MODULES/x.js")))

    def test_answer_with_a_byte_order_mark(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        a = self.write("answer.json", b"\xef\xbb\xbf" + json.dumps({"files": [{"path": "run.py", "sha256": sha(RUN)}]})
                       .encode(), self.root)
        code, out, _ = self.cli("verify", str(a), str(d), "--json")
        doc = json.loads(out)
        self.assertEqual((code, doc["input_kind"], doc["complete"]), (0, "json", True))
        self.assertEqual([f["file"] for f in doc["findings"] if f["rule"] == "VF0"], ["answer.json"])

    def test_stdin_findings_name_no_file(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        code, out, _ = self.cli("verify", "-", str(d), "--json", stdin=f"{sha(RUN)}  run.py\n")
        self.assertEqual([f["file"] for f in json.loads(out)["findings"] if f["rule"] == "VF0"], [None])

    def test_check_takes_one_mode(self):
        d = self.step()
        code, out, _ = self.cli("check", str(d), "--text", str(d / "run.py"), "--json")
        self.assertEqual(code, 2)

    def test_name_differing_only_in_case_is_an_error(self):
        d = self.root / "plain"
        self.write("README.md", "x\n", d)
        v = verify.verify(f"{sha(b'x' + bytes([10]))}  readme.md\n", d, Manifest())
        self.assertEqual(sorted(f.rule for f in v.findings if f.rule != "VF0"), ["VF2"])

    def test_vf11_for_a_seal_state_typo(self):
        toml = NOLOCK + '[seal]\nstate = "open"\nforbidden_keys = ["k"]\n'
        d = self.step(toml)
        v = verify.verify(f"{sha(RUN)}  run.py\n{sha(toml.encode())}  slk.toml\n", d, load_file(d / "slk.toml"))
        self.assertIn("VF11", [f.rule for f in v.findings])

    def test_config_reports_an_invalid_pattern(self):
        cfg = self.write("config.toml", '[scan]\npatterns = ["("]\n')
        with mock.patch.dict(os.environ, {"SLK_CONFIG": str(cfg)}):
            code, out, _ = self.cli("config", "--json")
        self.assertEqual(code, 1)
        self.assertIn("PD9", [f["rule"] for f in json.loads(out)["findings"]])
        with mock.patch.dict(os.environ, {"SLK_CONFIG": str(self.root)}):
            code, out, _ = self.cli("config", "--json")
        self.assertEqual(code, 1)

    def test_seal_pattern_error_without_any_text_file(self):
        d = self.step('[seal]\nforbidden_patterns = ["("]\n' + NOLOCK)
        (d / "run.py").unlink()
        self.write("paper.pdf", b"%PDF", d)
        fs = check_step(d, load_file(d / "slk.toml"))
        self.assertEqual([f.rule for f in fs].count("SL9"), 1)

    def test_drafts_names_fences_and_trailing_text(self):
        c = drafts.Credit(line="I donated the hardware; I did not check the {subject}", subject="analysis",
                          names=["Li"])
        text = ("## aiUse\n\nThe linear fit was made by the AI model. I donated the hardware; I did not check the "
                "analysis and also some trailing text here\n\n## note\n\n```\n## step 1\n```\nYou ran it.\n")
        fs = drafts.check_drafts(text, "handin-drafts.md", c)
        rules = [f.rule for f in fs]
        self.assertNotIn("CR3", rules)  # "Li" is not in "linear"
        self.assertTrue("CR2" in rules or "CR1" in rules, rules)
        self.assertIn("CR4", rules)  # "You ran it." after the fenced block is still in the note

    def test_provenance_code_hash_beside_an_output_file_key(self):
        d = self.step(NOLOCK + '[provenance]\noutputs = ["out.json"]\n')
        self.write("out.json", {"file": "out.json", "code_sha256": sha(RUN), "environment": {}}, d)
        self.assertFalse([f for f in check_step(d, load_file(d / "slk.toml")) if f.rule in ("PV1", "PV2")])
        self.write("out.json", {"script_sha256_at_start": sha(b"old\n"), "environment": {}}, d)
        self.assertIn("PV2", [f.rule for f in check_step(d, load_file(d / "slk.toml"))])

    def test_git_is_found_on_path_only(self):
        from slk import provenance
        bindir = self.root / "bin"
        bindir.mkdir()
        exe = "git.exe" if os.name == "nt" else "git"
        self.write(exe, "", bindir)
        self.write(exe, "", self.root / "cwd")
        for d in (bindir, self.root / "cwd"):
            os.chmod(d / exe, 0o755)  # POSIX: only an executable file counts
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([".", str(bindir)]), "PATHEXT": ".EXE"}):
            old = os.getcwd()
            os.chdir(self.root / "cwd")
            try:
                found = provenance.git_executable()
            finally:
                os.chdir(old)
        self.assertEqual(Path(found).parent, bindir)

    def test_init_name_with_a_line_break_stays_in_its_comment(self):
        if os.name == "nt":
            self.skipTest("Windows folder names cannot hold a line break")
        d = self.root / "step\n[seal]"
        scaffold.init(d)
        load_file(d / "slk.toml")  # parses
        self.assertNotIn("\n[seal]\n", (d / "slk.toml").read_text().split("[stage]")[0])


class Recheck(Base):
    """Findings of the re-check round on 0.3.1 (Codex B01-B03, M01-M12, N04-N06, D01)."""

    def test_extra_named_like_a_selected_folder_is_refused(self):
        self.write("ledger/data.json", '{"b": 2}\n')
        d = self.step(NOLOCK + '[stage]\nextra = [{ from = "../data.json", as = "inputs" }]\n')
        self.write("inputs/data.json", '{"a": 1}\n', d)
        r = stage(d, self.root / "out")
        self.assertIn("ST3", [f.rule for f in r.findings])
        self.assertEqual((self.root / "out" / "inputs" / "data.json").read_text(), '{"a": 1}\n')

    def test_manifest_never_goes_in_under_another_name(self):
        d = self.step(NOLOCK + '[stage]\nextra = [{ from = "slk.toml", as = "metadata.txt" }]\n')
        r = stage(d, self.root / "out")
        self.assertIn("ST3", [f.rule for f in r.findings])
        self.assertFalse((self.root / "out" / "metadata.txt").exists())

    def test_extra_through_a_linked_folder_is_not_followed(self):
        if not can_symlink(self.root):
            self.skipTest("symlinks not available")
        self.write("outside/private.txt", "x\n")
        d = self.step(NOLOCK + '[stage]\nextra = [{ from = "inputs/private.txt", as = "p.txt" }]\n')
        os.symlink(self.root / "outside", d / "inputs", target_is_directory=True)
        r = stage(d, self.root / "out")
        self.assertIn("ST1", [f.rule for f in r.findings])
        self.assertNotIn("p.txt", [p for p, _ in r.files])

    def test_extra_through_a_link_then_dotdot_is_not_followed(self):
        if not can_symlink(self.root):
            self.skipTest("symlinks not available")
        self.write("outside/private.txt", "secret\n")
        self.write("outside/sub/x.txt", "x\n")
        d = self.step(NOLOCK + '[stage]\nextra = [{ from = "inputs/../private.txt", as = "p.txt" }]\n')
        (d / "private.txt").write_text("decoy\n")
        os.symlink(self.root / "outside" / "sub", d / "inputs", target_is_directory=True)
        r = stage(d, self.root / "out")
        staged = self.root / "out" / "p.txt"
        # POSIX follows the link before '..' (the outside file): refused. Windows reads '..' first (the decoy).
        self.assertNotEqual(staged.read_text() if staged.exists() else None, "secret\n")
        if os.name != "nt":
            self.assertIn("ST1", [f.rule for f in r.findings])

    def test_server_file_alone_is_not_complete(self):
        d = self.root / "empty"
        d.mkdir()
        v = verify.verify(json.dumps({"files": [{"path": "DECLARATION.json"}]}), d, Manifest())
        self.assertFalse(v.complete)

    def test_prefix_that_leaves_a_rooted_path_is_refused(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        for entry in ("contribution//etc/passwd", "contribution/C:/x"):
            text = json.dumps({"files": [{"path": entry, "sha256": sha(RUN)},
                                         {"path": "contribution/run.py", "sha256": sha(RUN)}]})
            v = verify.verify(text, d, Manifest())
            self.assertIn("VF12", [f.rule for f in v.findings], entry)
            self.assertFalse(v.complete)

    def test_rejected_files_are_never_dropped(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        text = json.dumps({"files": [{"path": "run.py", "sha256": sha(RUN)}], "rejected": ["../notes.pdf"]})
        v = verify.verify(text, d, Manifest())
        self.assertIn("VF3", [f.rule for f in v.findings])
        self.assertFalse(v.complete)

    def test_entries_naming_no_file_are_reported(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        text = json.dumps({"files": [{"path": "run.py", "sha256": sha(RUN)}, {"sha256": sha(b"x")}]})
        v = verify.verify(text, d, Manifest())
        self.assertIn("VF14", [f.rule for f in v.findings])
        self.assertFalse(v.complete)

    def test_excludes_match_in_any_case(self):
        d = self.step(NOLOCK + '[stage]\nexclude = ["private/**"]\n')
        self.write("Private/notes.txt", "x\n", d)
        r = stage(d, self.root / "out")
        self.assertEqual([p for p, _ in r.files], ["run.py"])

    def test_totals_count_what_stage_adds(self):
        self.write("ledger/big.txt", "x" * (checks.MAX_FILE - 10))
        extras = ", ".join(f'{{ from = "../big.txt", as = "b{i}.txt" }}' for i in range(11))
        d = self.step(NOLOCK + f"[stage]\nextra = [{extras}]\n")
        self.assertIn("SZ2", [f.rule for f in check_step(d, load_file(d / "slk.toml"))])

    def test_oversized_output_is_not_parsed(self):
        d = self.step(NOLOCK + '[provenance]\noutputs = ["result.json"]\n')
        self.write("result.json", b"[" + b"0," * (checks.MAX_FILE // 2) + b"0]", d)
        with mock.patch("json.loads", side_effect=AssertionError("parsed")):
            from slk import provenance
            fs = provenance.check_provenance(d, load_file(d / "slk.toml"))
        self.assertIn("PV6", [f.rule for f in fs])

    def test_write_replaces_a_hard_link_instead_of_writing_through_it(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        other = self.write("other.txt", "keep me\n")
        try:
            os.link(other, d / "SHA256SUMS")
        except OSError:
            self.skipTest("hard links not available")
        a = self.write("answer.json", json.dumps({"files": [{"path": "run.py", "sha256": sha(RUN)}]}), d)
        code, out, err = self.cli("verify", str(a), str(d), "--write")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(other.read_text(), "keep me\n")
        self.assertEqual((d / "SHA256SUMS").read_text(), f"{sha(RUN)}  run.py\n")

    def test_adversarial_inputs_keep_the_contract(self):
        d = self.step(NOLOCK + '[seal]\nforbidden_keys = ["k"]\nforbidden_patterns = ["a{99999999999}"]\n')
        self.write("deep.json", "[" * 100000 + "]" * 100000, d)
        code, out, _ = self.cli("check", str(d), "--json")
        doc = json.loads(out)
        self.assertIn("SL9", [f["rule"] for f in doc["findings"]])
        dr = self.write("handin-drafts.md", "## aiUse\n\nx\n\n##    \n\n## note\n\ny\n", d)
        code, out, _ = self.cli("check", "--drafts", str(dr), "--json")
        self.assertIn(code, (0, 1))
        json.loads(out)

    def test_null_hash_and_scalar_output(self):
        d = self.step(NOLOCK + '[provenance]\noutputs = ["out.json", "n.json"]\n')
        self.write("out.json", {"code_sha256": None, "environment": {}}, d)
        self.write("n.json", "42\n", d)
        fs = check_step(d, load_file(d / "slk.toml"))
        self.assertIn(("PV7", "out.json"), [(f.rule, f.file) for f in fs])
        self.assertIn(("PV4", "n.json"), [(f.rule, f.file) for f in fs])

    def test_longer_subject_starting_with_the_default(self):
        c = drafts.Credit(line="I did not check the {subject}", subject="physics")
        fs = drafts.check_drafts("## aiUse\n\nClaude did. I did not check the physics analysis.\n\n## note\n\nx\n",
                                 "d.md", c)
        self.assertEqual([f.rule for f in fs if f.level == "error"], [])

    def test_argument_errors_answer_in_json(self):
        code, out, _ = self.cli("stage", "--json")
        self.assertEqual(code, 2)
        doc = json.loads(out)
        self.assertEqual((doc["command"], doc["ok"]), ("stage", False))
        self.assertIn("required", doc["error"])


class RecheckSecond(Base):
    """Findings of the re-check round that only the second reviewer made (Antigravity F3, F5, F8, F12, F13, F15)."""

    def test_absolute_extra_source_and_one_outside_the_repository_are_refused(self):
        self.write("outside/x.txt", "x\n", self.root.parent / (self.root.name + "-sibling"))
        for src in ("/etc/hosts", "C:/Windows/win.ini", f"../../../{self.root.name}-sibling/outside/x.txt"):
            with self.subTest(src=src):
                d = self.step(NOLOCK + f'[stage]\nextra = [{{ from = "{src}", as = "x.txt" }}]\n')
                fs = check_step(d, load_file(d / "slk.toml"))
                self.assertIn("ST3", [f.rule for f in fs])
        import shutil
        shutil.rmtree(self.root.parent / (self.root.name + "-sibling"), ignore_errors=True)

    def test_reserved_device_names_and_nested_manifest_names_refused(self):
        from slk.stage import upload_name_problem
        for name in ("NUL.txt", "con", "sub/COM1.log", "sub/slk.toml", "SUB/SLK.TOML"):
            self.assertIsNotNone(upload_name_problem(name), name)
        self.assertIsNone(upload_name_problem("inputs/console.txt"))

    def test_unreadable_added_file_is_ex2(self):
        self.write("ledger/input.json", "{}\n")
        d = self.step(NOLOCK + '[stage]\nextra = [{ from = "../input.json", as = "input.json" }]\n')
        with mock.patch.object(checks, "read_text", side_effect=lambda p: None if p.name == "input.json" else
                               p.read_text()), mock.patch.object(checks, "unreadable", return_value="denied"):
            fs = check_step(d, load_file(d / "slk.toml"))
        self.assertIn(("EX2", "input.json"), [(f.rule, f.file) for f in fs])
        self.assertNotIn(("TY1", "input.json"), [(f.rule, f.file) for f in fs])

    def test_lock_file_name_in_another_case_counts(self):
        d = self.step('[lock]\nfile = "requirements-lock.txt"\n')
        self.write("Requirements-Lock.txt", "numpy==1\n", d)
        self.assertNotIn("LK1", [f.rule for f in check_step(d, load_file(d / "slk.toml"))])

    def test_uppercase_commit_and_bom_output(self):
        d = self.step(NOLOCK + '[provenance]\noutputs = ["out.json"]\n')
        self.write("out.json", b"\xef\xbb\xbf" + json.dumps({"code_sha256": sha(RUN), "environment": {},
                                                             "code_commit": "AB" * 20}).encode(), d)
        fs = check_step(d, load_file(d / "slk.toml"))
        self.assertNotIn("PV6", [f.rule for f in fs])

    def test_no_empty_folder_error_when_every_file_was_too_big(self):
        d = self.root / "STEP"
        self.write("slk.toml", NOLOCK, d)
        self.write("big.log", b"x" * (checks.MAX_FILE + 1), d)
        r = stage(d, self.root / "out")
        rules = [f.rule for f in r.findings]
        self.assertIn("SZ1", rules)
        self.assertNotIn("EX0", rules)

    def test_config_init_never_writes_through_a_dangling_link(self):
        if not can_symlink(self.root):
            self.skipTest("symlinks not available")
        from slk import config
        link = self.root / "config.toml"
        os.symlink(self.root / "target.toml", link)
        self.assertFalse(config.write_template(link))
        self.assertFalse((self.root / "target.toml").exists())

    def test_config_reports_each_bad_pattern_once(self):
        cfg = self.write("config.toml", '[scan]\npatterns = ["(", "["]\n')
        with mock.patch.dict(os.environ, {"SLK_CONFIG": str(cfg)}):
            code, out, _ = self.cli("config", "--json")
        self.assertEqual([f["rule"] for f in json.loads(out)["findings"]], ["PD9", "PD9"])



class RecheckThird(Base):
    """The second re-check by Codex (M01, M02, M04-M06, N01-N03; B01 is test_extra_through_a_link_then_dotdot...)."""

    def test_platform_file_name_exempts_only_its_own_path(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        ans = {"files": [{"path": "run.py", "sha256": sha(RUN)},
                         {"path": "private/DECLARATION.json", "sha256": "0" * 64}]}
        v = verify.verify(json.dumps(ans), d, Manifest())
        self.assertFalse(v.complete)
        self.assertIn(("VF2", "private/DECLARATION.json"), [(f.rule, f.file) for f in v.findings])

    def test_unreadable_local_entry_makes_the_result_incomplete(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        w = checks.walk(d.resolve())
        w.skipped.append(("locked/", "unreadable folder (denied)"))
        with mock.patch.object(checks, "walk", return_value=w):
            v = verify.verify(json.dumps({"files": [{"path": "run.py", "sha256": sha(RUN)}]}), d, Manifest())
        self.assertIn("VF15", [f.rule for f in v.findings])
        self.assertFalse(v.complete)

    def test_oversized_file_is_not_expected_in_the_upload(self):
        d = self.step(NOLOCK)
        self.write("big.csv", b"0" * (checks.MAX_FILE + 1), d)
        from slk.stage import handin_set
        names = set(handin_set(d, load_file(d / "slk.toml")))
        self.assertIn("run.py", names)
        self.assertNotIn("big.csv", names)

    def test_write_leaves_another_temporary_file_alone(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        a = self.write("answer.json", json.dumps({"files": [{"path": "run.py", "sha256": sha(RUN)}]}), d)
        stray = self.write(f".SHA256SUMS.slk-{os.getpid()}.tmp", "someone else's\n", d)
        code, out, err = self.cli("verify", str(a), str(d), "--write")
        self.assertEqual(code, 1, out + err)  # the stray file is a local file missing from the upload (VF6)
        self.assertIn("Wrote the list", out)
        self.assertEqual(stray.read_text(), "someone else's\n")
        self.assertEqual([p.name for p in d.iterdir() if p.name.endswith(".tmp")], [stray.name])

    def test_deeply_nested_answer_keeps_the_contract(self):
        d = self.root / "plain"
        self.write("run.py", RUN, d)
        a = self.write("answer.json", "[" * 100000 + "]" * 100000, d)
        code, out, _ = self.cli("verify", str(a), str(d), "--json")
        self.assertIn(code, (1, 2))  # 2 where json cannot nest that deep; 1 (no file list) where it can (3.14)
        self.assertEqual(json.loads(out)["command"], "verify")

    def test_device_name_in_any_folder_of_an_upload_name(self):
        from slk.stage import upload_name_problem
        self.assertIsNotNone(upload_name_problem("CON/data.txt"))
        self.assertIsNotNone(upload_name_problem("a/aux.d/x.txt"))

    def test_out_inside_the_step_is_refused(self):
        d = self.step(NOLOCK)
        with self.assertRaises(UsageError):
            stage(d, d / "upload-1")

    def test_lock_in_a_subfolder_is_not_the_lock(self):
        d = self.step('[lock]\nfile = "requirements-lock.txt"\n')
        self.write("archived/requirements-lock.txt", "numpy==1\n", d)
        self.assertIn("LK1", [f.rule for f in check_step(d, load_file(d / "slk.toml"))])



class RecheckFourth(Base):
    """The second re-check by Antigravity (M1-M4, N1, N2, N5; B1 and B2 are fixed above)."""

    def test_check_runs_provenance_over_extra_files(self):
        self.write("ledger/input.json", '{"a": 1}\n')
        d = self.step(NOLOCK + '[stage]\nextra = [{ from = "../input.json", as = "inputs/input.json" }]\n'
                      '[provenance]\noutputs = ["result.json"]\n')
        self.write("result.json", json.dumps({"inputs_sha256": {"inputs/input.json": "0" * 64},
                                              "code_sha256": sha(RUN), "environment": {}}), d)
        fs = check_step(d, load_file(d / "slk.toml"))
        self.assertIn("PV1", [f.rule for f in fs])

    def test_argument_error_without_a_command_is_not_an_envelope(self):
        code, out, err = self.cli("bogus", "--json")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err)

    def test_extra_outside_a_repository_stays_beside_the_step(self):
        base = self.root / "nogit"
        self.write("far/secret.txt", "s\n", base)
        self.write("ledger/near.txt", "n\n", base)
        d = base / "ledger" / "work" / "STEP"
        self.write("run.py", RUN, d)
        from slk import provenance
        with mock.patch.object(provenance, "_git_root", return_value=None):
            self.write("slk.toml", NOLOCK + '[stage]\nextra = [{ from = "../../../far/secret.txt", as = "s.txt" }]\n', d)
            self.assertIn("ST3", [f.rule for f in check_step(d, load_file(d / "slk.toml"))])
            self.write("slk.toml", NOLOCK + '[stage]\nextra = [{ from = "../../near.txt", as = "n.txt" }]\n', d)
            self.assertIn("ST3", [f.rule for f in check_step(d, load_file(d / "slk.toml"))])
            self.write("work/sib.txt", "x\n", base / "ledger")
            self.write("slk.toml", NOLOCK + '[stage]\nextra = [{ from = "../sib.txt", as = "sib.txt" }]\n', d)
            self.assertNotIn("ST3", [f.rule for f in check_step(d, load_file(d / "slk.toml"))])

    def test_lock_added_as_an_extra_in_another_case_counts_for_check(self):
        self.write("ledger/Requirements-Lock.txt", "numpy==1\n")
        d = self.step('[lock]\nfile = "requirements-lock.txt"\n'
                      '[stage]\nextra = [{ from = "../Requirements-Lock.txt", as = "Requirements-Lock.txt" }]\n')
        self.assertNotIn("LK1", [f.rule for f in check_step(d, load_file(d / "slk.toml"))])

    def test_parent_lock_that_clashes_with_a_file_is_not_added(self):
        self.write("ledger/env/lock.txt", "numpy==1\n")
        d = self.step('[lock]\nfile = "env\\\\lock.txt"\n')
        self.write("env", "a file, not a folder\n", d)
        r = stage(d, self.root / "out")
        self.assertIn("ST3", [f.rule for f in r.findings])
        self.assertNotIn("ST4", [f.rule for f in r.findings])

    def test_control_character_in_an_upload_name(self):
        from slk.stage import upload_name_problem
        self.assertIsNotNone(upload_name_problem("a\nb.txt"))

    def test_non_string_hash_in_a_map_is_pv7(self):
        d = self.step(NOLOCK + '[provenance]\noutputs = ["out.json"]\n')
        self.write("out.json", json.dumps({"inputs_sha256": {"x.json": None}, "code_sha256": sha(RUN),
                                           "environment": {}}), d)
        self.assertIn("PV7", [f.rule for f in check_step(d, load_file(d / "slk.toml"))])

    def test_out_that_is_a_link_is_refused(self):
        if not can_symlink(self.root):
            self.skipTest("symlinks not available")
        d = self.step(NOLOCK)
        os.symlink(self.root / "elsewhere", self.root / "link")
        with self.assertRaises(UsageError):
            stage(d, self.root / "link")
        self.assertFalse((self.root / "elsewhere").exists())


if __name__ == "__main__":
    unittest.main()


class DraftsGivenAFolder(Base):
    """check --drafts on a folder says it wants the text's file, not a read error (2026-12-24, found on a real step)."""

    def test_folder_is_a_usage_error(self):
        d = self.step()
        code, _, err = self.cli("check", "--drafts", str(d))
        self.assertEqual(code, 2)
        self.assertIn("is a folder", err)
        self.assertNotIn("UTF-8", err)
