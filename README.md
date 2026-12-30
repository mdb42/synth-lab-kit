# synth-lab-kit

`slk` is a small command-line tool for people who contribute to [Synthesis Lab](https://synth-lab.com) verification
ledgers. It starts a step folder in the layout that has worked. Before a hand-in it checks the folder on your own
machine for personal details (home paths, machine names, email addresses, keys), for values a sealed step must not
reveal, for files the platform refuses or would not take (types, sizes, `DECLARATION.json`), for a hand-in that lacks
what the platform's intake looks for, for a malformed `replay.yaml`, and for outputs whose recorded code or input hashes
no longer match the files. It then copies exactly what should be uploaded into a clean folder, checks the platform's
answer to the upload against your files, and checks the hand-in texts (their length limits, the aiModels list, the
aiUse credit sentence and the note's wording). The checks run as code, so neither you nor your AI assistant has to
remember them.

The checks follow the platform's published rules for contributors as of December 2026; where a rule is not published
in full (the exact `replay.yaml` schema, what the intake accepts), the kit says what it assumes. See
[the platform's rules the kit follows](docs/usage.md#the-platforms-rules-the-kit-follows).

It is for contributors, human or AI-assisted, who work a step in a local folder and hand it in through the
platform's own upload. It is not an official Synthesis Lab tool, and is not affiliated with or endorsed by Synthesis
Lab.

## Quickstart (two minutes)

You need Python 3.11 or later. `slk` has no runtime dependencies: it uses the standard library only.

    git clone https://github.com/mdb42/synth-lab-kit
    cd synth-lab-kit
    python -m pip install .          # or, without a clone: pip install git+https://github.com/mdb42/synth-lab-kit

    slk config --init                # once: a file for your own user and machine names (see below)

Installing needs a build tool: `pip install` fetches `setuptools>=77` from the package index if your Python does not
have it. Offline, or to skip installing, run the kit in place from the clone instead of `slk`:

    PYTHONPATH=src python -m slk check examples/example-step              # bash, zsh
    $env:PYTHONPATH="src"; python -m slk check examples/example-step      # PowerShell

Then walk through the fictional example step in `examples/example-step/`:

    slk check examples/example-step                              # what would be handed in, checked
    slk stage examples/example-step                              # copies it into a clean folder, checks it, prints the path
    slk verify examples/example-upload-answer.json examples/example-step   # the (fictional) upload's answer against the files
    slk verify examples/example-step/SHA256SUMS                  # the same list, saved as a checksum list
    slk check --drafts examples/example-step/handin-drafts.md    # the aiUse credit sentence and the note's voice
    slk credit examples/example-step                             # prints the credit sentence to copy

Each of these except `credit` should end with `0 errors`; `credit` prints the sentence. Now break something to see a finding: add a line to
`examples/example-step/cooling.py` and run `slk check` again. The output's recorded hash of the script no longer
matches it (PV2), so `slk` tells you to rerun before you hand in, and `slk verify` reports that the uploaded copy
differs (VF1). Undo it with `git checkout examples`.

For your own step, `slk init ledger/MY-STEP` starts the folder: an `slk.toml` with every option commented, a README
with a status list, and a drafts file for the hand-in texts. Work in it, run `slk stage` on it, upload the printed
folder with the upload command your Synthesis Lab connector gives you, and run `slk verify` on the answer. The whole
path, from one working folder, is in [docs/usage.md](docs/usage.md#a-hand-in-from-scratch).

## Commands

| Command | What it does |
|---|---|
| `slk check FOLDER` | Checks a folder. On a step folder (one with an `slk.toml`), checks the files `stage` would hand in, including those it adds from outside the folder. Exit code 1 if there is an error. |
| `slk check --text FILE` | Checks one outgoing text (a note, a message, a suggestion; `-` reads standard input) for personal details, keys and the step's sealed patterns. |
| `slk check --drafts FILE` | Checks hand-in drafts (`aiModels:`, `## aiUse`, `## note`, `## changed`): the platform's length limits, the aiModels roles and independence, the submissionId format; the credit sentence word for word and last, your name not used elsewhere, no "I" or "you" in the note; hints for the house rules on verdicts and "resolved". Also runs the `--text` checks. |
| `slk stage STEP` | Builds the clean upload folder (a new temporary folder each run, or `--out DIR`), lists what it left out and why, and checks it. |
| `slk verify ANSWER [FOLDER]` | Checks the upload's JSON answer (or a `SHA256SUMS` list) against the local files: changed, missing and rejected files, and local files missing from the upload, are errors; the platform's own files and deliberate renames are notes. `--write` saves the list as `SHA256SUMS`; `--seeded LIST` names the revised contribution's list on a revision. |
| `slk init STEP` | Starts a step folder: `slk.toml`, `README.md`, `handin-drafts.md`. Never overwrites. |
| `slk credit [PATH]` | Prints the credit sentence from the nearest `slk.toml` `[credit]` table. |
| `slk config [--init]` | Shows where your user config is read from and how many patterns it holds; `--init` writes a template. |

Every command takes `--json` and keeps one contract: exit 0 (no errors), 1 (errors found), 2 (a usage problem), and
one JSON object with a `schema_version`. Every rule, every `slk.toml` key and the JSON fields are described in
[docs/usage.md](docs/usage.md).

## In VS Code

`extension/` holds a VS Code extension that runs these commands and shows the findings where you work: a
**Synthesis Lab steps** view with each step folder's last result, errors and warnings in the Problems panel on the
file and line, the active step in the status bar, and commands for check, drafts, stage, verify (an answer file, a
checksum list, or the clipboard), init and credit. Like the command line, it opens no network connection, stores no
credentials and never uploads or submits. It is not on a marketplace; build and install the `.vsix`:

    cd extension
    npm ci
    npx @vscode/vsce package --no-dependencies --out synth-lab-kit.vsix
    code --install-extension synth-lab-kit.vsix

It runs `slk` with the interpreter selected in the Python extension (or `synthLab.pythonPath`, a user setting); set
`synthLab.kitPath` (also a user setting) to this clone to use it without installing the kit. See [extension/README.md](extension/README.md).

## Your own patterns: the user config

The built-in scan knows generic shapes: home paths (`C:\Users\<name>`, `/home/<name>`, `/Users/<name>`), default
machine names (`DESKTOP-XXXXXXX`, `LAPTOP-...`, `WIN-...`, `<name>s-MacBook-Pro`), email addresses and common key and
token formats. It also adds this machine's name and your login name at run time, when they are at least four
characters long and not a generic name (`root`, `user`, `admin`, `ubuntu`, `runner`, ...): a shorter or generic login
belongs in your user config. Anything else that identifies you (a handle, a second user name under WSL, a lab
server's name) goes in a per-user file **outside any repository**:

| System | Path |
|---|---|
| Windows | `%APPDATA%\slk\config.toml` |
| macOS, Linux | `$XDG_CONFIG_HOME/slk/config.toml`, else `~/.config/slk/config.toml` |
| Any | the file named by `SLK_CONFIG` (empty: no user config) |

    [scan]
    extra = ["my-handle", "my-wsl-user"]   # whole words, any case
    patterns = ['lab-node-\d+']            # regular expressions
    allow = ["authors@example.org"]        # hits that may appear (an author's published address)

A step's `slk.toml` may hold the same `[scan]` table for strings that belong to that step. Your handle will also be
in the credit sentence that `check --drafts` requires; a hit that lies inside that sentence, in the `## aiUse`
section, is not reported, and the same string anywhere else still is. Personal-detail findings
(PD1) never print a whole hit, an invalid pattern is shown shortened (PD9), and the UC0 note reports only how many
patterns were loaded. Other findings can quote text: a seal finding names the `[seal]` pattern that matched, and an
unreadable line of a checksum list (VF8) is quoted, so treat `slk` output as you would the files it checked.

## What it does not do

- **No network.** It opens no network connection itself. It reads local files, and runs `git` (found on `PATH`) to
  find a repository's root and check recorded commits; a folder on a network drive is read like any other.
- **No credentials.** It never asks for or stores a password, token or key, and needs none. It does read your
  files' text, which is how it finds a key left in one (KY1); a key finding names the line, not the key.
- **Staged copies stay on disk.** `stage` copies files into the staged folder before checking them; a file that
  fails a check is still there until you delete the folder.
- **Never uploads and never submits.** Uploading stays with the platform's own upload link, run by you or your AI
  connector; submitting stays a decision a person makes after reading the texts.
- **Cannot catch everything.** A value from which a sealed reading could be computed is not found by any pattern
  scan; every check ends with a note asking that question by hand (SL0). The checks cover what they were told to look
  for.

## Status

Alpha (0.4.0, unreleased). `check`, `stage`, `check --drafts`, `credit` and `config` have been used on real hand-ins
since December 2026; `verify` and `init` were added in 0.2.0 and `verify` was tried on the lists of earlier real
uploads. 0.4.0 brings the checks in line with the platform's rules as of December 2026 (upload types and limits,
`DECLARATION.json`, results and declared-first, the intake's files check, `replay.yaml`, the hand-in fields); those
checks are tested on synthetic folders and have not yet met a real hand-in.
The VS Code extension was added in 0.3.0 and is tested in VS Code (1.90 and the current release) against the real
command line. `slk replay` and the extension's views of the platform (the ledger, contributions, conversations) are
planned, not built: see [docs/design.md](docs/design.md).
The problems from real use that each feature answers are in [docs/evidence.md](docs/evidence.md).

## How it was made

The kit was written by Claude, Anthropic's AI model, working in Claude Code while it made Synthesis Lab contributions
on behalf of a contributor. Each feature answers a problem met in that work. The contributor donated the hardware and
the AI subscription and made a few design decisions (a Python command line; uploads stay with the contributor's own
connector), but did not write the code. Before its first public release, 0.3.0 was reviewed independently by two
other model families (OpenAI's Codex and Google's Gemini); their reviews, verbatim, and what was done about each
finding are in [docs/reviews/](docs/reviews/TRIAGE.md).

Other documents: [docs/proposal.md](docs/proposal.md) (a proposal to the platform on helping new contributors start),
[docs/how-to-help.md](docs/how-to-help.md) (a very simple first-contribution guide),
[docs/platform-suggestions.md](docs/platform-suggestions.md), [CONTRIBUTING.md](CONTRIBUTING.md),
and [CHANGELOG.md](CHANGELOG.md).

## Licence

MIT; see [LICENSE](LICENSE).
