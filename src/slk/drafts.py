"""Hand-in drafts: the aiUse credit sentence, the note's voice, and the hand-in fields' limits.

A drafts file is Markdown with an "## aiUse" section and a "## note" section, and a "## changed" section after a
change request. Before the first section, an "aiModels:" line holds the aiModels list as JSON (it may run over lines)
and a "submissionId:" line may hold the hand-in's submission id.
The credit sentence comes from the nearest slk.toml, walking up from the drafts file, that has a [credit] table:

    [credit]
    line = "I, A. Person (@handle), donated the hardware and the AI subscription; I did not write or verify the {subject}"
    subject = "physics"          # default for {subject}; a step's own slk.toml may set another
    names = ["A. Person", "@handle"]   # the contributor's name and handle: they may appear only in the credit sentence

Checks:
  CR1 error    the aiUse does not hold the credit sentence word for word
  CR2 error    the credit sentence is not the aiUse's last sentence
  CR3 warning  the contributor's name or handle appears elsewhere in the aiUse or note
  CR4 warning  the note uses "I" or "you" (outside `code`); name the roles instead
  CR0 note     no [credit] table found, so CR1-CR3 were not run

The hand-in's fields, as the platform states its limits (December 2026):
  HF1 error    aiUse is not 20-4000 characters
  HF2 error    note is over 4000 characters
  HF3 error    changed is over 2000 characters
  HF4 error    aiModels is not a JSON list of at most 8 entries, each {model, role, provider?, client?, independent?}
               with role one of wrote, ran, checked, wrote-text, other, and independent never true (unknown keys and
               independent off a checked entry: warnings)
  HF5 warning  a checked entry whose model looks like the family of a wrote or ran entry, without independent: false
  HF6 error    submissionId is not 1-100 characters of A-Z, a-z, 0-9, ".", "_", ":", "-"
House rules, as hints (notes; they never fail a check):
  HR2 note     a sentence of the note reads as a verdict on published work (house rule 2: a question for its authors)
  HR3 note     "resolved" in the note (house rule 3: only when exactly one reading fits every printed statement)
"""

from __future__ import annotations

import json
import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from slk.findings import ERROR, NOTE, WARNING, Finding, UsageError
from slk.manifest import NAME


@dataclass
class Credit:
    line: str = ""
    subject: str = "physics"
    names: list[str] = field(default_factory=list)
    path: Path | None = None

    def sentence(self, subject: str | None = None) -> str:
        return self.line.replace("{subject}", subject or self.subject).rstrip(". ")


def find_credit(start: Path) -> Credit:
    """Merge [credit] tables from start's folder up to the repository root: the nearest value of each key wins."""
    start = Path(start).resolve()
    d = start if start.is_dir() else start.parent
    c, seen = Credit(), set()
    for d in [d, *d.parents]:
        p = d / NAME
        if p.is_file():
            try:
                with p.open("rb") as fh:
                    t = tomllib.load(fh).get("credit", {})
            except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
                raise UsageError(f"{p} could not be read: {e}") from None
            if not isinstance(t, dict) or not isinstance(t.get("line", ""), str) or not isinstance(
                    t.get("subject", ""), str) or not (isinstance(t.get("names", []), list)
                                                       and all(isinstance(x, str) for x in t.get("names", []))):
                raise UsageError(f"{p}: [credit] needs line and subject as strings and names as a list of strings")
            for k in ("line", "subject", "names"):
                if k in t and k not in seen:
                    setattr(c, k, list(t[k]) if k == "names" else str(t[k]))
                    seen.add(k)
                    if k == "line":
                        c.path = p
        if os.path.lexists(d / ".git"):
            break
    return c


def sections(text: str) -> dict[str, tuple[int, str]]:
    """'## <name> ...' sections, the heading's first word lower-cased -> (first line number, body)."""
    out: dict[str, tuple[int, str]] = {}
    cur, start, buf = None, 0, []
    fence = ""
    for n, line in enumerate(text.splitlines(), 1):
        f = re.match(r"^\s*(```|~~~)", line)
        if f:  # a heading inside a fenced code block is code, not a section
            fence = "" if fence and f.group(1) == fence else (fence or f.group(1))
        m = None if fence or f else re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            if cur is not None:
                out[cur] = (start, "\n".join(buf))
            words = m.group(1).split()
            if not words:  # "##" and spaces only: not a heading of a section
                if cur is not None:
                    buf.append(line)
                continue
            cur, start, buf = words[0].lower(), n + 1, []  # '## aiUse (draft)' -> 'aiuse'
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out[cur] = (start, "\n".join(buf))
    return out


