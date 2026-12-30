"""`slk verify`: does an upload hold exactly the local files?

The input is the upload's JSON answer, read whole, or a checksum list in `sha256sum` format. From a JSON answer:
  manifest.files   [{"path": ..., "sha256": ...}, ...]  the files the upload holds (also "files" at the top level;
                   "name" or "file" for the path, "hash" for the hash)
  rejected         files the platform refused: names, objects with a path and a reason, or {name: reason}
  uploaded         the files taken: a list or a count (reported, not compared)
When there is no file list, a string field holding checksum lines is read instead.

The folders that every listed path starts with (the contribution's folder on the platform, such as
`contributions/<ledger>/<STEP>/<n>-<handle>/`) are removed, one folder at a time, as long as the local folder has no
folder of that name; the rest of each path is compared. The local files are what `stage` would upload from a step folder (one with
slk.toml), or every file of any other folder; checksum lists and the answer itself are never local files.

Rules:
  VF0 note     summary: how many listed files match
  VF1 error    a listed file's hash differs from the local file
  VF2 error    a listed file is not in the local folder
  VF3 error    the platform rejected a file
  VF4 note     a file the platform writes itself (DECLARATION.json, [verify] server_written), not kept locally
  VF5 note     uploaded under another name ([verify] renamed, or X.txt for a local X with the same hash), or listed
               in [verify] absent (not compared)
  VF6 error    a local file that would be handed in (every file of a folder without slk.toml) is not in the upload:
               the upload is incomplete
  VF16 warning (in a step folder) the upload holds a file of the folder that `stage` would leave out
  VF7 error    no file list found in the input
  VF8 warning  a line of a checksum list that could not be read
  VF9 note     the listed paths carried a folder prefix, compared without it
  VF10 note    the step's own slk.toml is in the upload (on purpose; `stage` leaves it out) and matches
  VF11 warning the same, but it holds a sealed [seal] table or [scan] strings, which is why `stage` leaves it out
  VF12 error   a listed path that is absolute, holds '..' or a drive: never looked up locally
  VF13 warning a listed file has no hash (or one that is not a SHA-256), so it was not compared
  VF14 warning an entry of the answer's file list names no file, so it was not compared
  VF15 warning a local file or folder could not be read, so the local list may be incomplete
  VF17 note    a revision: a listed file with no local copy that a seeded list (--seeded, [verify] seeded) holds
               with the same path and hash, the platform's copy of the revised contribution's file
  VF18 note    listed files with no local copy were committed before this upload (the answer gives each file's
               commit): if this contribution revises another, name its checksum list with --seeded

A revision starts from the files of the contribution it revises: the platform copies them onto the new branch, so the
answer lists them beside the files just uploaded. Give that contribution's checksum list (or saved upload answer) with
--seeded or [verify] seeded; a listed file with no local copy then counts as carried over (VF17) when that list has it
with the same path and hash, and stays an error (VF2) when the hash differs or the list does not have it.

The result is complete (the JSON field `complete`) only when every listed file was compared by hash and no local file
is missing from the upload; the text says "matches" only then.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from slk import checks
from slk.findings import ERROR, NOTE, WARNING, Finding, UsageError
from slk.manifest import NAME, Manifest
from slk.stage import handin_set

SERVER_WRITTEN = ["DECLARATION.json"]
_SUMS_LINE = re.compile(r"^([0-9A-Fa-f]{64}) [ *](.+)$")
_HASH_KEYS = ("sha256", "hash", "sha256sum", "checksum")
_PATH_KEYS = ("path", "name", "file", "filename")


@dataclass
class Listed:
    path: str
    sha256: str | None = None
    commit: str | None = None  # the commit the platform stored it in, when the answer says


@dataclass
class Answer:
    kind: str  # "json" or "sums"
    files: list[Listed] = field(default_factory=list)
    rejected: list[tuple[str, str]] = field(default_factory=list)  # (path, reason)
    rejected_count: int = 0  # a count given without names
    uploaded: int | None = None
    uploaded_commits: set[str] = field(default_factory=set)  # the commits this upload made (unchanged files left out)
    bad_lines: list[tuple[int, str]] = field(default_factory=list)
    unreadable: list[int] = field(default_factory=list)  # positions of list entries naming no file
    prefix: str = ""


@dataclass
class Row:
    path: str  # as listed, prefix removed
    status: str  # ok, mismatch, missing, server, renamed, absent, unhashed, rejected, unlisted, extra, seeded
    sha256: str | None = None  # the listed hash
    local: str | None = None  # the local file it was compared with (upload name, or the renamed file's name)
    local_sha256: str | None = None

    def as_dict(self) -> dict:
        return {"path": self.path, "status": self.status, "sha256": self.sha256, "local": self.local,
                "local_sha256": self.local_sha256}


@dataclass
class Verified:
    findings: list[Finding]
    rows: list[Row]
    answer: Answer
    folder: Path
    step_folder: bool
    complete: bool = False  # every listed file compared by hash, nothing missing either way, no error


def _norm_path(p: str) -> str:
    p = p.strip().replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def outside(name: str) -> bool:
    """A listed name that could reach outside the folder or is not one plain relative path: absolute, rooted, a
    drive or UNC path, an empty or '..' part, a drive-like part, or a control character."""
    parts = name.split("/")
    return (not name or name.startswith("/") or "" in parts or ".." in parts
            or any(len(p) >= 2 and p[1] == ":" for p in parts) or any(c in name for c in "\0\n\r"))


_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _exists_exact(folder: Path, name: str) -> bool:
    """A regular file at folder/name with exactly this spelling, also on a file system that ignores case."""
    d = folder
    parts = name.split("/")
    for i, part in enumerate(parts):
        try:
            entries = os.listdir(d)
        except OSError:
            return False
        if part not in entries:
            return False
        d = d / part
    return d.is_file()


def _inside(p: Path, folder: Path) -> bool:
    """p, with every link resolved, is still inside folder."""
    try:
        return p.resolve().is_relative_to(folder.resolve())
    except (OSError, RuntimeError):
        return False


def parse_sums(text: str) -> tuple[list[Listed], list[tuple[int, str]]]:
    files, bad = [], []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = _SUMS_LINE.match(line.rstrip("\r"))
        if m:
            files.append(Listed(_norm_path(m.group(2)), m.group(1).lower()))
        else:
            bad.append((n, line[:60]))
    return files, bad


def _entry(x) -> Listed | None:
    if isinstance(x, str):
        return Listed(_norm_path(x))
    if isinstance(x, dict):
        p = next((x[k] for k in _PATH_KEYS if isinstance(x.get(k), str)), None)
        if p is None:
            return None
        h = next((x[k] for k in _HASH_KEYS if isinstance(x.get(k), str)), None)
        c = x.get("commit")
        return Listed(_norm_path(p), h.strip().lower() if h else None, c.strip() if isinstance(c, str) else None)
    return None


def _entries(xs: list) -> tuple[list[Listed], list[int]]:
    """The entries that name a file, and the (1-based) positions of those that do not."""
    files, bad = [], []
    for i, x in enumerate(xs, 1):
        e = _entry(x)
        if e is None:
            bad.append(i)
        else:
            files.append(e)
    return files, bad


def _rejected(r) -> tuple[list[tuple[str, str]], int]:
    if isinstance(r, int) and not isinstance(r, bool):
        return [], r
    if isinstance(r, dict):
        return [(_norm_path(k), str(v)) for k, v in r.items()], 0
    out = []
    for x in r if isinstance(r, list) else []:
        if isinstance(x, str):
            out.append((_norm_path(x), ""))
        elif isinstance(x, dict):
            p = next((x[k] for k in _PATH_KEYS if isinstance(x.get(k), str)), "?")
            why = next((str(x[k]) for k in ("reason", "error", "why", "message") if x.get(k)), "")
            out.append((_norm_path(p), why))
    return out, 0


def parse_answer(text: str) -> Answer:
    """A JSON answer if the text parses as JSON, else a checksum list."""
    try:
        data = json.loads(text)
    except RecursionError:
        raise UsageError("slk verify: the answer is JSON nested too deeply to read") from None
    except ValueError:
        files, bad = parse_sums(text)
        return Answer("sums", files=files, bad_lines=bad)
    a = Answer("json")
    if isinstance(data, list):
        a.files, a.unreadable = _entries(data)
        return a
    if not isinstance(data, dict):
        return a
    man = data.get("manifest")
    lst = man.get("files") if isinstance(man, dict) else None
    if lst is None and isinstance(man, list):
        lst = man
    if lst is None:
        lst = data.get("files")
    if isinstance(lst, list):
        a.files, a.unreadable = _entries(lst)
    else:  # no list: a field holding checksum lines
        for v in [*(man.values() if isinstance(man, dict) else []), *data.values()]:
            if isinstance(v, str):
                files, bad = parse_sums(v)
                if files:
                    a.files, a.bad_lines = files, bad
                    break
    a.rejected, a.rejected_count = _rejected(data.get("rejected", []))
    up = data.get("uploaded")
    if isinstance(up, list):
        a.uploaded = len(up)
        # A file sent again unchanged keeps the commit it was first stored in, so it says nothing about this upload.
        a.uploaded_commits = {x["commit"].strip() for x in up if isinstance(x, dict) and isinstance(x.get("commit"), str)
                              and x.get("change") != "unchanged"}
    elif isinstance(up, int) and not isinstance(up, bool):
        a.uploaded = up
    return a


def _strip_prefix(a: Answer, local: dict[str, Path], folder: Path) -> None:
    """Remove the folders every listed path starts with, one at a time, while the local folder has no folder of that
    name: `contributions/<ledger>/<STEP>/<n>-<handle>/run.log` is compared as `run.log`, and `data/x.json` stays
    `data/x.json` when the local folder has `data/`."""
    paths = [f.path for f in a.files] + [p for p, _ in a.rejected]
    pre = ""
    while paths and all("/" in p for p in paths):
        first = {p.split("/", 1)[0] for p in paths}
        if len(first) != 1:
            break
        part = first.pop()
        if (folder / part).is_dir() or any(k.startswith(part + "/") for k in local):
            break
        pre += part + "/"
        paths = [p.split("/", 1)[1] for p in paths]
    if not pre:
        return
    a.prefix = pre
    for f in a.files:
        f.path = f.path[len(pre):]
    a.rejected = [(p[len(pre):], w) for p, w in a.rejected]


def _is_sums_file(name: str) -> bool:
    """SHA256SUMS or *-SHA256SUMS (any case): the platform's checksum lists and saved copies of them."""
    base = name.rsplit("/", 1)[-1].upper()
    return base == "SHA256SUMS" or base.endswith("-SHA256SUMS")


