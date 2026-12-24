"""`slk stage`: build the clean folder to upload from a step's folder, then check it.

The step folder is walked once, top-down: never-hand-in folders (.git, a virtualenv by name or by its pyvenv.cfg,
caches, node_modules) are not entered, and links are never followed (they are left out, as are unreadable entries).
What goes in: the manifest's include globs (default: every file), minus the built-in exclusions, the manifest's
excludes, slk.toml itself and a DECLARATION.json (the platform writes its own), plus the manifest's extra files. Files the platform refuses (PDFs, archives, other
binaries) are left out with a note, since they must never go in. If the lock file is required and not selected, it
is looked for in the step folder's parents (up to the repository root) and added.

Every name a file is staged under must stay inside the staged folder: an `extra` `as` (or the lock file's name) that
is absolute, holds `..`, names a never-hand-in folder, slk.toml or a refused type, or that would replace a file already
selected, is refused (ST3) and nothing is copied for it. Sources that are links are never followed (ST1).
"""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from slk import checks, handin, provenance, replay, scaffold
from slk.findings import ERROR, NOTE, Finding, UsageError
from slk.manifest import NAME, Manifest, load



@dataclass
class Staged:
    out: Path
    files: list[tuple[str, int]] = field(default_factory=list)  # (relative path, bytes)
    left_out: list[tuple[str, str]] = field(default_factory=list)  # (relative path, why)
    findings: list[Finding] = field(default_factory=list)


def _match(rel: str, globs: list[str]) -> bool:
    return checks.glob_match(rel, globs)


def _select(step: Path, m: Manifest, out: Path | None) -> tuple[list[Path], list[tuple[str, str]], list[tuple[str, str]]]:
    """The files `stage` hands in, what it leaves out with why, and the walk's skipped entries (links, unreadable).
    One walk: never-hand-in folders (virtualenvs, .git, caches) are not entered, links are not followed."""
    out_rel = None
    if out is not None:
        try:
            out_rel = out.resolve().relative_to(step.resolve()).as_posix()
        except ValueError:
            pass
    w = checks.walk(step, prune=lambda r: "" if r == out_rel else None)
    left = [(r, "virtualenv, cache or tool folder, not entered" if r.endswith("/") else "cache, editor or OS file")
            for r in w.never]
    left += [(r, why) for r, why in w.skipped]
    chosen = []
    for p in w.files:
        r = p.relative_to(step).as_posix()
        if r.lower() == NAME:
            continue
        if p.name.lower() == NAME:
            left.append((r, f"another step's {NAME}; a manifest is never handed in"))
        elif handin.is_declaration(r):
            left.append((r, "the platform writes DECLARATION.json itself; it is never uploaded"))
        elif m.include and not _match(r, m.include):
            left.append((r, "not matched by [stage] include"))
        elif _match(r, m.exclude):
            left.append((r, "excluded in slk.toml"))
        elif p.suffix.lower() in checks.REFUSED_EXT:
            left.append((r, f"{p.suffix} files never go in"))
        else:
            chosen.append(p)
    return chosen, sorted(left), list(w.skipped)


def _prepare_out(step: Path, out: Path | None) -> Path:
    """A new folder of its own under the temp dir by default (never an existing one, never deleted); else the given
    folder, which must be new or empty."""
    if out is None:
        return Path(tempfile.mkdtemp(prefix=f"slk-stage-{step.resolve().name}-"))
    if out.exists() and not out.is_dir():
        raise UsageError(f"slk stage: {out} exists and is not a folder; give a new or empty folder")
    if out.resolve().is_relative_to(step.resolve()):
        raise UsageError(f"slk stage: {out} is inside the step folder, where a later stage would pick it up; give a "
                         "folder outside it")
    if out.exists() and any(out.iterdir()):
        raise UsageError(f"slk stage: {out} is not empty; give a new or empty folder")
    out.mkdir(parents=True, exist_ok=True)
    return out