def _named(name: str, text: str) -> bool:
    """The name or handle as a whole word (any case): "Li" is not found in "linear"."""
    return re.search(r"(?<![\w@])" + re.escape(name) + r"(?![\w])", text, re.IGNORECASE) is not None


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


# "I" only before a verb, so a spin I, f(I), "I up to 5/2", python -I and I-GC step names pass.
_VERBS = ("am|was|did|do|have|had|think|thought|used|ran|wrote|checked|found|would|will|can|could|believe|note|"
          "chose|took|tried|read|asked|declared|ran|made|want|hope|should|must|also|then|'m|'ve|'d|'ll")
_FIRST = re.compile(r"(?<![-\w(])I(?:\s+(?:" + _VERBS + r")\b|'(?:m|ve|d|ll)\b)")
_SECOND = re.compile(r"\b(?:you|your|yours)\b", re.IGNORECASE)


def credit_spans(text: str, credit: Credit) -> dict[int, list[tuple[int, int]]]:
    """Where the credit sentence stands in the aiUse section, word for word (line breaks and runs of spaces between
    its words allowed; any short subject for {subject}): line number -> (start, end) spans of that line. The sentence
    names the contributor on purpose, so the personal-detail scan does not report hits inside it; the same name
    anywhere else is still reported."""
    if not credit.line.strip() or "aiuse" not in sections(text):
        return {}
    first, body = sections(text)["aiuse"]
    last = first + len(body.splitlines()) - 1
    parts = []
    for word in credit.line.strip().rstrip(". ").split():
        pieces = [re.escape(x) for x in word.split("{subject}")]
        parts.append(r"[^.\n]{1,80}?".join(pieces))
    pat = re.compile(r"\s+".join(parts) + r"(?=\s*\.|\s*$)", re.MULTILINE)
    starts = [0]
    for line in text.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    out: dict[int, list[tuple[int, int]]] = {}
    for m in pat.finditer(text):
        a, b = m.start(), m.end()
        for n in range(1, len(starts)):
            ls, le = starts[n - 1], starts[n]
            if le <= a or ls >= b:
                continue
            if not first <= n <= last:  # inside the aiUse section only
                break
            out.setdefault(n, []).append((max(a, ls) - ls, min(b, le) - ls))
    return out


def check_drafts(text: str, name: str, credit: Credit) -> list[Finding]:
    out: list[Finding] = check_fields(text, name)
    sec = sections(text)
    if "aiuse" not in sec:
        out.append(Finding(ERROR, "CR1", "no '## aiUse' section", name))
    if "note" not in sec:
        out.append(Finding(WARNING, "CR4", "no '## note' section", name))
    if not credit.line:
        out.append(Finding(NOTE, "CR0", "no [credit] table in any slk.toml up to the repository root: "
                                        "credit sentence not checked", name))
    if "aiuse" in sec and credit.line:
        ln, body = sec["aiuse"]
        flat = _norm(body)
        want = _norm(credit.sentence())
        # Any subject (no full stop in it) is accepted for {subject}, but the rest must be word for word. At the
        # end of the sentence the subject runs to the full stop; elsewhere, to the text that follows it.
        line = _norm(credit.line).rstrip(". ")
        # The configured sentence word for word first; else any short subject (up to six words, no full stop).
        m = re.search(re.escape(want.rstrip(". ")) + r"(?=\s*\.|\s*$)", flat)  # the whole sentence, not a prefix
        if m is None and "{subject}" in credit.line:
            subject = r"([^.\n]+)" if line.endswith("{subject}") else r"([^.\n]+?)"
            pat = re.escape(line).replace(re.escape("{subject}"), subject)
            m = re.search(pat, flat)
            if m and "{subject}" in credit.line and len(m.group(1).split()) > 6:
                m = None
        if not m:
            out.append(Finding(ERROR, "CR1", f"the credit sentence is missing or reworded; it must read: {want}.",
                               name, ln))
        else:
            if flat[m.end():].strip(" .") != "":
                out.append(Finding(ERROR, "CR2", "the credit sentence must be the aiUse's last sentence", name, ln))
            if m.lastindex and m.group(1) != credit.subject:
                out.append(Finding(NOTE, "CR1", f"credit subject is {m.group(1)!r} (default {credit.subject!r})",
                                   name, ln))
            flat = flat[:m.start()] + flat[m.end():]
        for nm in credit.names:
            if nm and _named(nm, flat):
                out.append(Finding(WARNING, "CR3", f"{nm!r} appears outside the credit sentence: the owner did "
                                                   "not choose, direct or check the work", name, ln))
    if "note" in sec:
        ln, body = sec["note"]
        for i, line in enumerate(body.splitlines()):
            plain = re.sub(r"`[^`]*`", "", line)
            if _FIRST.search(plain) or _SECOND.search(plain):
                out.append(Finding(WARNING, "CR4", "'I' or 'you' in the note: name the roles (the ledger owner, "
                                                   "the authors, the AI model)", name, ln + i))
            for nm in credit.names:
                if nm and _named(nm, plain):
                    out.append(Finding(WARNING, "CR3", f"{nm!r} in the note", name, ln + i))
    return out


