"""The per-step manifest, slk.toml, in the step's folder. Every key is optional.

    [stage]
    include = ["*.py", "*.json", "*.log", "README.md"]   # globs relative to the step folder; default: everything
    exclude = ["scratch/**"]                             # added to the built-in exclusions
    extra = [{ from = "../../requirements-lock.txt", as = "requirements-lock.txt" }]

    [lock]
    file = "requirements-lock.txt"   # the lock file that must be in the hand-in
    required = true                  # false needs a reason:
    reason = "standard library only"

    [seal]                           # forbidden output kinds of a sealed step this one feeds
    forbidden_keys = ["eigenvalues"]       # JSON keys, at any depth
    forbidden_patterns = ["occupation"]    # regular expressions, matched in every text file
    state = "sealed"                       # or "opened": the record stays, the seal scan stops (SL0 says so)
    opened = "2031-01-15"                  # when it was opened (shown in SL0)
    allow = [{ file = "README.md", match = "text on that line", reason = "why this hit is not the sealed value" }]
                                           # a pattern hit lying inside `match` on a line of that file becomes a note

    [scan]                           # added to the built-in detectors and the user config (see config.py)
    extra = ["lab-node-3"]           # more strings that must not appear (whole words, any case)
    patterns = ['run-\\d{4}-private']  # more regular expressions that must not match
    allow = ["authors@example.org"]  # a hit inside (or holding) one of these is not reported
                                     # ([personal] is read as an older name for [scan].) Personal strings, such
                                     # as your user name, belong in the user config, not in a shared slk.toml.

    [provenance]
    outputs = ["*.json"]             # which files are outputs (default: every .json that looks like one); each
                                     # pattern is matched against the file name and the path relative to the
                                     # folder, at any depth. Once set, every match must hold the required keys.
    required = ["code_sha256", "environment"]   # keys each output must hold somewhere

    [verify]                         # slk verify
    renamed = { "dev/run.qasm.txt" = "dev/run.qasm" }   # uploaded name = local name (compared by hash)
    absent = ["out.redacted.json"]   # uploaded files with no local copy, on purpose (not compared)
    server_written = []              # more files the platform writes itself (DECLARATION.json always is)
    seeded = ["../SHA256SUMS"]       # a revision: the checksum lists (or upload answers) of the contribution it
                                     # revises, relative to this file; the platform copies those files in, so one
                                     # with the same path and hash needs no local copy
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from slk.config import scan_table
from slk.findings import UsageError

NAME = "slk.toml"


@dataclass
class Manifest:
    include: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    extra: list[dict] = field(default_factory=list)
    lock_file: str = "requirements-lock.txt"
    lock_required: bool = True
    lock_reason: str = ""
    forbidden_keys: list[str] = field(default_factory=list)
    forbidden_patterns: list[str] = field(default_factory=list)
    personal_extra: list[str] = field(default_factory=list)
    personal_allow: list[str] = field(default_factory=list)
    personal_patterns: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=lambda: ["*.json"])
    required: list[str] = field(default_factory=lambda: ["code_sha256", "environment"])
    outputs_explicit: bool = False  # outputs set in slk.toml: every match is an output, however it looks
    seal_state: str = "sealed"
    seal_opened: str = ""
    seal_allow: list = field(default_factory=list)  # as written: dicts, checked by checks.seal_setup
    verify_renamed: dict[str, str] = field(default_factory=dict)
    verify_absent: list[str] = field(default_factory=list)
    verify_server: list[str] = field(default_factory=list)
    verify_seeded: list[str] = field(default_factory=list)  # as written, relative to the manifest's folder
    path: Path | None = None


def load(folder: Path) -> Manifest:
    return load_file(folder / NAME)


def find(start: Path) -> Path | None:
    """The slk.toml for a file or folder: in start's folder, else the nearest parent folder that has one, stopping
    at the repository root (the first folder holding .git). None if there is none."""
    start = Path(start).resolve()
    d = start if start.is_dir() else start.parent
    for d in [d, *d.parents]:
        if os.path.isfile(d / NAME):
            return d / NAME
        if os.path.lexists(d / ".git"):
            return None
    return None


def _table(d: dict, key: str, p: Path) -> dict:
    t = d.get(key, {})
    if not isinstance(t, dict):
        raise UsageError(f"{p}: [{key}] must be a table")
    return t


def _strings(t: dict, key: str, table: str, p: Path, default: list[str] | None = None) -> list[str]:
    """A list of strings; a single string or another type is a usage problem (a string would be read letter by
    letter, an exclusion silently lost)."""
    v = t.get(key, default if default is not None else [])
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise UsageError(f"{p}: [{table}] {key} must be a list of strings, such as [\"a\", \"b\"]")
    return list(v)


def _bool(t: dict, key: str, table: str, p: Path, default: bool) -> bool:
    v = t.get(key, default)
    if not isinstance(v, bool):
        raise UsageError(f"{p}: [{table}] {key} must be true or false (without quotes)")
    return v


def _string(t: dict, key: str, table: str, p: Path, default: str) -> str:
    v = t.get(key, default)
    if not isinstance(v, str):
        raise UsageError(f"{p}: [{table}] {key} must be a string")
    return v


def load_file(p: Path) -> Manifest:
    if not p.is_file():
        return Manifest()
    try:
        with p.open("rb") as fh:
            d = tomllib.load(fh)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise UsageError(f"{p} could not be read: {e}") from None
    st, lk, sl = _table(d, "stage", p), _table(d, "lock", p), _table(d, "seal", p)
    pv, vf = _table(d, "provenance", p), _table(d, "verify", p)
    for name in ("scan", "personal"):
        t = _table(d, name, p)
        for k in ("extra", "patterns", "allow"):
            _strings(t, k, name, p)
    m = Manifest(path=p)
    m.include = _strings(st, "include", "stage", p)
    m.exclude = _strings(st, "exclude", "stage", p)
    extra = st.get("extra", [])
    if not isinstance(extra, list) or not all(
            isinstance(e, dict) and isinstance(e.get("from"), str) and e["from"].strip()
            and isinstance(e.get("as", ""), str) for e in extra):
        raise UsageError(f"{p}: [stage] extra must be a list of tables, each with a `from` path (and an optional "
                         "`as` name), such as [{ from = \"../x.json\", as = \"inputs/x.json\" }]")
    m.extra = list(extra)
    m.lock_file = _string(lk, "file", "lock", p, m.lock_file)
    m.lock_required = _bool(lk, "required", "lock", p, True)
    m.lock_reason = _string(lk, "reason", "lock", p, "")
    m.forbidden_keys = _strings(sl, "forbidden_keys", "seal", p)
    m.forbidden_patterns = _strings(sl, "forbidden_patterns", "seal", p)
    m.personal_extra, m.personal_patterns, m.personal_allow = scan_table(d)
    m.outputs = _strings(pv, "outputs", "provenance", p, m.outputs)
    m.outputs_explicit = "outputs" in pv
    m.required = _strings(pv, "required", "provenance", p, m.required)
    m.seal_state = str(sl.get("state", "sealed"))
    m.seal_opened = str(sl.get("opened", ""))
    allow = sl.get("allow", [])
    if not isinstance(allow, list):
        raise UsageError(f"{p}: [seal] allow must be a list of tables")
    m.seal_allow = list(allow)
    renamed = vf.get("renamed", {})
    if not isinstance(renamed, dict) or not all(isinstance(v, str) for v in renamed.values()):
        raise UsageError(f"{p}: [verify] renamed must be a table of \"upload name\" = \"local name\" strings")
    m.verify_renamed = {str(k): v for k, v in renamed.items()}
    m.verify_absent = _strings(vf, "absent", "verify", p)
    m.verify_server = _strings(vf, "server_written", "verify", p)
    m.verify_seeded = _strings(vf, "seeded", "verify", p)
    return m
