"""Command line: slk check, stage, verify, init, credit, config.

Every command keeps one output contract (findings.py): exit 0 when there is no error, 1 when a check found an error,
2 on a usage problem; with --json, one JSON object (the envelope) on standard output.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import tomllib
from pathlib import Path

from slk import __version__, checks, config, drafts, scaffold, verify
from slk.findings import (EXIT_ERRORS, EXIT_OK, EXIT_USAGE, NOTE, Finding, UsageError, envelope, exit_code,
                          has_errors, render_text, usage_envelope)
from slk.manifest import NAME, Manifest, find, load_file
from slk.stage import check_step, is_step_folder, run_checks, stage


class _ArgumentError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class _Parser(argparse.ArgumentParser):
    """argparse, but an argument error is raised so that main can answer with the JSON envelope under --json."""

    def error(self, message):
        raise _ArgumentError(f"{self.prog}: error: {message}")


def _parser() -> argparse.ArgumentParser:
    ap = _Parser(prog="slk", description="Contributor checks for Synthesis Lab ledgers.")
    ap.add_argument("--version", action="version", version=f"slk {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=_Parser)

    c = sub.add_parser("check", help="check a folder before upload, or an outgoing text with --text")
    c.add_argument("folder", nargs="?", type=Path, help="the folder to check (a step folder or a staged folder)")
    c.add_argument("--text", metavar="FILE", help="check one outgoing text instead (a note, message, "
                                                  "suggestion); '-' reads standard input")
    c.add_argument("--drafts", metavar="FILE", help="check hand-in drafts (## aiUse and ## note sections): the "
                                                    "credit sentence from slk.toml [credit], and the note's voice; "
                                                    "also runs the --text checks on the file")
    c.add_argument("--manifest", type=Path, help="slk.toml to use (default: the folder's own; with --text, the "
                                                 "nearest slk.toml from the text's folder upward, or from the "
                                                 "current folder for '-', stopping at the repository root)")
    c.add_argument("--repo", type=Path, help="git repository for commit checks (default: the folder's)")
    c.add_argument("--json", action="store_true", help="the result as JSON (see docs/usage.md)")

    s = sub.add_parser("stage", help="build the clean upload folder from a step folder, then check it")
    s.add_argument("step", type=Path, help="the step's folder")
    s.add_argument("--out", type=Path, help="where to build it (default: a fresh folder under the temp dir)")
    s.add_argument("--json", action="store_true", help="the result as JSON")

    v = sub.add_parser("verify", help="check an upload's answer (or a SHA256SUMS list) against the local files")
    v.add_argument("answer", help="the upload's JSON answer, or a checksum list ('<sha256>  <path>' lines); "
                                  "'-' reads standard input")
    v.add_argument("folder", nargs="?", type=Path, help="the step folder or staged folder (default: the answer's "
                                                        "folder; the current folder for '-')")
    v.add_argument("--manifest", type=Path, help="slk.toml to use for [verify] (default: the folder's own)")
    v.add_argument("--seeded", action="append", default=[], metavar="LIST",
                   help="for a revision: the checksum list (or saved upload answer) of the contribution it revises; a "
                        "listed file with no local copy and the same path and hash there is carried over, not missing "
                        "(may be given more than once; adds to [verify] seeded)")
    v.add_argument("--write", nargs="?", const="", metavar="FILE",
                   help="also write the list as a normalized SHA256SUMS (default: SHA256SUMS beside the answer); "
                        "it takes the next word as FILE, so write --write=FILE or put it last")
    v.add_argument("--json", action="store_true", help="the result as JSON")

    i = sub.add_parser("init", help="start a new step folder: slk.toml, README.md, handin-drafts.md")
    i.add_argument("step", type=Path, help="the folder to create (or an existing one without these files)")
    i.add_argument("--json", action="store_true", help="the result as JSON")

    r = sub.add_parser("credit", help="print the credit sentence from the nearest slk.toml [credit] table")
    r.add_argument("where", nargs="?", type=Path, default=Path("."), help="a file or folder to look up from")
    r.add_argument("--subject", help="replace {subject} (default: the table's subject)")
    r.add_argument("--json", action="store_true", help="the result as JSON")

    g = sub.add_parser("config", help="show where your user config is read from, and what it holds (counts)")
    g.add_argument("--init", action="store_true", help="write a commented template there if there is none")
    g.add_argument("--json", action="store_true", help="the result as JSON")
    return ap


COMMANDS: dict = {}


def _command(name):
    def deco(fn):
        COMMANDS[name] = fn
        return fn
    return deco


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # a path the console's code page cannot show must not crash the output
        try:
            stream.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError):
            pass
    args = list(sys.argv[1:] if argv is None else argv)
    ap = _parser()
    try:
        a = ap.parse_args(args)
    except _ArgumentError as e:
        cmd = next((x for x in args if x in COMMANDS), "")
        options = args[:args.index("--")] if "--" in args else args
        if "--json" in options and cmd:  # the envelope names its command; with none recognised, standard error
            _print_json(usage_envelope(cmd, e.message))
        else:
            ap.print_usage(sys.stderr)
            print(e.message, file=sys.stderr)
        return EXIT_USAGE
    try:
        return COMMANDS[a.cmd](a)
    except UsageError as e:
        return _usage(a, e.message)
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:  # an slk.toml read on the way (a [credit] table)
        return _usage(a, f"slk {a.cmd}: an slk.toml could not be read: {e}")
    except OSError as e:  # a file or folder that could not be read or written: a usage problem, with its path
        where = f" ({e.filename})" if e.filename else ""
        return _usage(a, f"slk {a.cmd}: {e.strerror or e.__class__.__name__}{where}")


def _usage(a, message: str) -> int:
    if getattr(a, "json", False):
        _print_json(usage_envelope(a.cmd, message))
    else:
        print(message, file=sys.stderr)
    return EXIT_USAGE


def _print_json(d: dict) -> None:
    print(json.dumps(d, indent=2))


@_command("config")
def _config(a) -> int:
    p = config.default_path()
    if p is None:
        if a.json:
            _print_json(envelope("config", [], path=None, exists=False, strings=0, patterns=0, allowed=0,
                                 written=False))
        else:
            print(f"slk config: {config.ENV} is set but empty, so no user config is read")
        return EXIT_OK
    written = config.write_template(p) if a.init else False
    uc = config.load_user(p)
    fs = [Finding("error", "PD9", f"the user config could not be read: {uc.error}")] if uc.error else []
    fs += [Finding("error", "PD9", f"user config pattern {checks._mask(r)!r} is not a valid regular expression "
                                   "(shown shortened)") for r in uc.patterns if checks._compile(r) is None]
    if a.json:
        _print_json(envelope("config", fs, path=str(p), exists=p.is_file(), strings=len(uc.extra),
                             patterns=len(uc.patterns), allowed=len(uc.allow), written=written))
        return exit_code(fs)
    if a.init:
        print(f"wrote a template to {p}" if written else f"{p} exists; left as it is")
    if not p.exists():
        print(f"no user config at {p} (slk config --init writes a template)")
    elif uc.error:
        print(f"{p} could not be read: {uc.error}")
        return EXIT_ERRORS
    else:
        print(f"user config: {p}\n  {len(uc.extra)} strings, {len(uc.patterns)} patterns, {len(uc.allow)} allowed")
        for f in fs:
            print(f"  {f.level.upper()} {f.rule} {f.message}")
        if fs:
            return EXIT_ERRORS
    print(f"(set {config.ENV} to read another file)")
    return EXIT_OK


@_command("credit")
def _credit(a) -> int:
    c = drafts.find_credit(a.where)
    if not c.line:
        raise UsageError("slk credit: no [credit] table in any slk.toml up to the repository root")
    sentence = c.sentence(a.subject) + "."
    if a.json:
        _print_json(envelope("credit", [], sentence=sentence, subject=a.subject or c.subject,
                             path=str(c.path) if c.path else None))
    else:
        print(sentence)
    return EXIT_OK


def _manifest(a, folder: Path | None, text: str | None = None):
    """The manifest and a note naming it. --manifest wins; a folder uses its own slk.toml; --text looks from the
    text's folder (the current folder for standard input) upward to the repository root."""
    if a.manifest:
        p, how = a.manifest, "given with --manifest"
        if not p.is_file():
            raise UsageError(f"slk {a.cmd}: {p} is not a file")
    elif folder is not None:
        p, how = folder / NAME, "the folder's own"
    else:
        start = Path.cwd() if text in (None, "-") else Path(text).parent
        p, how = find(start), "found from the text's folder upward"
    if p is not None and p.is_file():
        return load_file(p), Finding(NOTE, "MF0", f"manifest: {_show(p)} ({how})")
    where = "in the folder" if folder is not None else "from the text's folder up to the repository root"
    return Manifest(), Finding(
        NOTE, "MF0", f"no {NAME} found {where}: checked without one (give --manifest to use a step's)")


