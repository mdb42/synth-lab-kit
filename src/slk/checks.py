"""The checks behind `slk check`. Each takes the folder (and the manifest) and returns findings.

Rules:
  PD1 personal detail: a home path, a default machine name, an email address, this machine's name or the user's
      name (found at run time), or a string or pattern from the user config or slk.toml [scan]
  PD9 a [scan] pattern that is not a valid regular expression, or a user config that cannot be read
  UC0 note: which user config was used (counts only, never its strings)
  KY1 something that looks like a key, token or password
  SL1 a forbidden output kind of a sealed step (key or pattern from the manifest)
  SL2 note: a pattern hit allowed by [seal] allow, with its reason
  SL7 warning: a [seal] allow entry that matched no hit
  SL8 a [seal] state that is not "sealed" or "opened", or an allow entry without file, match or reason
  SL0 reminder: values that can be derived from the output are not caught by any scan (or: the seal was opened)
  EX1 a file that should never be handed in (caches, editor and OS files); a folder of that kind (a virtualenv,
      .git, node_modules, a cache) is reported once and never entered
  EX2 a link or an unreadable entry: links are never followed, so it was not checked
  TY1 a file the platform refuses (archive, program, PDF or other binary, or not UTF-8 text)
  TY2 warning: UTF-8 text whose extension is none of the kinds the platform names (text, code, JSON, CSV, YAML,
      Markdown, notebooks), so it may be refused by type
  SZ1 a file over 2 MiB;  SZ2 over 20 MiB in all;  SZ3 over 60 files (more than one upload request)
  SZ4 warning: a file over 2,000,000 bytes (or all over 20,000,000) but within 2 MiB (20 MiB): the platform says
      "2 MB" and "20 MB" without saying which megabyte
  LK1 the lock file is missing (or LK0: left out on purpose, with the manifest's reason)
  PV* provenance, see provenance.py
  IN1 a gap from `slk init`'s templates left in a step's README.md or handin-drafts.md (scaffold.py)
"""

from __future__ import annotations

import fnmatch
import functools
import getpass
import json
import os
import re
import socket
import stat
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from slk import config
from slk.findings import ERROR, NOTE, WARNING, Finding
from slk.manifest import Manifest

# The upload's stated limits (December 2026): "at most 2 MB a file and 20 MB in all", at most 60 files per request.
# Which megabyte is not stated: over the binary reading is refused either way (SZ1, SZ2); between the decimal and
# the binary reading it may be (SZ4).
MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 20 * 1024 * 1024
MAX_FILE_DECIMAL = 2_000_000
MAX_TOTAL_DECIMAL = 20_000_000
MAX_FILES = 60

NEVER = ["__pycache__", "*.pyc", "*.pyo", ".DS_Store", "Thumbs.db", ".ipynb_checkpoints", ".git", ".venv",
         "*.swp", "*~", ".idea", ".vscode", "desktop.ini"]
# Folders never handed in by name (a file with one of these names is not affected), and any folder holding a
# virtualenv or conda marker, whatever its name (env/, .env-qc/, ...).
NEVER_DIRS = ["venv", "node_modules", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".nox",
              ".vscode-test", ".hypothesis", ".eggs", "*.egg-info", ".direnv", ".hg", ".svn"]
ENV_MARKERS = ("pyvenv.cfg", "conda-meta")
# Windows reparse tags that are links (symlink, junction, WSL symlink) or WSL special files: never followed.
_LINK_TAGS = {0xA000000C, 0xA0000003, 0xA000001D, 0x80000023, 0x80000024, 0x80000025, 0x80000026}
# Refused: archives and programs (the platform's words), and binaries, which are not UTF-8 text in any case.
REFUSED_EXT = {".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".exe", ".dll", ".so", ".dylib",
               ".bin", ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".npy", ".npz", ".pkl", ".pickle", ".h5",
               ".hdf5", ".traj", ".whl", ".jar", ".class", ".o", ".a", ".msi", ".app", ".docx", ".xlsx"}