def upload_name_problem(name: str) -> str | None:
    """Why a name cannot be an upload name inside the staged folder, or None. Names are POSIX or Windows paths,
    relative, without '..', a drive or a root, and outside never-hand-in folders."""
    n = name.replace("\\", "/")
    parts = [x for x in n.split("/") if x not in ("", ".")]
    if not n.strip() or not parts:
        return "an empty name"
    if n.startswith("/") or (len(n) >= 2 and n[1] == ":") or n.startswith("//"):
        return "an absolute path; give a name relative to the staged folder"
    if ".." in parts:
        return "it leaves the staged folder ('..')"
    if (any(x.strip() != x or x.endswith(".") for x in parts) or any(c in n for c in '<>:"|?*')
            or any(ord(c) < 32 for c in n)):
        return "a name Windows cannot hold (a trailing space or dot, a control character, or one of < > : \" | ? *)"
    rel = Path(*parts)
    if checks.is_never(rel):
        return "a never-hand-in name or folder"
    if rel.name.lower() == NAME:
        return f"a {NAME}, which stage leaves out"
    if handin.is_declaration(rel.as_posix()):
        return "DECLARATION.json, which the platform writes itself"
    if any(x.split(".")[0].upper() in _RESERVED for x in parts):
        return "a name Windows reserves for a device (CON, NUL, COM1, ...)"
    if rel.suffix.lower() in checks.REFUSED_EXT:
        return f"{rel.suffix} files never go in"
    return None


_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def _source_bound(step: Path) -> Path:
    """How far up an `extra` may reach: the repository root (git's, or the first folder holding .git); outside a
    repository, the step's parent folder (the folder of its sibling steps), unless that is the home folder or a
    drive's root, then the step itself."""
    root = provenance._git_root(step)
    if root is not None:
        return root.resolve()
    s = step.resolve()
    chain = [s, *s.parents]
    for d in chain:
        if os.path.lexists(d / ".git"):
            return d
    home = _safe_home()
    p = s.parent
    return s if p == home or p.parent == p else p


def _plain_file(p: Path) -> bool:
    """A regular file that is not itself a link (symlink, junction or WSL link)."""
    try:
        st = os.lstat(p)
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode) and not checks._is_link(st)


def _find_lock(step: Path, name: str) -> Path | None:
    """The lock file in the step folder or a parent, up to the repository root (git's, or the first folder holding
    .git); outside a repository, never in the home folder or a drive's root. Links are not followed."""
    root = provenance._git_root(step)
    if upload_name_problem(name):
        return None
    home = _safe_home()
    for d in [step.resolve(), *step.resolve().parents]:
        if root is None and (d == home or d.parent == d):
            break
        if _plain_file(d / name) and not _through_link(d, name):
            return d / name
        if root is None and os.path.lexists(d / ".git"):
            break
        if root is not None and d == root.resolve():
            break
    return None


def _extras(step: Path, m: Manifest, chosen: set[str]) -> tuple[dict[str, Path], list[Finding]]:
    """The `extra` files that can be staged (upload name -> source), and an error for each that cannot."""
    out: dict[str, Path] = {}
    fs: list[Finding] = []
    for e in m.extra:
        name = e.get("as") or Path(e["from"].replace("\\", "/")).name
        why = upload_name_problem(name)
        key = Path(name.replace("\\", "/")).as_posix().removeprefix("./") if why is None else name
        if why is None:
            why = _collision(key, [*chosen, *out])
        if why is None and Path(e["from"].replace("\\", "/")).name.lower() == NAME:
            why = f"a {NAME} never goes in, under any name"
        if why is not None:
            fs.append(Finding(ERROR, "ST3", f"slk.toml extra {e['from']!r} as {name!r} refused: {why}"))
            continue
        src = step / e["from"]
        f = e["from"].replace("\\", "/")
        lexical = Path(os.path.normpath(step.resolve() / f))
        if f.startswith("/") or (len(f) >= 2 and f[1] == ":") or not lexical.is_relative_to(_source_bound(step)):
            fs.append(Finding(ERROR, "ST3", f"slk.toml extra {e['from']!r} refused: give a path relative to the step "
                                            "that stays inside the repository"))
            continue
        if not src.exists() and not os.path.lexists(src):
            fs.append(Finding(ERROR, "ST1", f"slk.toml extra file not found: {e['from']}"))
        elif not _plain_file(src) or _through_link(step, e["from"]):
            fs.append(Finding(ERROR, "ST1", f"slk.toml extra {e['from']} is not a regular file reached without "
                                            "links (links are not followed)"))
        else:
            out[key] = src.resolve()
    return out, fs


