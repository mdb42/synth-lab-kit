"""Hand-in drafts: the aiUse credit sentence and the note's voice.

A drafts file is Markdown with an "## aiUse" section and a "## note" section (an "aiModels:" line may come first).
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
"""

from __future__ import annotations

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
    out: list[Finding] = []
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