# The kinds the platform accepts, as UTF-8 text: "text, code, JSON, CSV, YAML, Markdown and notebooks (.ipynb)". Its
# list of extensions is not published; these are the kit's reading of those kinds. A file with no extension (README,
# LICENSE, Makefile) is taken for text. Any other UTF-8 file gets a warning (TY2), not an error.
ACCEPTED_EXT = {
    ".txt", ".text", ".log", ".err", ".out", ".md", ".markdown", ".rst", ".tex", ".bib",              # text
    ".json", ".jsonl", ".ndjson", ".geojson", ".csv", ".tsv", ".yaml", ".yml", ".ipynb",               # data
    ".toml", ".cfg", ".ini", ".lock",                                                                  # configuration
    ".py", ".pyi", ".js", ".mjs", ".ts", ".sh", ".bash", ".r", ".jl", ".m", ".c", ".h", ".cc", ".cpp",  # code
    ".hpp", ".f", ".f90", ".rs", ".go", ".java", ".sql", ".awk", ".sed",
}

# Built-in detectors: generic shapes, nothing about any one person. Personal strings come from the user config
# (config.py) and slk.toml [scan]; this machine's name and the user's name are added at run time.
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
HOME_PATHS = [
    re.compile(r"/home/[^/\s\"']+"),                                          # Linux (also /var/home)
    re.compile(r"/Users/[^/\s\"']+"),                                         # macOS, and WSL's /mnt/c/Users
    re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s\"']+", re.IGNORECASE),    # Windows, also JSON-escaped
    re.compile(r"/mnt/[a-z]/Users/[^/\s\"']+", re.IGNORECASE),
    re.compile(r"[\\/]+Documents and Settings[\\/]+[^\\/\s\"']+", re.IGNORECASE),
]
MACHINE_NAMES = [
    re.compile(r"\b(?:DESKTOP|LAPTOP)-[A-Z0-9]{5,}\b", re.IGNORECASE),         # Windows default names
    re.compile(r"\bWIN-[A-Z0-9]{11}\b"),                                      # Windows Server default names
    re.compile(r"\b[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*s-(?:MacBook(?:-Pro|-Air)?|iMac(?:-Pro)?|Mac-mini|Mac-Studio)"
               r"(?:-\d+)?(?:\.local)?\b"),                                    # macOS default names
]
KEYS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),                               # AWS access key id
    re.compile(r"\b(?:sk|pk|rk)-[A-Za-z0-9_-]{20,}\b"),                         # OpenAI, Anthropic, Stripe shapes
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),                              # GitHub tokens
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b"),                                # GitLab
    re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b"),                           # Slack
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),                                   # Google API key
    re.compile(r"\bhf_[A-Za-z0-9]{30,}\b"),                                     # Hugging Face
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),  # a JWT
    re.compile(r"[?&](?:sig|signature|X-Amz-Signature)=[A-Za-z0-9%+/=_-]{20,}"),   # a signed URL
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{20,}=*"),
    re.compile(r"(?i)\b(?:password|passwd|secret|api[_-]?key|token)\s*[:=]\s*['\"]?[^\s'\"]{8,}"),
]
_COMMON_NAMES = {"root", "user", "admin", "ubuntu", "localhost", "runner", "vscode", "codespace"}


# ---------------------------------------------------------------- files


def glob_match(rel: str, globs: list[str], names: bool = True) -> bool:
    """Globs from slk.toml against a POSIX path, matched against the whole path or (with names) the file name: the
    same on every OS, in any case (as Windows and macOS name files), a backslash in a glob read as a folder
    separator, and "dir/**" covering everything under dir."""
    rel = rel.replace("\\", "/").removeprefix("./").lower()
    name = rel.rsplit("/", 1)[-1]
    for g in globs:
        g = g.replace("\\", "/").removeprefix("./").lower()
        if fnmatch.fnmatchcase(rel, g) or (names and fnmatch.fnmatchcase(name, g)):
            return True
        if g.endswith("/**") and (rel + "/").startswith(g[:-2]):
            return True
    return False


def is_never(rel: Path, is_dir: bool = False) -> bool:
    """Never handed in: a NEVER name anywhere in the path, or a NEVER_DIRS name among its folders."""
    dirs = rel.parts if is_dir else rel.parts[:-1]
    # Any case, on every OS: a Desktop.ini or THUMBS.DB made on Windows is caught on Linux too.
    return (any(fnmatch.fnmatchcase(part.lower(), pat.lower()) for part in rel.parts for pat in NEVER)
            or any(fnmatch.fnmatchcase(part.lower(), pat.lower()) for part in dirs for pat in NEVER_DIRS))


