"""Provenance pass: do the hashes an output records match the files handed in beside it?

Output JSONs record provenance in several shapes; all of these are read:
  "code_sha256": "<hex>"                         one script; matched against the scripts in the folder
  "code_sha256": {"a.py": "<hex>", ...}          a map, also inputs_sha256 and any key ending in sha256
  {"file": "x", "sha256": "<hex>"}               a file with its hash, at any depth (also "path", "*_sha256*")
  "code_commit": "<40 hex>"                      checked to exist in our repository (upstream commits, which sit
                                                 beside a "url", are not)
  An environment block may be "environment", "env", or "python" and "platform" side by side.

Which files are outputs: those matching a [provenance] outputs pattern of slk.toml. A pattern is matched against
the file's name and against its path relative to the checked folder, at any depth, so "*.json" also takes
second-check/check.json, and "results/*.json" takes results/a.json (and, since * crosses folders,
results/x/a.json). With the default (outputs not set), a JSON with no hash, environment or provenance block is
taken for an input and skipped; when slk.toml sets outputs, every match is an output and is held to the required
keys.

Rules:
  PV1 a recorded hash differs from the file in the folder (the output is stale: rerun it)
  PV2 a single code_sha256 matches no script in the folder
  PV3 a file with a recorded hash is not in the folder (not checked; a note)
  PV4 an output lacks a required provenance key (a plain key anywhere; a dotted key, a.b, at that path from the top)
  PV5 a recorded commit does not exist in the repository
  PV6 an output JSON does not parse
  PV7 a *sha256* value is not a SHA-256
  PV8 a [provenance] outputs pattern set in slk.toml matches no file to hand in (the output does not exist yet, is
      left out, or the pattern is wrong); a warning
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from slk.checks import MAX_FILE, list_files
from slk.findings import ERROR, NOTE, WARNING, Finding
from slk.manifest import Manifest

HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")
HEX40 = re.compile(r"^[0-9a-fA-F]{40}$")
ALIASES = {"environment": {"environment", "env"}, "code_sha256": {"code_sha256", "script_sha256", "producer_sha256"}}
OWN_COMMIT_KEYS = {"code_commit", "producer_commit", "script_commit"}
CODE_EXT = {".py", ".r", ".jl", ".m", ".c", ".cpp", ".f90", ".sh", ".ipynb"}
CODE_KEYS = ("code_sha256", "script_sha256", "producer_sha256")  # and keys starting with them (script_sha256_at_start)


def sha256(path: Path) -> str | None:
    """The file's SHA-256, read in blocks; None if it cannot be read."""
    h = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
    except OSError:
        return None
    return h.hexdigest()


def is_output(rel: str, m: Manifest) -> bool:
    """rel is POSIX, relative to the checked folder; see the module docstring for the rule."""
    from slk.checks import glob_match
    return glob_match(rel, m.outputs)


def _claims(data) -> tuple[list[tuple[str, str, str]], list[tuple[str, str]], list[str], set[str], list[str]]:
    """(named claims: key, file, hash), (bare code hashes: key, hash), commits, all keys seen, and the keys whose
    value should be a SHA-256 and is not (hashes are compared in lower case)."""
    named, bare, commits, keys, malformed = [], [], [], set(), []

    def walk(x, parent_key=""):
        if isinstance(x, dict):
            keys.update(x.keys())
            fname = next((x[k] for k in ("file", "path", "filename") if isinstance(x.get(k), str)), None)
            for k, v in x.items():
                kl = k.lower()
                if "sha256" in kl and isinstance(v, dict):
                    for f, h in v.items():
                        if isinstance(h, str) and HEX64.match(h):
                            named.append((k, f, h.lower()))
                        elif not isinstance(h, (dict, list)):  # a string, number, true/false or null
                            malformed.append(f"{k}.{f}")
                elif "sha256" in kl and isinstance(v, str) and HEX64.match(v):
                    code_key = kl.startswith(CODE_KEYS)
                    # A code hash beside a "file" naming the output itself is still the code's hash.
                    if fname and not (code_key and Path(fname).suffix.lower() not in CODE_EXT):
                        named.append((k, fname, v.lower()))
                    elif code_key:
                        bare.append((k, v.lower()))
                elif "sha256" in kl and not isinstance(v, (dict, list)):
                    malformed.append(k)  # a string that is not a SHA-256, a number, null, true
                elif kl in OWN_COMMIT_KEYS and isinstance(v, str) and HEX40.match(v) and "url" not in x:
                    commits.append(v.lower())  # our own commit; an upstream commit (beside a url) is not checked
                walk(v, k)
        elif isinstance(x, list):
            for v in x:
                walk(v, parent_key)

    walk(data)
    return named, bare, commits, keys, malformed


def _resolve(folder: Path, out_rel: str, name: str, entries: dict[str, Path]) -> Path | None:
    """The file an output names, among the upload's files (upload name -> file): beside the output, from the
    folder's top, or the one file of that name."""
    name = name.replace("\\", "/")
    known = {_norm(folder / rel): p for rel, p in entries.items()}
    for base in ((folder / out_rel).parent, folder):
        p = known.get(_norm(base / name))
        if p is not None:
            return p
    hits = [p for rel, p in entries.items() if Path(rel).name == Path(name).name]
    return hits[0] if len(hits) == 1 else None


def _norm(p: Path) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(p)))