def _source(answer: Path, folder: Path) -> str:
    """The answer file as findings name it: relative to the checked folder (the JSON root) when inside it, else its
    name."""
    try:
        return answer.resolve().relative_to(folder.resolve()).as_posix()
    except (ValueError, OSError):
        return answer.name


def _show(p: Path) -> str:
    try:
        return Path(os.path.relpath(p)).as_posix()
    except ValueError:  # another drive
        return str(p)


def _read(path: str, cmd: str) -> str:
    """A text as UTF-8, from a file or standard input ('-'), whatever the console's code page; a leading byte-order
    mark (Notepad, PowerShell 5's Out-File) is dropped."""
    if path != "-" and Path(path).is_dir():
        raise UsageError(f"slk {cmd}: {path} is a folder; give the text's file (for example its handin-drafts.md)")
    try:
        data = sys.stdin.buffer.read() if path == "-" else Path(path).read_bytes()
        return data.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        what = "standard input" if path == "-" else path
        raise UsageError(f"slk {cmd}: {what} could not be read as UTF-8 ({e.__class__.__name__})") from None


@_command("check")
def _check(a) -> int:
    root = None
    if sum(x is not None for x in (a.drafts, a.text, a.folder)) > 1:
        raise UsageError("slk check: give one of a folder, --text FILE or --drafts FILE")
    if a.drafts:
        text = _read(a.drafts, "check")
        m, used = _manifest(a, None, a.drafts)
        where = None if a.drafts == "-" else a.drafts
        credit = drafts.find_credit(Path.cwd() if where is None else Path(where))
        fs = drafts.check_drafts(text, where, credit)
        # The credit sentence names the contributor on purpose: personal-detail hits inside it are not reported.
        exempt = drafts.credit_spans(text, credit)
        fs = checks.dedupe(fs + checks.scan_text(text, where, m, exempt=exempt)) + [checks.seal_reminder(m), used]
        fs += checks.seal_setup(m) + checks.scan_setup(m)
        mode = "drafts"
    elif a.text:
        text = _read(a.text, "check")
        m, used = _manifest(a, None, a.text)
        fs = checks.dedupe(checks.scan_text(text, None if a.text == "-" else a.text, m))
        fs += [checks.seal_reminder(m), used] + checks.seal_setup(m) + checks.scan_setup(m)
        mode = "text"
    else:
        if a.folder is None or not a.folder.is_dir():
            raise UsageError("slk check: give a folder, or --text FILE")
        m, used = _manifest(a, a.folder)
        if is_step_folder(a.folder):
            fs, mode = check_step(a.folder, m, repo=a.repo), "step"
        else:
            fs, mode = run_checks(a.folder, m, repo=a.repo), "folder"
        fs.append(used)
        root = str(a.folder.resolve())
    if a.json:
        _print_json(envelope("check", fs, mode=mode, root=root))
    else:
        print(render_text(fs))
    return exit_code(fs)


