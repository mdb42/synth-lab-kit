"""replay.yaml: a check of the replay manifest, when a hand-in has one.

The platform replays a hand-in with code when it carries a replay.yaml at the top of the hand-in folder. The ledger
owner published its format in December 2026 (docs/evidence.md, P9):

    python: "3.12"                  3.9 to 3.13
    requirements: requirements.txt  every package pinned as name==version
    run: python run.py              the one command (one line) that makes the whole run and writes the outputs
    inputs:                         the input files it reads (paths inside the folder, never the outputs file)
      - data/input.csv
    outputs: outputs/results.json   a .json file holding each value the step's checks read as a decimal string
    gpu: false                      optional
    timeout_seconds: 600            optional, 30 s to 4 h, default 600

The replay runs only that command in a sandbox with no network, read-only inputs and none of the contributor's
outputs; it plants its own errors in the inputs and compares the outputs with the step's declared checks on the
server. The kit runs nothing. It checks the form of each value and that the files named are in the hand-in.

The kit has no YAML library (standard library only), so it reads the block-style top level a replay manifest uses:
`key: value` lines, with indented `- item` lists, inline `[a, b]` lists and `|` or `>` blocks.

Rules:
  RP1 error    not well formed: a tab in the indentation, a key given twice, or a top-level line that is not
               `key: value`
  RP2 warning  a top-level key that is none of the published ones; one of python, requirements, run, outputs not
               given; a replay.yml beside no replay.yaml; a replay.yaml that is not at the top of the hand-in
  RP3 warning  a file that run, requirements, inputs or outputs names is not in the hand-in
  RP4 warning  a value not in the published form: python outside 3.9-3.13, run not one line, outputs not one .json
               file, an input that is the outputs file, gpu not true or false, timeout_seconds not a whole number
               from 30 to 14400, a requirements line not pinned as name==version
  RP0 note     what was read, and what the kit does not check (the outputs' contents, the replay itself)
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from slk.findings import ERROR, NOTE, WARNING, Finding

NAME = "replay.yaml"
REQUIRED = ("python", "requirements", "run", "outputs")
KEYS = REQUIRED + ("inputs", "gpu", "timeout_seconds")
PYTHON = ((3, 9), (3, 13))
TIMEOUT = (30, 4 * 3600)
_KEY = re.compile(r"""^(?:"([^"]+)"|'([^']+)'|([A-Za-z_][\w.-]*))\s*:(?:[ \t]+(.*)|[ \t]*)$""")
_SCRIPT = re.compile(r"\.(?:py|sh|ipynb|js|r|jl)$", re.IGNORECASE)
_FILE = re.compile(r"\.(?:txt|lock|toml|in|cfg)$", re.IGNORECASE)
_PIN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*(?:\[[A-Za-z0-9._,-]+\])?==[A-Za-z0-9][A-Za-z0-9.+!_-]*"
                  r"(?:\s*;.*)?(?:\s+--hash=\S+)*$")


def _strip(v: str) -> str:
    """A scalar without its comment and quotes."""
    v = v.strip()
    if v[:1] in "\"'" and len(v) >= 2:
        end = v.find(v[0], 1)
        if end > 0:
            return v[1:end]
    return re.split(r"\s+#", v, maxsplit=1)[0].strip()


def _items(raw: str, block: list[str]) -> tuple[list[str], str]:
    """The values of a key and their form: an inline list, a scalar, an indented list, or a | or > block."""
    raw = (raw or "").strip()
    if raw and raw[0] not in "[|>":
        raw = _strip(raw)
    if raw.startswith("["):
        inner = re.split(r"\]\s*(?:#.*)?$", raw[1:], maxsplit=1)[0]
        return [x for x in (_strip(p) for p in inner.split(",")) if x], "list"
    if raw and raw[0] in "|>":
        return [ln.strip() for ln in block if ln.strip() and not ln.strip().startswith("#")], "block"
    if raw:
        return [raw], "scalar"
    out = []
    for ln in block:
        s = ln.strip()
        if s.startswith("- "):
            out.append(_strip(s[2:]))
        elif s == "-":
            continue
        elif s and not s.startswith("#"):
            out.append(_strip(s))  # a mapping or a continued scalar: kept as text
    return [x for x in out if x], "list" if out else "empty"