def is_env_dir(path: Path) -> bool:
    """A virtualenv or conda environment, by its marker file (no stat that could fail: lexists never raises)."""
    return any(os.path.lexists(os.path.join(path, mk)) for mk in ENV_MARKERS)


@dataclass
class Walked:
    """One walk of a folder. Paths in never, pruned and skipped are relative (POSIX); folders end in '/'."""
    files: list[Path] = field(default_factory=list)  # regular files, absolute
    never: list[str] = field(default_factory=list)  # never-hand-in files and folders (folders not entered)
    pruned: list[tuple[str, str]] = field(default_factory=list)  # folders the caller's rule left out, with why
    skipped: list[tuple[str, str]] = field(default_factory=list)  # links and unreadable entries, with why


def _lstat(entry: os.DirEntry) -> os.stat_result:
    return entry.stat(follow_symlinks=False)


def _is_link(st: os.stat_result) -> bool:
    return stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) in _LINK_TAGS


def _is_dir_entry(e: os.DirEntry) -> bool:
    try:
        return e.is_dir(follow_symlinks=False)
    except OSError:
        return False


def _why(e: OSError) -> str:
    return f"{e.__class__.__name__}: {e.strerror or e}"


def walk(folder: Path, prune: Callable[[str], str | None] | None = None) -> Walked:
    """Every regular file under folder, walked once and top-down.

    Never-hand-in names are recognised before anything is stat'ed, and their folders are not entered, so a
    virtualenv's links (Linux symlinks made under WSL cannot even be stat'ed from Windows) are never touched.
    Every other entry is lstat'ed: links are never followed and, like entries that cannot be read, are listed in
    skipped instead of raising. prune(rel) may leave out a folder: return a reason, or None to enter it.
    """
    folder = Path(folder)
    w = Walked()
    stack = [""]
    while stack:
        reld = stack.pop()
        try:
            with os.scandir(folder / reld if reld else folder) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError as e:
            w.skipped.append((reld + "/" if reld else ".", f"unreadable folder ({_why(e)})"))
            continue
        subdirs = []
        for e in entries:
            rel = f"{reld}/{e.name}" if reld else e.name
            if is_never(Path(rel)):
                w.never.append(rel + "/" if _is_dir_entry(e) else rel)
                continue
            try:
                st = _lstat(e)
            except OSError as ex:
                w.skipped.append((rel, f"unreadable ({_why(ex)})"))
                continue
            if _is_link(st):
                w.skipped.append((rel, "a link; links are never followed"))
            elif stat.S_ISDIR(st.st_mode):
                if is_never(Path(rel), is_dir=True) or is_env_dir(folder / rel):
                    w.never.append(rel + "/")
                    continue
                why = prune(rel) if prune else None
                if why is not None:
                    w.pruned.append((rel + "/", why))
                else:
                    subdirs.append(rel)
            elif stat.S_ISREG(st.st_mode):
                w.files.append(folder / rel)
            else:
                w.skipped.append((rel, "not a regular file"))
        stack.extend(reversed(subdirs))
    w.files.sort()
    return w


def list_files(folder: Path) -> list[Path]:
    """The regular files of a folder, never-hand-in folders not entered, links not followed."""
    return walk(folder).files


def unreadable(path: Path) -> str | None:
    """Why the file cannot be opened for reading, or None if it can."""
    try:
        with open(path, "rb"):
            return None
    except OSError as e:
        return _why(e)


def read_text(path: Path) -> str | None:
    """The file's text if it is UTF-8 without NUL bytes, else None."""
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def type_warning(name: str) -> list[Finding]:
    """TY2 for a name whose extension is none of the accepted kinds (refused types are TY1's)."""
    suffix = Path(name).suffix.lower()
    if not suffix or suffix in ACCEPTED_EXT or suffix in REFUSED_EXT:
        return []
    return [Finding(WARNING, "TY2", f"{suffix} is none of the kinds the platform names (text, code, JSON, CSV, YAML, "
                                    "Markdown, notebooks), so it may be refused by type; if it is, upload a "
                                    "byte-identical .txt copy (verify recognises it, VF5)", name)]