def local_files(folder: Path, m: Manifest, answer_path: Path | None = None,
                unread: list[str] | None = None) -> tuple[dict[str, Path], bool]:
    """(upload name -> local file, whether folder is a step folder). Local entries that could not be read (so the
    list may be short) are added to `unread` when given."""
    folder = folder.resolve()
    step = (folder / NAME).is_file()
    skipped: list[tuple[str, str]] = []
    if step:
        files = handin_set(folder, m, skipped)
    else:
        w = checks.walk(folder)
        files = {p.relative_to(folder).as_posix(): p for p in w.files}
        skipped = w.skipped
    if unread is not None:
        unread.extend(rel for rel, why in skipped if why.startswith("unreadable"))
    skip = answer_path.resolve() if answer_path is not None else None
    return {k: v for k, v in files.items() if not _is_sums_file(k) and v.resolve() != skip}, step


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _matches(name: str, patterns: list[str]) -> bool:
    """An exemption names a path in the upload (or a glob over paths), not a file name anywhere: DECLARATION.json
    is the platform's file at the top, not one in a subfolder."""
    return checks.glob_match(name, [_norm_path(g) for g in patterns], names=False)


def seeded_hashes(lists: list[tuple[str, str]], local: dict[str, Path], folder: Path) -> list[tuple[str, dict]]:
    """(label, {path: sha256}) for each seeded list (label, text): a checksum list or an upload answer, its folder
    prefix removed as for the answer itself. Entries without a SHA-256, or with a path that leaves the folder, are
    dropped: they cannot vouch for a file."""
    out = []
    for label, text in lists:
        sa = parse_answer(text)
        sa.files = [f for f in sa.files if not outside(f.path) and f.sha256 and _HEX64.match(f.sha256)]
        sa.rejected = []
        _strip_prefix(sa, local, folder)
        out.append((label, {f.path: f.sha256 for f in sa.files if not outside(f.path)}))
    return out


