"""Findings, how they are reported, and the one output contract every command keeps.

Exit codes: 0 no errors, 1 errors found, 2 a usage problem (UsageError). With --json every command prints one object,
the envelope: schema_version, command, version, ok, counts, the command's own fields, then findings. See
docs/usage.md, "Output for programs".
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from slk import __version__

ERROR = "error"
WARNING = "warning"
NOTE = "note"
LEVELS = (ERROR, WARNING, NOTE)
_ORDER = {ERROR: 0, WARNING: 1, NOTE: 2}

SCHEMA_VERSION = 1  # raised only when a field changes meaning or goes away; new fields may be added within one version

EXIT_OK, EXIT_ERRORS, EXIT_USAGE = 0, 1, 2


class UsageError(SystemExit):
    """A usage problem: bad arguments, a missing or unreadable file, a manifest that does not parse, a refusal to
    overwrite. Exit code 2. (A SystemExit, so code that calls the library and expects one still gets one.)"""

    def __init__(self, message: str):
        super().__init__(EXIT_USAGE)
        self.message = message

    def __str__(self) -> str:
        return self.message


@dataclass(frozen=True)
class Finding:
    level: str  # error, warning or note
    rule: str  # short id, e.g. PD1
    message: str
    file: str | None = None  # path relative to the checked folder
    line: int | None = None

    def where(self) -> str:
        if self.file is None:
            return ""
        return f"{self.file}:{self.line}: " if self.line else f"{self.file}: "


def sort(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: (_ORDER[f.level], f.file or "", f.line or 0, f.rule))


def has_errors(findings: list[Finding]) -> bool:
    return any(f.level == ERROR for f in findings)


def counts(findings: list[Finding]) -> dict[str, int]:
    return {lvl: sum(f.level == lvl for f in findings) for lvl in LEVELS}


def exit_code(findings: list[Finding]) -> int:
    return EXIT_ERRORS if has_errors(findings) else EXIT_OK


def render_text(findings: list[Finding], ready: str = "ready to hand in, as far as these checks go",
                not_ready: str = "NOT READY to hand in") -> str:
    out = [f"{f.level.upper():7} {f.rule:4} {f.where()}{f.message}" for f in sort(findings)]
    c = counts(findings)
    out.append(f"{c[ERROR]} errors, {c[WARNING]} warnings, {c[NOTE]} notes: {not_ready if c[ERROR] else ready}.")
    return "\n".join(out)


def finding_dict(f: Finding) -> dict:
    d = asdict(f)
    if d["file"] is not None:
        d["file"] = d["file"].replace("\\", "/")
    return d


def envelope(command: str, findings: list[Finding], **fields) -> dict:
    """The JSON object every command prints with --json."""
    return {"schema_version": SCHEMA_VERSION, "command": command, "version": __version__,
            "ok": not has_errors(findings), "counts": counts(findings), **fields,
            "findings": [finding_dict(f) for f in sort(findings)]}


def usage_envelope(command: str, message: str) -> dict:
    """The JSON object for a usage problem (exit 2)."""
    return {"schema_version": SCHEMA_VERSION, "command": command, "version": __version__, "ok": False,
            "counts": counts([]), "error": message, "findings": []}


def render_json(findings: list[Finding], command: str = "check", **fields) -> str:
    return json.dumps(envelope(command, findings, **fields), indent=2)