def size_findings(size: int, name: str) -> list[Finding]:
    """SZ1 over 2 MiB; SZ4 between 2,000,000 bytes and 2 MiB."""
    if size > MAX_FILE:
        return [Finding(ERROR, "SZ1", f"{size / 2**20:.1f} MiB, over the 2 MiB limit for one file", name)]
    if size > MAX_FILE_DECIMAL:
        return [Finding(WARNING, "SZ4", f"{size:,} bytes: over 2,000,000, so over the platform's \"2 MB a file\" if "
                                        "that means decimal megabytes (which is not stated)", name)]
    return []


def total_findings(total: int, count: int) -> list[Finding]:
    """SZ2 over 20 MiB in all, SZ4 between 20,000,000 bytes and 20 MiB, SZ3 over 60 files."""
    out = []
    if total > MAX_TOTAL:
        out.append(Finding(ERROR, "SZ2", f"{total / 2**20:.1f} MiB in all, over the 20 MiB limit"))
    elif total > MAX_TOTAL_DECIMAL:
        out.append(Finding(WARNING, "SZ4", f"{total:,} bytes in all: over 20,000,000, so over the platform's \"20 MB in "
                                           "all\" if that means decimal megabytes (which is not stated)"))
    if count > MAX_FILES:
        out.append(Finding(WARNING, "SZ3", f"{count} files: more than the 60 one upload request takes, so send "
                                           "them in more than one request while the link works"))
    return out


def check_files(folder: Path, walked: Walked | None = None) -> list[Finding]:
    out: list[Finding] = []
    w = walked if walked is not None else walk(folder)
    files = w.files
    for r in w.never:
        what = ("a virtualenv, cache or tool folder, not entered" if r.endswith("/")
                else "cache, editor or OS file")
        out.append(Finding(ERROR, "EX1", f"should never be handed in ({what})", r))
    for r, why in w.skipped:
        out.append(Finding(WARNING, "EX2", f"not checked: {why}", r))
    total = 0
    for p in files:
        rel = p.relative_to(folder)
        try:
            size = p.lstat().st_size
        except OSError as e:
            out.append(Finding(WARNING, "EX2", f"not checked: unreadable ({_why(e)})", rel.as_posix()))
            continue
        total += size
        if p.suffix.lower() in REFUSED_EXT:
            out.append(Finding(ERROR, "TY1", f"{p.suffix} files are refused by the platform; publisher PDFs "
                                             "and other binaries stay local", str(rel)))
        elif size <= MAX_FILE and read_text(p) is None:  # an oversized file is not read (SZ1 says enough)
            why = unreadable(p)
            if why:
                out.append(Finding(WARNING, "EX2", f"not checked: unreadable ({why})", rel.as_posix()))
            else:
                out.append(Finding(ERROR, "TY1", "not UTF-8 text; the platform takes text files only", str(rel)))
        else:
            out += type_warning(rel.as_posix())
        out += size_findings(size, rel.as_posix())
    out += total_findings(total, len(files))
    if not files and not w.never and not w.skipped:
        out.append(Finding(ERROR, "EX0", "the folder is empty"))
    return out


# ---------------------------------------------------------------- personal details and keys


def _word(value: str) -> re.Pattern:
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(value) + r"(?![A-Za-z0-9])", re.IGNORECASE)


@functools.lru_cache(maxsize=8)
def _user_config(path: str | None, mtime: float) -> config.ScanConfig:
    return config.load_user(Path(path) if path else None)


def user_config() -> config.ScanConfig:
    """The user config (config.py), read once per file version."""
    p = config.default_path()
    try:
        mtime = p.stat().st_mtime if p is not None else 0.0
    except OSError:
        mtime = 0.0
    if p is None:
        return config.ScanConfig()
    return _user_config(str(p), mtime)


def _compile(pattern: str) -> re.Pattern | None:
    try:
        return re.compile(pattern, re.IGNORECASE)
    except (re.error, OverflowError, RecursionError):
        return None


def personal_patterns(m: Manifest) -> list[tuple[re.Pattern, str]]:
    pats = [(p, "a home path") for p in HOME_PATHS]
    pats += [(p, "a machine name") for p in MACHINE_NAMES]
    pats.append((EMAIL, "an email address"))
    for value, what in ((_safe(socket.gethostname), "this machine's name"), (_safe(getpass.getuser), "your user name")):
        if value and len(value) >= 4 and value.lower() not in _COMMON_NAMES:
            pats.append((_word(value), what))
    uc = user_config()
    for src, extra, regexes in (("your user config", uc.extra, uc.patterns),
                                ("slk.toml [scan]", m.personal_extra, m.personal_patterns)):
        pats += [(_word(v), f"a string from {src}") for v in extra if v.strip()]
        pats += [(p, f"a pattern from {src}") for p in map(_compile, regexes) if p is not None]
    return pats