def _collision(name: str, taken: list[str]) -> str | None:
    """Why an upload name clashes with names already taken (in any case): the same name, or one a folder of the
    other (a file "inputs" beside "inputs/data.json")."""
    n = name.lower()
    for t in (x.lower() for x in taken):
        if n == t:
            return "a file of that name is already in the upload"
        if t.startswith(n + "/") or n.startswith(t + "/"):
            return "it clashes with a folder or file already in the upload"
    return None


def _through_link(base: Path, rel: str) -> bool:
    """Whether reaching base/rel passes through a link (symlink or junction) below base's own real location."""
    root = base.resolve()
    lexical = Path(os.path.normpath(root / rel.replace("\\", "/")))
    try:
        # Resolve the path as written: on POSIX a link followed by '..' leads to the link target's parent, which
        # normalising first would hide.
        real = Path(os.path.join(root, rel.replace("\\", "/"))).resolve(strict=True)
    except (OSError, RuntimeError):
        return True
    return os.path.normcase(str(real)) != os.path.normcase(str(lexical))


def stage(step: Path, out: Path | None = None) -> Staged:
    step = step.resolve()
    m = load(step)
    if out is not None and out.is_symlink():
        raise UsageError(f"slk stage: {out} is a link; give a real folder")
    out = _prepare_out(step, out.resolve() if out else None)
    chosen, left, _ = _select(step, m, out)
    res = Staged(out=out, left_out=left)
    names = {p.relative_to(step).as_posix() for p in chosen}
    extras, res.findings = _extras(step, m, names)
    copies = [(p, out / p.relative_to(step)) for p in chosen] + [(src, out / k) for k, src in extras.items()]
    lock_name = _lock_name(m)
    if m.lock_required and lock_name.lower() not in {k.lower() for k in [*names, *extras]}:
        lock = _find_lock(step, lock_name)
        if lock is not None and (why := _collision(lock_name, [*names, *extras])):
            res.findings.append(Finding(ERROR, "ST3", f"the lock file from {_short(lock, step)} was not added: {why}"))
        elif lock is not None:
            copies.append((lock, out / lock_name))
            res.findings.append(Finding(NOTE, "ST2", f"added {m.lock_file} from {_short(lock, step)}"))
    for src, dest in copies:
        if os.path.lexists(dest):  # never over another file, never into a folder of that name
            res.findings.append(Finding(ERROR, "ST3", "two files would be staged under this name; the second was not "
                                                      "copied", dest.relative_to(out).as_posix()))
            continue
        try:
            if src.stat().st_size > checks.MAX_FILE:
                rel = dest.relative_to(out).as_posix()
                res.findings.append(Finding(ERROR, "SZ1", f"{src.stat().st_size / 2**20:.1f} MiB, over the 2 MiB "
                                                          "limit for one file: not copied", rel))
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
        except OSError as e:
            res.findings.append(Finding(ERROR, "ST4", f"could not be copied ({checks._why(e)})",
                                        dest.relative_to(out).as_posix()))
    w = checks.walk(out)
    res.files = [(p.relative_to(out).as_posix(), p.lstat().st_size) for p in w.files]
    fs = run_checks(out, m, repo=provenance._git_root(step), walked=w)
    if copies:  # files were chosen; any that were not copied are reported already (SZ1, ST3, ST4)
        fs = [f for f in fs if f.rule != "EX0"]
    res.findings += fs
    return res


def run_checks(folder: Path, m: Manifest, repo: Path | None = None,
               walked: checks.Walked | None = None, added: dict[str, Path] | None = None) -> list[Finding]:
    """The checks of a folder's files; `added` (upload name -> file) are files from outside the folder that `stage`
    would add, checked for size, type and content under their upload names."""
    w = walked if walked is not None else checks.walk(folder)
    used: set[int] = set()
    fs = checks.check_files(folder, w)
    fs += checks.check_contents(folder, m, w.files, used)
    fs += checks.check_named(added or {}, m, used)
    fs += checks.check_lock(folder, m, w.files)
    fs += provenance.check_provenance(folder, m, repo=repo, files=w.files, added=added)
    upload = {p.relative_to(folder).as_posix(): p for p in w.files} | dict(added or {})
    fs += handin.check_handin(list(upload), m)
    fs += replay.check_replay(upload)
    fs.append(checks.seal_reminder(m))
    fs += checks.seal_setup(m, used)
    fs += checks.scan_setup(m)
    return fs