def parse(text: str) -> tuple[dict[str, tuple[int, list[str], str]], list[Finding], bool]:
    """Top-level keys -> (line, values, form); findings (RP1); and whether the top level could be read at all."""
    keys: dict[str, tuple[int, list[str], str]] = {}
    out: list[Finding] = []
    cur, raw, block, line_no = None, "", [], 0

    def close():
        if cur is not None:
            keys[cur] = (line_no, *_items(raw, block))

    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = line[:len(line) - len(line.lstrip(" \t"))]
        if "\t" in indent:
            out.append(Finding(ERROR, "RP1", "a tab in the indentation; YAML allows spaces only", NAME, n))
            continue
        if indent:
            if cur is not None:
                block.append(line)
            continue
        if line.startswith(("---", "...", "%")):
            continue
        if line.startswith(("{", "?", "&", "!", "*")):
            close()
            return keys, out, False  # flow, complex or tagged top level: valid YAML the kit does not read
        m = _KEY.match(line.rstrip())
        if not m:
            out.append(Finding(ERROR, "RP1", "not a top-level `key: value` line", NAME, n))
            continue
        close()
        cur = m.group(1) or m.group(2) or m.group(3)
        raw, block, line_no = m.group(4) or "", [], n
        if cur in keys:
            out.append(Finding(ERROR, "RP1", f"the key {cur!r} is given twice (first on line {keys[cur][0]})",
                               NAME, n))
    close()
    return keys, out, True


def _norm(p: str) -> str:
    return p.replace("\\", "/").removeprefix("./")


def check_replay(files: dict[str, Path]) -> list[Finding]:
    """files: upload name (POSIX) -> local file. Nothing is said when the hand-in has no replay manifest."""
    names = {_norm(k).lower(): k for k in files}
    key = names.get(NAME)
    if key is None:
        deeper = [k for n, k in names.items() if n.endswith("/" + NAME)]
        if deeper:
            return [Finding(WARNING, "RP2", "replay.yaml goes at the top of the hand-in folder; this one is not "
                                            "read there", deeper[0])]
        other = names.get("replay.yml")
        if other is not None:
            return [Finding(WARNING, "RP2", "the platform names its replay manifest replay.yaml; a replay.yml may "
                                            "not be read", other)]
        return []
    try:
        text = files[key].read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return []  # unreadable or not UTF-8: EX2 or TY1 says so
    keys, out, readable = parse(text)
    if not readable:
        return out + [Finding(NOTE, "RP0", "replay.yaml uses a top-level form the kit does not read (flow, complex "
                                           "or tagged); not checked further", key)]
    if not keys and not out:
        return [Finding(WARNING, "RP2", "replay.yaml holds no keys", key)]
    for k, (n, _, _) in keys.items():
        if k not in KEYS:
            out.append(Finding(WARNING, "RP2", f"{k!r} is none of the published keys ({', '.join(KEYS)}); check "
                                               "the spelling", key, n))
    for k in REQUIRED:
        if k not in keys:
            why = " (a replay runs only the declared run command)" if k == "run" else ""
            out.append(Finding(WARNING, "RP2", f"no `{k}`{why}", key))
    out += _forms(keys, key, files, names)
    for k in ("run", "requirements", "inputs", "outputs"):
        if k not in keys:
            continue
        n, values, _ = keys[k]
        for path in _named_files(k, values):
            if not _present(path, names):
                why = (" (the intake's files check wants outputs present)" if k == "outputs" else
                       " (the replay reads inputs from the hand-in)" if k == "inputs" else "")
                out.append(Finding(WARNING, "RP3", f"{k} names {path}, which is not in the hand-in{why}", key, n))
    given = [k for k in KEYS if k in keys]
    out.append(Finding(NOTE, "RP0", f"replay.yaml read: {', '.join(given) or 'no published keys'}. The kit checks "
                                    "the form of the values and the files they name; it does not check that the "
                                    "outputs hold the step's values as decimal strings, and does not replay", key))
    return out


