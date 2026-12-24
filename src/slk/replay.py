"""replay.yaml: a light check of the replay manifest, when a hand-in has one.

The platform replays a hand-in with code automatically when it carries a replay.yaml, naming six keys: python,
requirements, tests, run, outputs, plants. Its intake checks that a replay.yaml, when there is one, is well formed.
Beyond the key names, the schema is not published (which keys are required, the form of each value, what plants
holds), so this check asks only what those words and YAML itself settle, and reads paths as relative to the
upload's folder, which is also an assumption. It does not run anything: a replay runs in the platform's sandbox
(network blocked, empty environment, read-only inputs without the contributor's outputs).

The kit has no YAML library (standard library only), so it reads the block-style top level that a replay manifest
is likely to use: `key: value` lines, with indented `- item` lists, inline `[a, b]` lists and `|` or `>` blocks.

Rules:
  RP1 error    not well formed: a tab in the indentation, a key given twice, or a top-level line that is not
               `key: value`
  RP2 warning  a top-level key that is none of the six; no `run` (a replay runs only the declared run command); a
               replay.yml beside no replay.yaml
  RP3 warning  a file that run, tests, requirements or outputs names is not in the hand-in
  RP0 note     what was read, which of the six keys were not given, and what the kit does not check
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

from slk.findings import ERROR, NOTE, WARNING, Finding

NAME = "replay.yaml"
KEYS = ("python", "requirements", "tests", "run", "outputs", "plants")
_KEY = re.compile(r"""^(?:"([^"]+)"|'([^']+)'|([A-Za-z_][\w.-]*))\s*:(?:[ \t]+(.*)|[ \t]*)$""")
_SCRIPT = re.compile(r"\.(?:py|sh|ipynb|js|r|jl)$", re.IGNORECASE)
_FILE = re.compile(r"\.(?:txt|lock|toml|in|yml|yaml|cfg)$", re.IGNORECASE)


def _strip(v: str) -> str:
    """A scalar without its comment and quotes."""
    v = v.strip()
    if v[:1] in "\"'" and len(v) >= 2:
        end = v.find(v[0], 1)
        if end > 0:
            return v[1:end]
    return re.split(r"\s+#", v, maxsplit=1)[0].strip()


def _items(raw: str, block: list[str]) -> list[str]:
    """The values of a key: an inline list, a scalar, an indented list, or a | or > block (its lines)."""
    raw = (raw or "").strip()
    if raw and raw[0] not in "[|>":
        raw = _strip(raw)
    if raw.startswith("["):
        inner = re.split(r"\]\s*(?:#.*)?$", raw[1:], maxsplit=1)[0]
        return [x for x in (_strip(p) for p in inner.split(",")) if x]
    if raw and raw[0] in "|>":
        return [ln.strip() for ln in block if ln.strip() and not ln.strip().startswith("#")]
    if raw:
        return [raw]
    out = []
    for ln in block:
        s = ln.strip()
        if s.startswith("- "):
            out.append(_strip(s[2:]))
        elif s == "-":
            continue
        elif s and not s.startswith("#"):
            out.append(_strip(s))  # a mapping or a continued scalar: kept as text, only scripts are looked for
    return [x for x in out if x]


def parse(text: str) -> tuple[dict[str, tuple[int, list[str]]], list[Finding], bool]:
    """Top-level keys -> (line, values); findings (RP1); and whether the top level could be read at all."""
    keys: dict[str, tuple[int, list[str]]] = {}
    out: list[Finding] = []
    cur, raw, block, line_no = None, "", [], 0

    def close():
        if cur is not None:
            keys[cur] = (line_no, _items(raw, block))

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
    for k, (n, _) in keys.items():
        if k not in KEYS:
            out.append(Finding(WARNING, "RP2", f"{k!r} is none of the keys the platform names "
                                               f"({', '.join(KEYS)}); check the spelling", key, n))
    if "run" not in keys:
        out.append(Finding(WARNING, "RP2", "no `run`: a replay runs only the declared run command", key))
    for k in ("run", "tests", "requirements", "outputs"):
        if k not in keys:
            continue
        n, values = keys[k]
        for path in _named_files(k, values):
            if not _present(path, names):
                why = (" (the replay collects it, and the intake's files check wants outputs present)"
                       if k == "outputs" else "")
                out.append(Finding(WARNING, "RP3", f"{k} names {path}, which is not in the hand-in{why}", key, n))
    absent = [k for k in KEYS if k not in keys]
    out.append(Finding(NOTE, "RP0", f"replay.yaml read: {', '.join(k for k in keys if k in KEYS) or 'no known keys'}"
                                    + (f"; not given: {', '.join(absent)}" if absent else "")
                                    + ". The platform publishes the key names only; the kit checks those, the "
                                      "files they name and YAML's own form, not the values, and does not replay",
                       key))
    return out


def _named_files(key: str, values: list[str]) -> list[str]:
    """The paths a key's values name, as far as they can be told from a command or a package name: scripts in run
    and tests; files (not package pins) in requirements; every value without spaces in outputs."""
    found = []
    for v in values:
        if key == "outputs":
            if v and " " not in v:
                found.append(v)
            continue
        for tok in re.split(r"[\s;&|]+", v):
            tok = tok.strip("\"'()")
            if not tok or tok.startswith(("-", "/", "$", "~")) or ":" in tok or "://" in tok or ".." in tok.split("/"):
                continue
            if key in ("run", "tests") and _SCRIPT.search(tok):
                found.append(tok)
            elif key == "requirements" and _FILE.search(tok) and not re.search(r"[=<>!~]", tok):
                found.append(tok)
    return list(dict.fromkeys(found))


def _present(path: str, names: dict[str, str]) -> bool:
    p = _norm(path).lower()
    if any(c in p for c in "*?["):
        return any(fnmatch.fnmatchcase(n, p) for n in names)
    return p in names or any(n.startswith(p.rstrip("/") + "/") for n in names)  # a file, or a folder of files