def is_step_folder(folder: Path) -> bool:
    """A step folder has its own slk.toml; a staged folder never does (stage does not copy it)."""
    return os.path.isfile(folder / NAME)


def check_step(step: Path, m: Manifest, repo: Path | None = None) -> list[Finding]:
    """`slk check` on a step folder: check what `stage` would hand in, under the same rules, without copying."""
    step = step.resolve()
    chosen, left, skipped = _select(step, m, None)
    w = checks.Walked(files=chosen, skipped=skipped)  # links and unreadable entries still warn (EX2)
    names = {p.relative_to(step).as_posix() for p in chosen}
    added = _added(step, m, names)
    outside = {k: v for k, v in added.items() if k not in names}
    fs = run_checks(step, m, repo=repo or provenance._git_root(step), walked=w, added=outside)
    if added:
        # Not empty; the totals below count the added files (a file's own SZ4 has a file, the total's has none).
        fs = [f for f in fs if f.rule not in ("EX0", "SZ2", "SZ3") and not (f.rule == "SZ4" and f.file is None)]
        every = [*chosen, *outside.values()]
        fs += checks.total_findings(sum(_size(p) for p in every), len(every))
    fs += _extras(step, m, names)[1]
    fs += scaffold.check_placeholders(step)  # README.md and handin-drafts.md, even when not handed in
    if (any(f.rule == "LK1" for f in fs) and m.lock_required
            and _lock_name(m).lower() in {k.lower() for k in added}):
        fs = [f for f in fs if f.rule != "LK1"]
    adds = ""
    if added:
        adds = (f", and it would add {len(added)} from outside the folder or the selection "
                f"({', '.join(sorted(added))})")
    fs.append(Finding(NOTE, "CK1", f"a step folder (it has {NAME}): checked the {len(chosen)} files `slk stage` "
                                   f"would hand in from the folder{adds}; {len(left)} left out as it would (run "
                                   f"stage for the list; {NAME} itself is never handed in and not counted); upload "
                                   "only a staged folder"))
    return fs


def _added(step: Path, m: Manifest, chosen: set[str]) -> dict[str, Path]:
    """The files `stage` adds to the ones it selects: `extra` files (those it can stage) and the lock file from a
    parent folder, by the name they are uploaded under."""
    out, _ = _extras(step, m, chosen)
    lock = _lock_name(m)
    if m.lock_required and lock.lower() not in {k.lower() for k in [*chosen, *out]}:
        found = _find_lock(step, lock)
        if found is not None and _collision(lock, [*chosen, *out]) is None:
            out[lock] = found
    return out


def _lock_name(m: Manifest) -> str:
    """The lock file's upload name, POSIX (a backslash read as a folder separator)."""
    return Path(m.lock_file.replace("\\", "/")).as_posix().removeprefix("./")


def handin_set(step: Path, m: Manifest, skipped: list[tuple[str, str]] | None = None) -> dict[str, Path]:
    """What `stage` would upload from a step folder, without copying: upload name (POSIX) -> local file. The walk's
    skipped entries (links, unreadable) are added to `skipped` when given."""
    step = step.resolve()
    chosen, _, skip = _select(step, m, None)
    if skipped is not None:
        skipped.extend(skip)
    out = {p.relative_to(step).as_posix(): p for p in chosen}
    out.update(_added(step, m, set(out)))
    return {k: p for k, p in out.items() if _size(p) <= checks.MAX_FILE}  # stage does not copy larger files (SZ1)


def _size(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return 0


def _safe_home() -> Path | None:
    try:
        return Path.home().resolve()
    except (RuntimeError, OSError):
        return None


def _short(p: Path, step: Path) -> str:
    try:
        return Path(os.path.relpath(p, step)).as_posix()
    except ValueError:  # another drive
        return str(p)