def scan_setup(m: Manifest) -> list[Finding]:
    """Once per run: a note on the user config (counts only), and errors for patterns that could not be used."""
    uc = user_config()
    out = []
    where = _home_short(uc.path) if uc.path is not None else ""
    if uc.error:
        out.append(Finding(ERROR, "PD9", f"the user config {where} could not be read, so its patterns were not "
                                         f"used: {uc.error}"))
    elif uc.path is not None and uc.path.is_file():
        out.append(Finding(NOTE, "UC0", f"user config {where}: {len(uc.extra)} strings, {len(uc.patterns)} "
                                        "patterns"))
    elif uc.path is None:
        out.append(Finding(NOTE, "UC0", "no user config: SLK_CONFIG is set but empty"))
    else:
        out.append(Finding(NOTE, "UC0", f"no user config at {where}; `slk config --init` writes one for your own "
                                        "user and machine names"))
    for src, regexes in (("the user config", uc.patterns), ("slk.toml [scan]", m.personal_patterns)):
        for r in regexes:
            if _compile(r) is None:
                out.append(Finding(ERROR, "PD9", f"{src} pattern {_mask(r)!r} is not a valid regular expression "
                                                 "(shown shortened)"))
    return out


def _home_short(p: Path) -> str:
    """A path with the home folder shown as ~, so the note itself holds no user name."""
    try:
        return "~/" + p.resolve().relative_to(Path.home().resolve()).as_posix()
    except (ValueError, OSError, RuntimeError):  # elsewhere, or no home folder known
        return p.as_posix()


def _safe(fn) -> str:
    try:
        return fn() or ""
    except Exception:
        return ""


def seal_active(m: Manifest) -> bool:
    """The seal scan runs unless [seal] state = "opened"."""
    return m.seal_state != "opened"


def valid_allowances(m: Manifest) -> list[tuple[int, dict]]:
    """The [seal] allow entries that can be applied: (index, entry) with file, match and reason all set."""
    return [(i, a) for i, a in enumerate(m.seal_allow)
            if isinstance(a, dict) and all(isinstance(a.get(k), str) and a[k].strip()
                                           for k in ("file", "match", "reason"))]


def _file_matches(name: str | None, pattern: str) -> bool:
    if not name:
        return False
    n = name.replace("\\", "/").lower()
    pat = pattern.replace("\\", "/").removeprefix("./").lower()
    return n == pat or n.endswith("/" + pat) or fnmatch.fnmatchcase(n, pat)


