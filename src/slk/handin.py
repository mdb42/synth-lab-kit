"""Checks of the hand-in as a whole, by the rules the platform publishes for an upload and its intake (December 2026).

Rules:
  DC1 error    DECLARATION.json is in the hand-in: the platform writes it (declareContributionChoices); never upload it
  DC0 note     how many files to hand in are "results" by the platform's definition, which decides declaredFirst
  FL1 warning  a hand-in with code lacks one of what the intake's files check asks for: code, environment, outputs
               and a log

The platform's definitions, as it states them: results are "any file that is not code or configuration (and any file
under an output, results or out folder)"; code is .py, .ipynb, .js, .sh and others it does not list; configuration
is .toml, .yml, requirements files and others it does not list. The kit counts only the kinds named, so where the
platform's lists are longer the kit calls more files results than it does: a reminder errs on the early side.
What the intake's files check accepts as "environment", "outputs" and "a log" is not published; FL1 is the kit's
reading, and a warning only.
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from slk import checks
from slk.findings import ERROR, NOTE, WARNING, Finding
from slk.manifest import Manifest

DECLARATION = "DECLARATION.json"
# As the platform names them; see the module docstring.
CODE_EXT = {".py", ".ipynb", ".js", ".sh"}
CONFIG_EXT = {".toml", ".yml", ".yaml"}
RESULT_DIRS = {"output", "outputs", "results", "out"}  # "outputs" is the kit's addition, to err on the early side
DATA_EXT = {".json", ".jsonl", ".ndjson", ".csv", ".tsv", ".npy", ".npz", ".txt", ".dat"}
LOG_EXT = {".log", ".err"}
ENV_NAMES = {"environment.yml", "environment.yaml", "pyproject.toml", "replay.yaml", "pipfile", "pipfile.lock",
             "uv.lock", "poetry.lock", "conda-lock.yml"}


def is_declaration(name: str) -> bool:
    """The platform's own DECLARATION.json, at the top of the contribution's folder (any case)."""
    return name.replace("\\", "/").removeprefix("./").lower() == DECLARATION.lower()


def _is_requirements(name: str) -> bool:
    return PurePosixPath(name).name.lower().startswith("requirements")


def is_code(name: str) -> bool:
    p = PurePosixPath(name)
    return not _in_result_dir(p) and p.suffix.lower() in CODE_EXT


def is_config(name: str) -> bool:
    p = PurePosixPath(name)
    return not _in_result_dir(p) and (p.suffix.lower() in CONFIG_EXT or _is_requirements(name))


def _in_result_dir(p: PurePosixPath) -> bool:
    return any(part.lower() in RESULT_DIRS for part in p.parts[:-1])


def is_result(name: str) -> bool:
    """A results file by the platform's definition: anything not code or configuration, and anything under an
    output, results or out folder."""
    return not (is_code(name) or is_config(name))


def check_handin(names: list[str], m: Manifest) -> list[Finding]:
    """Findings on the set of upload names (POSIX paths relative to the upload's folder)."""
    out: list[Finding] = []
    names = sorted(n.replace("\\", "/").removeprefix("./") for n in names)
    for n in names:
        if is_declaration(n):
            out.append(Finding(ERROR, "DC1", "the platform writes DECLARATION.json itself when the choices are "
                                             "declared (declareContributionChoices); do not upload it", n))
    results = [n for n in names if is_result(n) and not is_declaration(n)]
    if results:
        shown = ", ".join(results[:4]) + (f" and {len(results) - 4} more" if len(results) > 4 else "")
        out.append(Finding(NOTE, "DC0", f"{len(results)} of {len(names)} files are results by the platform's "
                                        f"definition (anything not code or configuration): {shown}. Declare the "
                                        "step's choices (declareContributionChoices) before the first upload of any "
                                        "of them, or the hand-in is recorded as not declared first"))
    out += _files_check(names, m)
    return out


def _files_check(names: list[str], m: Manifest) -> list[Finding]:
    """FL1: the intake asks that code, environment, outputs and a log are all present. Run only on a hand-in with
    code (a reading step may have none, and what the check asks of one is not published)."""
    if not any(is_code(n) for n in names):
        return []
    lower = {n.lower() for n in names}
    base = {PurePosixPath(n).name.lower() for n in names}
    lock = m.lock_file.replace("\\", "/").removeprefix("./").lower()
    env = (lock in lower or PurePosixPath(lock).name in base or any(_is_requirements(n) for n in names)
           or bool(base & ENV_NAMES) or (not m.lock_required and bool(m.lock_reason)))
    if m.outputs_explicit:
        outputs = any(checks.glob_match(n, m.outputs) for n in names)
    else:
        outputs = any(_in_result_dir(PurePosixPath(n)) or PurePosixPath(n).suffix.lower() in DATA_EXT
                      for n in names if not is_declaration(n))
    log = any(PurePosixPath(n).suffix.lower() in LOG_EXT or "log" in PurePosixPath(n).stem.lower() for n in names)
    missing = [what for what, there in (("an environment record (a lock or requirements file; or, in slk.toml, "
                                         "lock.required = false with a reason)", env),
                                        ("outputs" + (" (a file matching [provenance] outputs)" if m.outputs_explicit
                                                      else ""), outputs),
                                        ("a log (a .log file, or one with \"log\" in its name)", log)) if not there]
    if not missing:
        return []
    return [Finding(WARNING, "FL1", "the platform's intake checks that code, environment, outputs and a log are all "
                                    f"present; this hand-in has code but no {'; no '.join(missing)}. (What the "
                                    "intake accepts for each is not published; this is the kit's reading.)")]
