"""`slk init STEP`: a new step folder from the layout that worked.

Writes slk.toml (every option, commented; the never-upload files excluded), README.md (the sections a step's README
keeps: status list, files, replay, reviews, AI use) and handin-drafts.md (aiModels, ## aiUse ending in the credit
sentence from the nearest [credit] table, ## note). Refuses, writing nothing, if any of them exists.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from slk import drafts
from slk.findings import WARNING, Finding, UsageError
from slk.manifest import NAME

FILES = (NAME, "README.md", "handin-drafts.md")

SLK_TOML = """\
# slk.toml for {step}. Every key is optional: uncomment what this step needs.
# Reference: docs/usage.md of synth-lab-kit; `slk check {step}` shows what would be handed in.

[stage]
# include = ["*.py", "*.json", "*.log", "README.md"]   # default: every file
exclude = ["handin-drafts.md", "SHA256SUMS", "*-SHA256SUMS"]   # read by a person; the server's checksum lists
# extra = [{{ from = "../other-step/input.json", as = "inputs/input.json" }}]

[lock]
# file = "requirements-lock.txt"   # looked for here, then in the parent folders up to the repository root
# required = false
# reason = "standard library only"   # needed when required = false

# [seal]                           # only if a sealed reading rests on this step
# forbidden_keys = []              # JSON keys that must not appear, at any depth
# forbidden_patterns = []          # regular expressions, matched in every text file
# state = "opened"                 # once the seal is opened: the record stays, the scan stops
# opened = "YYYY-MM-DD"
# allow = [{{ file = "README.md", match = "text on that line", reason = "why this hit is not the sealed value" }}]

# [scan]                           # strings for this step only; your own names go in the user config (slk config)
# extra = []
# patterns = []
# allow = []

# [provenance]
# outputs = ["result.json"]        # which files are outputs; each must hold the required keys
# required = ["code_sha256", "environment"]

# [verify]                         # slk verify: files uploaded under another name, or with no local copy
# renamed = {{ "upload-name.txt" = "local-name" }}
# absent = []
# server_written = []              # DECLARATION.json always is

# [credit]                         # the sentence `slk check --drafts` expects word for word at the end of the
#                                  # aiUse; usually in an slk.toml at the repository root (a step may set only
#                                  # subject). Write what is true of you: the kit cannot know what you did.
# line = "I, <name> (@<handle>), <what you did and did not do for this {{subject}}>"
# subject = "analysis"
# names = ["<name>", "@<handle>"]  # may appear only in the credit sentence
"""

README = """\
# {step}: <one-line title>

<What the step asks, in a sentence or two, and the plan snapshot this work follows.>

## Status

- [ ] Plan read and saved (`step-plan-snapshot-v<N>.txt`)
- [ ] Inputs checked against the primary source
- [ ] Choices declared on the platform (declare choices) before the first upload of any results file (anything not
      code or configuration, this README included) and in the script's docstring; script committed (or its SHA-256
      recorded) before its first run
- [ ] Run once; gates: <name: number, passed or not>
- [ ] Second check (a different model family if possible; the same family is not independent): <who, what, result>
- [ ] `slk check` clean; staged with `slk stage`; uploaded; `slk verify` clean
- [ ] aiUse and note in `handin-drafts.md` pass `slk check --drafts`; read by a person; handed in

## Files

| File | What it is |
|---|---|
| `README.md` | This file. |
| `slk.toml` | What to stage, the lock rule, which files are outputs. Never uploaded. |
| `handin-drafts.md` | The aiUse and the note, for a person to read before handing in. Never uploaded. |

## Replay

    python <script>.py

<Run time, and the environment it needs.> A replay.yaml at the top of the hand-in (python 3.9-3.13,
requirements pinned as name==version, run as one line, inputs, outputs as one .json file of decimal strings) lets the
platform replay the run in its sandbox: no network, an empty environment, the inputs read-only and without these
outputs.

## Reviews

<Each check of the work: who made it (model and family) or what tool, what it found, what changed.>

## AI use

<Which model did what: reading, code, runs, checks. The same facts as the aiUse.>
"""

DRAFTS = """\
aiModels: []

The list above is JSON, at most 8 entries such as {{"model": "...", "role": "wrote"}}, one per model and role: wrote,
ran, checked, wrote-text or other (provider and client may be added). A checked entry whose model family also wrote
or ran the work adds "independent": false (never true). A submissionId: line may follow aiModels. After a change
request, add a ## changed section (at most 2000 characters). aiUse takes 20-4000 characters, the note up to 4000.

## aiUse

<Which model did what: the reading, the code, the runs, the second check and which model family made it.> {credit}

## note

<The plan snapshot; the gates with their numbers; the planted errors found, if the plan has any; the reading;
questions for the ledger owner; the replay commands with run times; the environment.>
"""

NO_CREDIT = ("<The credit sentence: add a [credit] table to an slk.toml at the repository root (slk.toml here has a "
             "commented example); `slk credit` then prints it.>")


def init(step: Path) -> list[Path]:
    """Create the step folder's starting files; the paths written. UsageError if any exists or step is a file."""
    step = Path(step)
    if step.exists() and not step.is_dir():
        raise UsageError(f"slk init: {step} exists and is not a folder")
    there = [n for n in FILES if os.path.lexists(step / n)]  # a dangling link counts as there
    if there:
        raise UsageError(f"slk init: {step} already has {', '.join(there)}; nothing was written")
    name = " ".join(step.resolve().name.split())  # no line break can leave the comment it is written in
    credit = drafts.find_credit(step if step.is_dir() else step.resolve().parent)
    sentence = credit.sentence() + "." if credit.line else NO_CREDIT
    step.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    try:
        for fname, text in ((NAME, SLK_TOML.format(step=name)), ("README.md", README.format(step=name)),
                            ("handin-drafts.md", DRAFTS.format(credit=sentence))):
            p = step / fname
            with p.open("x", encoding="utf-8", newline="\n") as fh:
                written.append(p)
                fh.write(text)
    except OSError as e:  # all or nothing: remove what this run wrote, and say if any could not be removed
        left = []
        for p in written:
            try:
                p.unlink()
            except OSError:
                left.append(p.name)
        kept = f"; could not remove {', '.join(left)}" if left else "; nothing was kept"
        raise UsageError(f"slk init: could not write {e.filename or step} ({e.strerror or e}){kept}") from None
    return written


# `<N>` in a file name of the status list is a pattern to read, not a gap to fill.
_NOT_PLACEHOLDERS = {"<N>"}


def placeholders() -> dict[str, list[str]]:
    """The `<...>` gaps that init's templates leave to fill, by file: the first line of each (a gap may run over
    lines), whitespace collapsed."""
    out: dict[str, list[str]] = {}
    for fname, text in (("README.md", README), ("handin-drafts.md", DRAFTS + NO_CREDIT)):
        gaps = re.findall(r"<[^<>]+>?", text)
        out[fname] = sorted({" ".join(g.split("\n", 1)[0].split()) for g in gaps} - _NOT_PLACEHOLDERS)
    return out


def check_placeholders(step: Path) -> list[Finding]:
    """IN1: a gap from init's templates still in the step's README.md or handin-drafts.md (one warning per line)."""
    out: list[Finding] = []
    for fname, gaps in placeholders().items():
        try:
            text = (Path(step) / fname).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            flat = " ".join(line.split())
            hit = next((g for g in gaps if g in flat), None)
            if hit:
                short = hit if len(hit) <= 40 else hit[:37] + "..."
                out.append(Finding(WARNING, "IN1", f"a gap from `slk init` is still to fill: {short}", fname, n))
    return out