@_command("stage")
def _stage(a) -> int:
    if not a.step.is_dir():
        raise UsageError(f"slk stage: {a.step} is not a folder")
    r = stage(a.step, a.out)
    if a.json:
        _print_json(envelope("stage", r.findings, root=str(r.out), out=str(r.out),
                             files=[{"path": p, "bytes": b} for p, b in r.files],
                             left_out=[{"path": p, "why": w} for p, w in r.left_out]))
        return exit_code(r.findings)
    print(f"Staged {len(r.files)} files ({sum(b for _, b in r.files) / 1e3:.1f} kB) in {r.out}")
    for p, b in r.files:
        print(f"  {p}  ({b} bytes)")
    if r.left_out:
        print("Left out:")
        for p, w in r.left_out:
            print(f"  {p}: {w}")
    print()
    print(render_text(r.findings))
    if not has_errors(r.findings):
        print(f"\nNext: upload {r.out} with the upload command from your connector (requestContributionUpload), "
              f"save its JSON answer, and run: slk verify ANSWER {a.step}")
    return exit_code(r.findings)


@_command("verify")
def _verify(a) -> int:
    # --write takes an optional value, so "--write ANSWER FOLDER" or "ANSWER --write FOLDER" silently shifts the
    # words: catch both before anything is read or written (the first would otherwise write over the answer).
    if a.answer != "-" and Path(a.answer).is_dir():
        hint = ("; --write took the next word as its file: write --write=FILE, or put --write last"
                if a.write else "")
        raise UsageError(f"slk verify: {a.answer} is a folder, not an upload answer or checksum list{hint}")
    if a.write and Path(a.write).is_dir():
        raise UsageError(f"slk verify --write: {a.write} is a folder; --write takes a file "
                         f"(write --write=FILE, or put --write after the folder)")
    text = _read(a.answer, "verify")
    answer_path = None if a.answer == "-" else Path(a.answer)
    folder = a.folder if a.folder is not None else (answer_path.parent if answer_path else Path.cwd())
    if not folder.is_dir():
        raise UsageError(f"slk verify: {folder} is not a folder")
    m, used = _manifest(a, folder)
    seeded = []
    base = m.path.parent if m.path is not None else folder
    for given, path in ([(s, base / s) for s in m.verify_seeded] + [(s, Path(s)) for s in a.seeded]):
        if given == "-" or not path.is_file():
            raise UsageError(f"slk verify: seeded list {given} is not a file" + (
                f" (read from [verify] seeded in {_show(m.path)}, relative to its folder)"
                if given in m.verify_seeded and m.path is not None else ""))
        seeded.append((_show(path), _read(str(path), "verify")))
    v = verify.verify(text, folder, m, source=None if answer_path is None else _source(answer_path, folder),
                      answer_path=answer_path, seeded=seeded)
    fs = v.findings + [used]
    written = None
    if a.write is not None:
        body = verify.sums_text(v.answer)
        if not body:
            raise UsageError("slk verify --write: the input lists no hashes to write")
        target = Path(a.write) if a.write else (answer_path.parent if answer_path else Path.cwd()) / "SHA256SUMS"
        if answer_path is not None and target.exists() and os.path.samefile(target, answer_path):
            raise UsageError(f"slk verify --write: {target} is the input itself; give another file (--write FILE)")
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise UsageError(f"slk verify --write: {target} is a link or not a file; give another file")
        # A new file beside the target, then renamed over it: an existing name (even a hard link) is replaced, never
        # written through.
        fd, name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".slk.tmp", dir=target.parent)
        tmp = Path(name)  # created by this run only, so removing it on failure removes nothing else
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(body)
            os.replace(tmp, target)
        finally:
            if tmp.exists():
                tmp.unlink()
        written = str(target)
    # The list is written even when verify found errors: it is the platform's record of the upload, not a claim that
    # the local files match. Both outputs say so.
    with_errors = written is not None and has_errors(fs)
    if a.json:
        _print_json(envelope("verify", fs, root=str(folder.resolve()), input_kind=v.answer.kind, complete=v.complete,
                             step_folder=v.step_folder, prefix=v.answer.prefix or None, uploaded=v.answer.uploaded,
                             written=written, written_with_errors=with_errors, files=[r.as_dict() for r in v.rows]))
    else:
        ready = ("the upload matches the local files" if v.complete else
                 "no mismatch found, but not every file was compared or listed (see the warnings)")
        print(render_text(fs, ready=ready, not_ready="the upload does NOT match"))
        if written:
            print(f"Wrote the list as the platform gave it ({body.count(chr(10))} files) to {written}.")
        if with_errors:
            print("Note: verify found errors, and the list was written all the same. It records what the platform "
                  "holds, not that the local files match: fix the errors (upload again if needed) and verify again.")
    return exit_code(fs)


@_command("init")
def _init(a) -> int:
    written = scaffold.init(a.step)
    if a.json:
        _print_json(envelope("init", [], root=str(a.step.resolve()), created=[p.name for p in written]))
        return EXIT_OK
    print(f"Created in {a.step}: " + ", ".join(p.name for p in written))
    print(f"Next: give the README its title and keep its status list current; set [lock] and [provenance] in "
          f"slk.toml as the step needs; run `slk check {a.step}` while working.")
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