def scan_text(text: str, name: str | None, m: Manifest, used: set[int] | None = None,
              exempt: dict[int, list[tuple[int, int]]] | None = None) -> list[Finding]:
    """Personal details, keys and forbidden seal patterns in one text (a file or an outgoing message).

    Forbidden JSON keys are looked for only in .json files: code that merely names a key is not an output.
    A seal pattern hit that a [seal] allow entry covers is a note (SL2); the entry's index is added to used.
    exempt maps a line number to (start, end) spans of that line in which personal-detail hits are not reported
    (the required credit sentence of hand-in drafts, which names the contributor on purpose).
    """
    out: list[Finding] = []
    is_json = bool(name) and name.lower().endswith(".json")
    allow = [a.lower() for a in m.personal_allow + user_config().allow if a.strip()]
    pd = personal_patterns(m)
    seal = []
    active = seal_active(m)
    for s in (m.forbidden_patterns if active else []):
        try:
            seal.append(re.compile(s, re.IGNORECASE))
        except (re.error, OverflowError, RecursionError):
            pass  # reported once per run by seal_setup (SL9)
    keys_json = [re.compile(r"[\"']" + re.escape(k) + r"[\"']\s*:") for k in (m.forbidden_keys if active else [])]
    allowances = [(i, a) for i, a in valid_allowances(m) if _file_matches(name, a["file"])]
    for n, line in enumerate(text.splitlines(), 1):
        spans: list[tuple[int, int]] = []
        for pat, what in pd:
            low = line.lower()
            for hit in pat.finditer(line):
                # Allowed: the hit holds an allowed string, or sits inside one of its occurrences on this line (a
                # name that is merely part of an allowed address elsewhere is still a hit).
                if any(a in hit.group(0).lower() or _covers(low, a, hit.start(), hit.end()) for a in allow):
                    continue
                if any(s <= hit.start() and hit.end() <= e for s, e in (exempt or {}).get(n, ())):
                    continue  # inside the required credit sentence
                if any(hit.start() < e and s < hit.end() for s, e in spans):
                    continue  # one finding per detail, even when two patterns see it
                spans.append((hit.start(), hit.end()))
                out.append(Finding(ERROR, "PD1", f"{what}: {_mask(hit.group(0))}", name, n))
        for pat in KEYS:
            if pat.search(line):
                out.append(Finding(ERROR, "KY1", "looks like a key or password; the platform refuses it", name, n))
        for pat in seal:
            hits = [h for h in pat.finditer(line) if h.end() > h.start()] or (
                [pat.search(line)] if pat.search(line) else [])
            if not hits:
                continue
            # Each hit needs its own allowance: the allowed text must cover the hit, so a second value on the same
            # line is still an error.
            allowed, refused = [], 0
            for h in hits:
                ok = [(i, a) for i, a in allowances if _covers(line, a["match"], h.start(), h.end())]
                if ok:
                    allowed.append(ok)
                else:
                    refused += 1
            if refused:
                out.append(Finding(ERROR, "SL1", f"matches forbidden output kind /{pat.pattern}/", name, n))
            elif allowed:
                if used is not None:
                    used.update(i for ok in allowed for i, _ in ok)
                out.append(Finding(NOTE, "SL2", f"matches /{pat.pattern}/, allowed in slk.toml [seal] allow: "
                                                f"{allowed[0][0][1]['reason']}", name, n))
        for k, pat in zip(m.forbidden_keys, keys_json):
            if is_json and pat.search(line):
                out.append(Finding(ERROR, "SL1", f"holds forbidden output key {k!r}", name, n))
    return out


def _covers(line: str, match: str, start: int, end: int) -> bool:
    """An occurrence of match on the line spans the hit [start, end)."""
    i = line.find(match)
    while i != -1:
        if i <= start and end <= i + len(match):
            return True
        i = line.find(match, i + 1)
    return False


def _mask(s: str) -> str:
    """Show enough of a hit to find it (the line number does the rest), not the whole detail."""
    if len(s) <= 8:
        return s[:1] + "..."
    return s[:3] + "..." + s[-2:]


def check_contents(folder: Path, m: Manifest, files: list[Path] | None = None,
                   used: set[int] | None = None) -> list[Finding]:
    out: list[Finding] = []
    for p in (files if files is not None else list_files(folder)):
        rel = p.relative_to(folder)
        try:
            if p.stat().st_size > MAX_FILE:
                continue  # never read whole; check_files reports it (SZ1)
        except OSError:
            continue
        text = read_text(p)
        if text is None:
            continue
        out += scan_text(text, str(rel), m, used)
        if m.forbidden_keys and seal_active(m) and p.suffix.lower() == ".json":
            out += _json_keys(text, str(rel), m.forbidden_keys)
    return _dedupe(out)


def check_named(files: dict[str, Path], m: Manifest, used: set[int] | None = None) -> list[Finding]:
    """Size, type and content checks of files named by their upload name (files from outside the checked folder
    that `stage` adds: `extra` files, the lock file from a parent folder)."""
    out: list[Finding] = []
    for name, p in sorted(files.items()):
        try:
            size = p.stat().st_size
        except OSError as e:
            out.append(Finding(WARNING, "EX2", f"not checked: unreadable ({_why(e)})", name))
            continue
        out += size_findings(size, name)
        if size > MAX_FILE:
            continue
        text = read_text(p)
        if text is None:
            why = unreadable(p)
            out.append(Finding(WARNING, "EX2", f"not checked: unreadable ({why})", name) if why else
                       Finding(ERROR, "TY1", "not UTF-8 text; the platform takes text files only", name))
            continue
        out += type_warning(name)
        out += scan_text(text, name, m, used)
        if m.forbidden_keys and seal_active(m) and name.lower().endswith(".json"):
            out += _json_keys(text, name, m.forbidden_keys)
    return _dedupe(out)