def _forms(keys, key: str, files: dict[str, Path], names: dict[str, str]) -> list[Finding]:
    """RP4: each value against the published form."""
    out = []

    def warn(k, msg):
        out.append(Finding(WARNING, "RP4", msg, key, keys[k][0]))

    if "python" in keys:
        vals = keys["python"][1]
        m = re.fullmatch(r"(\d+)\.(\d+)", vals[0]) if len(vals) == 1 else None
        if not m or not PYTHON[0] <= (int(m[1]), int(m[2])) <= PYTHON[1]:
            warn("python", f"python {', '.join(vals) or '(empty)'}: the platform takes one version from 3.9 to "
                           "3.13, written as \"3.12\"")
    if "run" in keys:
        vals, form = keys["run"][1], keys["run"][2]
        if len(vals) != 1 or form == "list":
            warn("run", "run is one command on one line (it makes the whole run and writes the outputs)")
    if "outputs" in keys:
        vals = keys["outputs"][1]
        if len(vals) != 1 or not vals[0].lower().endswith(".json") or any(c in vals[0] for c in "*?["):
            warn("outputs", "outputs is one .json file holding each value the step's checks read, as a decimal "
                            "string")
        elif "inputs" in keys and _norm(vals[0]).lower() in {_norm(v).lower() for v in keys["inputs"][1]}:
            warn("inputs", f"inputs names the outputs file {vals[0]}; the replay runs without the contributor's "
                           "outputs")
    if "gpu" in keys:
        vals = keys["gpu"][1]
        if len(vals) != 1 or vals[0].lower() not in ("true", "false"):
            warn("gpu", "gpu is true or false")
    if "timeout_seconds" in keys:
        vals = keys["timeout_seconds"][1]
        if len(vals) != 1 or not vals[0].isdigit() or not TIMEOUT[0] <= int(vals[0]) <= TIMEOUT[1]:
            warn("timeout_seconds", f"timeout_seconds is a whole number from {TIMEOUT[0]} to {TIMEOUT[1]} "
                                    "(30 s to 4 h; 600 when not given)")
    if "requirements" in keys:
        n = keys["requirements"][0]
        for path in _named_files("requirements", keys["requirements"][1]):
            local = names.get(_norm(path).lower())
            if local is None:
                continue
            try:
                lines = files[local].read_bytes().decode("utf-8-sig").splitlines()
            except (OSError, UnicodeDecodeError):
                continue
            reqs = [re.split(r"\s+#", ln, maxsplit=1)[0].strip() for ln in lines]
            loose = [r for r in reqs if r and not r.startswith(("#", "-")) and not _PIN.match(r)]
            if loose:
                shown = ", ".join(loose[:3]) + (f" and {len(loose) - 3} more" if len(loose) > 3 else "")
                out.append(Finding(WARNING, "RP4", f"{path}: every package is pinned as name==version; not pinned: "
                                                   f"{shown}", key, n))
    return out


def _named_files(key: str, values: list[str]) -> list[str]:
    """The paths a key's values name, as far as they can be told from a command or a package name: scripts in run;
    files (not package pins) in requirements; every value without spaces in inputs and outputs."""
    found = []
    for v in values:
        if key in ("outputs", "inputs"):
            if v and " " not in v:
                found.append(v)
            continue
        for tok in re.split(r"[\s;&|]+", v):
            tok = tok.strip("\"'()")
            if not tok or tok.startswith(("-", "/", "$", "~")) or ":" in tok or "://" in tok or ".." in tok.split("/"):
                continue
            if key == "run" and _SCRIPT.search(tok):
                found.append(tok)
            elif key == "requirements" and _FILE.search(tok) and not re.search(r"[=<>!~]", tok):
                found.append(tok)
    return list(dict.fromkeys(found))


def _present(path: str, names: dict[str, str]) -> bool:
    p = _norm(path).lower()
    if any(c in p for c in "*?["):
        return any(fnmatch.fnmatchcase(n, p) for n in names)
    return p in names or any(n.startswith(p.rstrip("/") + "/") for n in names)  # a file, or a folder of files