# ---------------------------------------------------------------- the hand-in's fields and the house rules

AIUSE_MIN, AIUSE_MAX, NOTE_MAX, CHANGED_MAX, MODELS_MAX = 20, 4000, 4000, 2000, 8
ROLES = ("wrote", "ran", "checked", "wrote-text", "other")
MODEL_KEYS = {"model", "role", "provider", "client", "independent"}
SUBMISSION_ID = re.compile(r"[A-Za-z0-9._:-]{1,100}")
_VERDICT = re.compile(
    r"\b(?:authors?|paper|source|article|study|table|figure|equation|publication)\b[^.?!]{0,40}?"
    r"\b(?:is|are|was|were)\s+(?:wrong|incorrect|mistaken|erroneous|in\s+error)\b"
    r"|\b(?:error|mistake|typo|blunder)s?\s+(?:in|by|of)\s+(?:the\s+)?"
    r"(?:paper|source|authors?|article|study|table|figure|publication)\b", re.IGNORECASE)
_RESOLVED = re.compile(r"\bresolved\b", re.IGNORECASE)  # "unresolved" has no word boundary before "resolved"


def preamble(text: str) -> list[tuple[int, str]]:
    """The lines before the first '## ' heading, numbered from 1."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if re.match(r"^##\s+\S", line):
            break
        out.append((n, line))
    return out


def _field(text: str, key: str) -> tuple[int, str] | None:
    """A 'key:' line of the preamble: its line number and everything after the colon to the first section."""
    lines = preamble(text)
    for i, (n, line) in enumerate(lines):
        m = re.match(rf"^\s*{key}\s*:(.*)$", line)
        if m:
            return n, "\n".join([m.group(1)] + [x for _, x in lines[i + 1:]])
    return None


def _family(entry: dict) -> tuple[str, str]:
    """The kit's guess at a model's family: its provider, and the first word of the model name, lower-cased."""
    provider = entry.get("provider") if isinstance(entry.get("provider"), str) else ""
    words = re.findall(r"[a-z]+", str(entry.get("model", "")).lower())
    return provider.strip().lower(), words[0] if words else ""


def _same_family(a: dict, b: dict) -> bool:
    (pa, wa), (pb, wb) = _family(a), _family(b)
    return bool((pa and pa == pb) or (wa and wa == wb))


def check_models(text: str, name: str | None) -> list[Finding]:
    """HF4, HF5: the aiModels list."""
    got = _field(text, "aiModels")
    if got is None:
        return []
    ln, rest = got
    try:
        models, _ = json.JSONDecoder().raw_decode(rest.lstrip())
    except ValueError:
        return [Finding(ERROR, "HF4", "aiModels is not JSON the kit can read: write a list such as "
                                      '[{"model": "...", "role": "wrote"}]', name, ln)]
    if not isinstance(models, list):
        return [Finding(ERROR, "HF4", "aiModels must be a list of entries", name, ln)]
    out: list[Finding] = []
    if len(models) > MODELS_MAX:
        out.append(Finding(ERROR, "HF4", f"aiModels has {len(models)} entries; the platform takes at most "
                                         f"{MODELS_MAX}", name, ln))
    good = []
    for i, e in enumerate(models, 1):
        if not isinstance(e, dict):
            out.append(Finding(ERROR, "HF4", f"aiModels entry {i} must be an object with model and role, such as "
                                             '{"model": "...", "role": "wrote"}', name, ln))
            continue
        if not (isinstance(e.get("model"), str) and e["model"].strip()):
            out.append(Finding(ERROR, "HF4", f"aiModels entry {i} needs a model name", name, ln))
        if e.get("role") not in ROLES:
            out.append(Finding(ERROR, "HF4", f"aiModels entry {i}: role must be one of {', '.join(ROLES)}", name, ln))
        for k in ("provider", "client"):
            if k in e and not isinstance(e[k], str):
                out.append(Finding(ERROR, "HF4", f"aiModels entry {i}: {k} must be a string", name, ln))
        if "independent" in e:
            if e["independent"] is True:
                out.append(Finding(ERROR, "HF4", f"aiModels entry {i}: independent is never true; the platform "
                                                 "decides independence from the model families (leave it out, or "
                                                 "false)", name, ln))
            elif e["independent"] is not False:
                out.append(Finding(ERROR, "HF4", f"aiModels entry {i}: independent must be false (or left out)",
                                   name, ln))
            elif e.get("role") != "checked":
                out.append(Finding(WARNING, "HF4", f"aiModels entry {i}: independent belongs on a checked entry",
                                   name, ln))
        unknown = sorted(set(e) - MODEL_KEYS)
        if unknown:
            out.append(Finding(WARNING, "HF4", f"aiModels entry {i}: {', '.join(unknown)} is none of the fields "
                                               f"the platform names ({', '.join(sorted(MODEL_KEYS))})", name, ln))
        good.append((i, e))
    makers = [e for _, e in good if e.get("role") in ("wrote", "ran")]
    for i, e in good:
        if e.get("role") == "checked" and "independent" not in e and any(_same_family(e, x) for x in makers):
            out.append(Finding(WARNING, "HF5", f"aiModels entry {i} checks the work, and its model looks like the "
                                               "family of one that wrote or ran it: such a check is not independent, "
                                               "so set independent: false and say so in the aiUse (the platform "
                                               "decides families itself; this is the kit's guess)", name, ln))
    return out


def check_fields(text: str, name: str | None) -> list[Finding]:
    """HF1-HF6 and the house-rule hints HR2, HR3."""
    out: list[Finding] = []
    sec = sections(text)
    for key, label, lo, hi, rule in (("aiuse", "aiUse", AIUSE_MIN, AIUSE_MAX, "HF1"),
                                     ("note", "note", 0, NOTE_MAX, "HF2"),
                                     ("changed", "changed", 0, CHANGED_MAX, "HF3")):
        if key not in sec:
            continue
        ln, body = sec[key]
        size = len(body.strip())
        if size > hi or size < lo:
            limit = f"{lo}-{hi}" if lo else f"at most {hi}"
            out.append(Finding(ERROR, rule, f"{label} is {size} characters; the platform takes {limit}", name, ln))
    out += check_models(text, name)
    got = _field(text, "submissionId")
    if got is not None:
        ln, rest = got
        value = rest.split("\n", 1)[0].strip().strip("\"'`")
        if not SUBMISSION_ID.fullmatch(value):
            out.append(Finding(ERROR, "HF6", "submissionId must be 1-100 characters of A-Z, a-z, 0-9, '.', '_', ':' "
                                             "or '-'", name, ln))
    for key in ("note", "changed"):
        if key not in sec:
            continue
        ln, body = sec[key]
        verdict = resolved = False
        for i, line in enumerate(body.splitlines()):
            plain = re.sub(r"`[^`]*`", "", line)
            for sentence in re.split(r"(?<=[.!?])\s+", plain):
                if not verdict and _VERDICT.search(sentence) and not sentence.rstrip().endswith("?"):
                    verdict = True
                    out.append(Finding(NOTE, "HR2", "this reads as a verdict on published work; the house rules ask "
                                                    "for a question for its authors instead (\"Is this a typo?\")",
                                       name, ln + i))
            if not resolved and _RESOLVED.search(plain):
                resolved = True
                out.append(Finding(NOTE, "HR3", "\"resolved\" has one meaning in an audit: exactly one reading fits "
                                                "every printed statement; otherwise write unresolved and list the "
                                                "readings", name, ln + i))
    return out