def verify(text: str, folder: Path, m: Manifest, source: str = "the input",
           answer_path: Path | None = None, seeded: list[tuple[str, str]] | None = None) -> Verified:
    """seeded: (label, text) of the checksum lists or upload answers of the contribution this one revises."""
    folder = Path(folder)
    a = parse_answer(text)
    unread: list[str] = []
    local, step = local_files(folder, m, answer_path, unread)
    seeds = seeded_hashes(seeded or [], local, folder)
    out: list[Finding] = []
    rows: list[Row] = []
    for rel in unread:
        out.append(Finding(WARNING, "VF15", "could not be read locally, so the local list may be incomplete", rel))
    for n, line in a.bad_lines:
        out.append(Finding(WARNING, "VF8", f"line {n} is not '<sha256>  <path>': {line!r}", source))
    if not a.files and not a.rejected and not a.rejected_count:
        out.append(Finding(ERROR, "VF7", "no file list found: expected the upload's JSON answer (manifest.files) or "
                                         "checksum lines ('<sha256>  <path>')", source))
        return Verified(out, rows, a, folder, step)
    bad = [f for f in a.files if outside(f.path)]
    for f in bad:
        out.append(Finding(ERROR, "VF12", f"listed path {f.path!r} is absolute or leaves the folder; it was not "
                                          "looked up", source))
        rows.append(Row(f.path, "outside", f.sha256))
    a.files = [f for f in a.files if not outside(f.path)]

    for f in a.files:
        if f.sha256 is not None and not _HEX64.match(f.sha256):
            f.sha256 = None  # not a SHA-256: reported as unhashed (VF13)
    _strip_prefix(a, local, folder)
    for f in [f for f in a.files if outside(f.path)]:  # a prefix removed can leave a rooted path: check again
        out.append(Finding(ERROR, "VF12", f"listed path {a.prefix + f.path!r} is absolute or leaves the folder once "
                                          f"its prefix is removed; it was not looked up", source))
        rows.append(Row(f.path, "outside", f.sha256))
    a.files = [f for f in a.files if not outside(f.path)]
    for n in a.unreadable:
        out.append(Finding(WARNING, "VF14", f"file list entry {n} names no file (no path, name or file field); not "
                                            "compared", source))
    if a.prefix:
        out.append(Finding(NOTE, "VF9", f"listed paths start with {a.prefix!r}, the upload's folder: compared "
                                        "without it", source))
    rejected = {p for p, _ in a.rejected}
    for p, why in a.rejected:
        out.append(Finding(ERROR, "VF3", "the platform rejected this file" + (f": {why}" if why else "")
                           + "; fix it (a refused type can go up as a byte-identical .txt copy) and upload again", p))
        rows.append(Row(p, "rejected"))
    if a.rejected_count:
        out.append(Finding(ERROR, "VF3", f"the platform rejected {a.rejected_count} files (names not given)",
                           source))
    covered: set[str] = set(rejected)

    def local_hash(name: str) -> str:
        return _sha(local[name])

    server = SERVER_WRITTEN + m.verify_server
    renamed = {_norm_path(k): _norm_path(v) for k, v in m.verify_renamed.items()}
    ok = 0
    n_seeded = 0
    earlier: dict[str, list[str]] = {}
    for f in sorted(a.files, key=lambda x: x.path):
        name = f.path
        if name in rejected:
            continue
        if name in renamed:
            target = renamed[name]
            p = local.get(target) or (folder / target if not outside(target) and _inside(folder / target, folder)
                                      and (folder / target).is_file() else None)
            if p is None:
                out.append(Finding(ERROR, "VF2", f"uploaded as a copy of {target} ([verify] renamed), which is not "
                                                 "in the local folder", name))
                rows.append(Row(name, "missing", f.sha256, target))
                continue
            covered.add(target)
            h = _sha(p)
            if not f.sha256:
                out.append(Finding(WARNING, "VF13", f"uploaded as a copy of {target} ([verify] renamed), but listed "
                                                    "without a hash: not compared", name))
                rows.append(Row(name, "unhashed", None, target, h))
            elif h != f.sha256:
                out.append(Finding(ERROR, "VF1", f"hash differs from {target} ([verify] renamed): the upload holds "
                                                 f"{f.sha256[:12]}..., the local file is {h[:12]}...", name))
                rows.append(Row(name, "mismatch", f.sha256, target, h))
            else:
                out.append(Finding(NOTE, "VF5", f"uploaded under another name: the local file is {target} "
                                                "([verify] renamed)" + ("" if f.sha256 else "; no hash listed"),
                                   name))
                rows.append(Row(name, "renamed", f.sha256, target, h))
                ok += 1
            continue
        if name in local:
            covered.add(name)
            h = local_hash(name)
            if not f.sha256:
                out.append(Finding(WARNING, "VF13", "listed without a SHA-256: present locally, not compared", name))
                rows.append(Row(name, "unhashed", None, name, h))
            elif h == f.sha256:
                rows.append(Row(name, "ok", f.sha256, name, h))
                ok += 1
            else:
                out.append(Finding(ERROR, "VF1", f"the upload holds {f.sha256[:12]}..., the local file is "
                                                 f"{h[:12]}...: one of them changed after the upload", name))
                rows.append(Row(name, "mismatch", f.sha256, name, h))
            continue
        if _matches(name, server):
            out.append(Finding(NOTE, "VF4", "written by the platform, not kept locally", name))
            rows.append(Row(name, "server", f.sha256))
            continue
        if _matches(name, m.verify_absent):
            out.append(Finding(NOTE, "VF5", "listed in [verify] absent: no local copy on purpose, not compared",
                               name))
            rows.append(Row(name, "absent", f.sha256))
            continue
        base = name[:-4] if name.lower().endswith(".txt") else None
        if base and base in local and f.sha256 and local_hash(base) == f.sha256:
            covered.add(base)
            out.append(Finding(NOTE, "VF5", f"a byte-identical .txt copy of {base}", name))
            rows.append(Row(name, "renamed", f.sha256, base, f.sha256))
            ok += 1
            continue
        same = [k for k in local if k.lower() == name.lower()]
        if same:  # on Windows or macOS the folder would find it; the platform keeps names as given
            covered.add(same[0])
            out.append(Finding(ERROR, "VF2", f"not in the local folder under this name; {same[0]} differs only in "
                                             "case", name))
            rows.append(Row(name, "missing", f.sha256, same[0]))
            continue
        here = folder / name
        if step and f.sha256 and _inside(here, folder) and _exists_exact(folder, name):
            h = _sha(here)
            if h == f.sha256 and name == NAME:
                out.append(_manifest_uploaded(m, name))
                rows.append(Row(name, "extra", f.sha256, name, h))
                ok += 1
            elif h == f.sha256:
                out.append(Finding(WARNING, "VF16", "in the upload, though `stage` would leave it out (it matches the "
                                                    "folder's file)", name))
                rows.append(Row(name, "extra", f.sha256, name, h))
            else:
                out.append(Finding(ERROR, "VF1", f"the upload holds {f.sha256[:12]}..., the folder's file is "
                                                 f"{h[:12]}... (and `stage` would leave it out)", name))
                rows.append(Row(name, "mismatch", f.sha256, name, h))
            continue
        held = [(label, hs[name]) for label, hs in seeds if name in hs]
        if f.sha256 and any(h == f.sha256 for _, h in held):
            label = next(lb for lb, h in held if h == f.sha256)
            out.append(Finding(NOTE, "VF17", f"carried over from the revised contribution: {label} has it with the "
                                             "same hash (no local copy, not compared with one)", name))
            rows.append(Row(name, "seeded", f.sha256))
            n_seeded += 1
            continue
        if held:
            out.append(Finding(ERROR, "VF2", f"in the upload but not in the local folder; {held[0][0]} has it with "
                                             f"another hash ({held[0][1][:12]}..., the upload holds "
                                             f"{(f.sha256 or 'no hash')[:12]}...)", name))
        else:
            out.append(Finding(ERROR, "VF2", "in the upload but not in the local folder", name))
            if f.commit and a.uploaded_commits and f.commit not in a.uploaded_commits:
                earlier.setdefault(f.commit, []).append(name)
        rows.append(Row(name, "missing", f.sha256))
    if earlier:
        n = sum(len(v) for v in earlier.values())
        cs = ", ".join(c[:8] for c in sorted(earlier))
        out.append(Finding(NOTE, "VF18", f"{n} of the files not found locally were committed before this upload "
                                         f"(commit {cs}, not one of this upload's): if this contribution revises "
                                         "another, they may be its files, which the platform copies in; name that "
                                         "contribution's checksum list with --seeded (or [verify] seeded) and verify "
                                         "again", source))
    for name in sorted(set(local) - covered):
        out.append(Finding(ERROR, "VF6", ("would be handed in but is not in the upload" if step
                                          else "in the local folder but not in the upload")
                           + ": the upload is incomplete; upload it too, or leave it out of the hand-in", name))
        rows.append(Row(name, "unlisted", None, name))
    hashed = sum(1 for f in a.files if f.path not in rejected)
    # Complete: at least one file compared by hash, every listed file compared or exempt (written by the platform,
    # or [verify] absent), nothing missing either way, nothing unread, no error.
    complete = (not any(f.level == ERROR for f in out) and ok > 0
                and not any(f.rule in ("VF6", "VF8", "VF13", "VF14", "VF15", "VF16") for f in out))
    what = "the upload's JSON answer" if a.kind == "json" else "a checksum list"
    where = "what `stage` would hand in from the step folder" if step else "the folder's files"
    up = f"; the answer reports {a.uploaded} uploaded" if a.uploaded is not None else ""
    sd = f"; {n_seeded} carried over from the revised contribution (VF17)" if n_seeded else ""
    out.append(Finding(NOTE, "VF0", f"{ok} of {hashed} listed files match the local files ({what}, compared with "
                                    f"{where}){sd}{up}", source))
    return Verified(out, rows, a, folder, step, complete)