def _json_keys(text: str, name: str, keys: list[str]) -> list[Finding]:
    """Forbidden keys in JSON written on one line (the line scan catches the pretty-printed case)."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return []
    found: set[str] = set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in keys:
                    found.add(k)
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    try:
        walk(data)
    except RecursionError:  # nested deeper than Python's limit: the line scan still ran
        pass
    return [Finding(ERROR, "SL1", f"holds forbidden output key {k!r}", name) for k in sorted(found)]


def dedupe(fs: list[Finding]) -> list[Finding]:
    return _dedupe(fs)


def _dedupe(fs: list[Finding]) -> list[Finding]:
    seen, out = set(), []
    for f in fs:
        key = (f.rule, f.file, f.line, f.message)
        if f.line is None and any(g.rule == f.rule and g.file == f.file and g.message == f.message for g in out):
            continue
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def seal_reminder(m: Manifest) -> Finding:
    if not seal_active(m):
        when = f" on {m.seal_opened}" if m.seal_opened else ""
        return Finding(NOTE, "SL0", f"the seal was opened{when} (slk.toml [seal] state = \"opened\"): its forbidden "
                                    "kinds are kept as a record and were not scanned for")
    if m.forbidden_keys or m.forbidden_patterns:
        msg = ("seal scan ran on the manifest's forbidden kinds; it cannot catch values from which a sealed "
               "reading could be derived. Ask by hand: could anything here be combined into a sealed value?")
    else:
        msg = ("no forbidden output kinds in slk.toml, so no seal scan ran. If a sealed reading rests on this "
               "step, add them, and ask by hand: could anything here be combined into a sealed value?")
    return Finding(NOTE, "SL0", msg)


def seal_setup(m: Manifest, used: set[int] | None = None) -> list[Finding]:
    """Once per run: errors for a [seal] state or allow entry that cannot be used, and, when used is given (a whole
    folder was scanned), a warning for each allow entry that matched no hit."""
    out = []
    if seal_active(m):
        for pat in m.forbidden_patterns:
            try:
                re.compile(pat)
            except (re.error, OverflowError, RecursionError) as e:
                out.append(Finding(ERROR, "SL9", f"slk.toml forbidden pattern {pat!r} is not a valid regex: {e}"))
    if m.seal_state not in ("sealed", "opened"):
        out.append(Finding(ERROR, "SL8", f"slk.toml [seal] state is {m.seal_state!r}; use \"sealed\" or \"opened\""))
    good = dict(valid_allowances(m))
    for i, a in enumerate(m.seal_allow):
        if i not in good:
            out.append(Finding(ERROR, "SL8", f"slk.toml [seal] allow entry {i + 1} needs file, match and reason; "
                                             "it was not applied"))
        elif used is not None and seal_active(m) and i not in used:
            out.append(Finding(WARNING, "SL7", f"slk.toml [seal] allow entry {i + 1} ({a['file']}) matched no hit: "
                                               "remove it, or check that its line is unchanged"))
    return out


# ---------------------------------------------------------------- lock file


def check_lock(folder: Path, m: Manifest, files: list[Path] | None = None) -> list[Finding]:
    if not m.lock_required:
        if not m.lock_reason:
            return [Finding(ERROR, "LK2", "slk.toml sets lock.required = false without a reason")]
        return [Finding(NOTE, "LK0", f"no lock file, on purpose: {m.lock_reason}")]
    files = files if files is not None else list_files(folder)
    want = m.lock_file.replace("\\", "/").removeprefix("./").lower()
    if any(p.relative_to(folder).as_posix().lower() == want for p in files):  # at that path, as stage looks for it
        return []
    if m.path is None:  # no slk.toml was used: a staged folder never has one, so its lock rule is the step's
        return [Finding(ERROR, "LK1", f"{m.lock_file} is missing, and no slk.toml says it may be. A staged folder has "
                                      "no slk.toml: check it with --manifest STEP/slk.toml to use the step's lock rule "
                                      "(stage already checks it that way)")]
    return [Finding(ERROR, "LK1", f"{m.lock_file} is missing; add it, or set lock.required = false with a "
                                  "reason in slk.toml")]