def git_executable() -> str | None:
    """git, found on PATH only. On Windows a bare name is looked for in the current folder first, so a git.exe in a
    checked folder could run instead; an absolute path from PATH avoids that."""
    exts = [e for e in (os.environ.get("PATHEXT") or ".EXE").split(os.pathsep) if e.upper() in (".EXE", ".COM")] \
        if os.name == "nt" else [""]
    for d in os.environ.get("PATH", "").split(os.pathsep):
        d = d.strip().strip('"')  # Windows allows quoted entries
        if not d or not os.path.isabs(d):
            continue
        for e in exts or [".EXE"]:
            c = os.path.join(d, "git" + e.lower())
            if os.path.isfile(c) and (os.name == "nt" or os.access(c, os.X_OK)):
                return c
    return None


def _git(args: list[str], **kw) -> subprocess.CompletedProcess | None:
    exe = git_executable()
    if exe is None:
        return None
    try:
        return subprocess.run([exe, "-c", "core.quotepath=false", *args], capture_output=True, timeout=10, **kw)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _git_root(start: Path) -> Path | None:
    r = _git(["-C", str(start), "rev-parse", "--show-toplevel"], text=True, encoding="utf-8", errors="replace")
    if r is None:
        return None
    return Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None


def _commit_exists(repo: Path, sha: str) -> bool | None:
    r = _git(["-C", str(repo), "cat-file", "-e", f"{sha}^{{commit}}"])
    return None if r is None else r.returncode == 0


def check_provenance(folder: Path, m: Manifest, repo: Path | None = None,
                     files: list[Path] | None = None, added: dict[str, Path] | None = None) -> list[Finding]:
    """files: the files to consider (default: the folder's, never-hand-in folders not entered); added: files from
    outside the folder that `stage` would add, by upload name, checked as if they were in the folder."""
    out: list[Finding] = []
    repo = repo or _git_root(folder)
    files = files if files is not None else list_files(folder)
    entries = {p.relative_to(folder).as_posix(): p for p in files}
    for k, p in (added or {}).items():
        entries.setdefault(k, p)
    scripts = {rel: sha256(p) for rel, p in entries.items() if p.suffix.lower() in CODE_EXT}
    if m.outputs_explicit:
        from slk.checks import glob_match
        for pat in m.outputs:
            if not any(glob_match(rel, [pat]) for rel in entries):
                out.append(Finding(WARNING, "PV8", f"no file to hand in matches [provenance] outputs {pat!r}: the "
                                                   "output does not exist yet (run the step), is left out of the "
                                                   "hand-in, or the pattern is wrong"))
    for rel, o in [(r, p) for r, p in entries.items() if is_output(r, m)]:
        try:
            if o.stat().st_size > MAX_FILE:
                out.append(Finding(WARNING, "PV6", "output over the size limit, not read; provenance not checked",
                                   rel))
                continue
            data = json.loads(o.read_text(encoding="utf-8-sig"))
            named, bare, commits, keys, malformed = _claims(data)
        except (ValueError, UnicodeDecodeError, OSError, RecursionError) as e:
            out.append(Finding(WARNING, "PV6", f"output does not parse as JSON ({e.__class__.__name__}); "
                                               "provenance not checked", rel))
            continue
        if not isinstance(data, (dict, list)):
            if m.outputs_explicit:
                out.append(Finding(WARNING, "PV4", "output is a single JSON value, not an object; it holds no "
                                                   "provenance", rel))
            continue
        if not m.outputs_explicit and not named and not bare and not any("sha256" in k.lower() for k in keys):
            if not _looks_like_output(data):
                continue
        for req in m.required:
            if "." in req:  # a dotted key is a path from the top level, e.g. "provenance.script_sha256_at_start"
                if not _has_path(data, req):
                    out.append(Finding(WARNING, "PV4", f"no {req!r} at that path in this output (provenance)",
                                       rel))
            elif not (ALIASES.get(req, {req}) & keys) and not (req == "environment" and {"python", "platform"} <= keys):
                out.append(Finding(WARNING, "PV4", f"no {req!r} anywhere in this output (provenance)", rel))
        for key in sorted(set(malformed)):
            out.append(Finding(WARNING, "PV7", f"{key} is not a SHA-256 (64 hexadecimal digits), so nothing was "
                                               "checked against it", rel))
        for key, fname, h in named:
            p = _resolve(folder, rel, fname, entries)
            if p is None:
                out.append(Finding(NOTE, "PV3", f"{key}: {fname} is not in the folder, so its hash was not "
                                                "checked", rel))
            elif (got := sha256(p)) is None:
                out.append(Finding(WARNING, "PV3", f"{key}: {fname} could not be read, so its hash was not checked",
                                   rel))
            elif got != h:
                out.append(Finding(ERROR, "PV1", f"{key}: recorded hash of {fname} is {h[:12]}..., the file is "
                                                 f"{got[:12]}...: the output is stale, rerun it", rel))
        for key, h in bare:
            if h not in scripts.values():
                names = ", ".join(sorted(Path(r).name for r in scripts)) or "none"
                out.append(Finding(ERROR, "PV2", f"{key} {h[:12]}... matches no script in the folder ({names}): "
                                                 "the script changed after this output was made, or is missing",
                                   rel))
        if repo is not None:
            for c in sorted(set(commits)):
                if _commit_exists(repo, c) is False:
                    out.append(Finding(ERROR, "PV5", f"recorded commit {c[:12]}... is not in the repository", rel))
    return out


def _has_path(data, path: str) -> bool:
    """Whether a dotted path ("a.b.c") names a key reached from the top level through objects."""
    for part in path.split("."):
        if not isinstance(data, dict) or part not in data:
            return False
        data = data[part]
    return True


def _looks_like_output(data) -> bool:
    """A JSON with neither hashes nor an environment block is probably an input or a config, not an output."""
    return isinstance(data, dict) and any(k in data for k in ("environment", "env", "provenance", "code_commit"))