def _manifest_uploaded(m: Manifest, name: str) -> Finding:
    """The step's own slk.toml in the upload, byte for byte. `stage` leaves it out, since it can hold a sealed step's
    patterns and strings that must not appear; some contributors upload it on purpose, as the step's record of its
    provenance keys and exclusions. A note, unless it holds what `stage` leaves it out for: then a warning (VF11)."""
    held = []
    if checks.seal_active(m) and (m.forbidden_keys or m.forbidden_patterns):
        held.append("a sealed [seal] table (its keys and patterns describe the sealed reading)")
    if m.personal_extra or m.personal_patterns or m.personal_allow:
        held.append("[scan] strings or patterns (what must not appear)")
    if held:
        return Finding(WARNING, "VF11", "the step's manifest is in the upload and holds " + " and ".join(held)
                       + "; `stage` leaves it out for this reason: make sure publishing it is meant", name)
    return Finding(NOTE, "VF10", "the step's manifest, uploaded on purpose (`stage` leaves it out); it matches the "
                                 "local file and holds no sealed [seal] table or [scan] strings", name)


def sums_text(a: Answer) -> str:
    """The list as a normalized SHA256SUMS: sorted, prefix removed, '<hash>  <path>', LF. Only valid SHA-256 values
    and paths on one line inside the folder are written."""
    return "".join(f"{f.sha256}  {f.path}\n" for f in sorted(a.files, key=lambda x: x.path)
                   if f.sha256 and _HEX64.match(f.sha256) and not outside(f.path))
