"""The per-user config: scan patterns that belong to one person, kept outside every repository.

Where it is read from (the first that applies):
  1. the file named by the SLK_CONFIG environment variable (an empty value means no user config);
  2. Windows: %APPDATA%\\slk\\config.toml;
  3. elsewhere: $XDG_CONFIG_HOME/slk/config.toml, or ~/.config/slk/config.toml.

The file has one table, the same [scan] table a step's slk.toml may hold:

    [scan]
    extra = ["my-user-name", "MY-PC-NAME"]   # strings that must never be handed in (matched as words, any case)
    patterns = ['lab-node-\\d+']             # regular expressions, any case
    allow = ["authors@example.org"]          # a hit inside (or holding) one of these, on its line, is not reported

Keep your own user names, host names, handles and private addresses here rather than in a repository's slk.toml:
the patterns themselves are personal details. `slk config` prints the path and what was loaded; `slk config --init`
writes a commented template.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ENV = "SLK_CONFIG"

TEMPLATE = """\
# slk user config: personal scan patterns, kept outside every repository.
# Strings in `extra` are matched as whole words, ignoring case; `patterns` are regular expressions.
[scan]
extra = []      # e.g. your user names, your machine's name, your handle
patterns = []   # e.g. 'my-lab-node-\\d+'
allow = []      # strings that may appear (an author's published address, say)
"""


@dataclass
class ScanConfig:
    extra: list[str] = field(default_factory=list)
    patterns: list[str] = field(default_factory=list)
    allow: list[str] = field(default_factory=list)
    path: Path | None = None
    error: str = ""  # set when the file exists but could not be read


def default_path() -> Path | None:
    """Where the user config is looked for; None when SLK_CONFIG is set but empty."""
    env = os.environ.get(ENV)
    if env is not None:
        return Path(env).expanduser() if env.strip() else None
    if os.name == "nt" and os.environ.get("APPDATA"):
        return Path(os.environ["APPDATA"]) / "slk" / "config.toml"
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return Path(base) / "slk" / "config.toml"


def scan_table(d: dict) -> tuple[list[str], list[str], list[str]]:
    """(extra, patterns, allow) from a parsed TOML document: [scan], and the older name [personal]."""
    extra, pats, allow = [], [], []
    for name in ("scan", "personal"):
        t = d.get(name, {})
        if not isinstance(t, dict):
            raise ValueError(f"[{name}] must be a table")
        for key, into in (("extra", extra), ("patterns", pats), ("allow", allow)):
            v = t.get(key, [])
            if not isinstance(v, list) or not all(isinstance(s, str) for s in v):
                raise ValueError(f"[{name}] {key} must be a list of strings, such as [\"a\", \"b\"]")
            into += v
    return extra, pats, allow


def load_user(path: Path | None = None) -> ScanConfig:
    """The user config, or an empty one if there is none. A file that cannot be parsed is reported, not fatal."""
    p = path if path is not None else default_path()
    if p is not None and p.exists() and not p.is_file():
        return ScanConfig(path=p, error="it is a folder, not a file")
    if p is None or not p.is_file():
        return ScanConfig(path=p)
    try:
        with p.open("rb") as fh:
            d = tomllib.load(fh)
        extra, pats, allow = scan_table(d)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError) as e:
        return ScanConfig(path=p, error=f"{e.__class__.__name__}: {e}")
    return ScanConfig(extra=extra, patterns=pats, allow=allow, path=p)


def write_template(path: Path) -> bool:
    """Write the template if no file exists there; True if written."""
    if os.path.lexists(path):  # never through a link, even a dangling one
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TEMPLATE, encoding="utf-8", newline="\n")
    return True
