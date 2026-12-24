# Synthesis Lab kit for VS Code

An editor view over [`slk`](https://github.com/mdb42/synth-lab-kit), the command line that checks a
[Synthesis Lab](https://synth-lab.com) step folder before a hand-in. The extension runs `slk` and shows what it
finds: errors and warnings in the Problems panel, a list of your step folders with their last result, and the active
step in the status bar. Every check is `slk`'s own; the extension adds none of its own.

It is not an official Synthesis Lab tool, and is not affiliated with or endorsed by Synthesis Lab.

## What it does not do

- **No network.** It opens no network connection; it runs `slk` (and `slk` runs `git`) on your machine.
- **No credentials.** It never asks for or stores a password, token or key, and needs none.
- **Never uploads, never submits.** Uploading stays with the platform's own upload link, run by you or your AI
  connector; submitting stays a decision a person makes after reading the texts.

## Requirements

- VS Code 1.90 or later, in a trusted workspace (the extension runs a Python interpreter on your files).
- Python 3.11 or later with the kit: either install it for that interpreter
  (`python -m pip install git+https://github.com/mdb42/synth-lab-kit`), or clone the kit and set
  `synthLab.kitPath` to the clone (no install needed).

## Install

The extension is not on the Marketplace, and there is no download: build the `.vsix` from a clone of the kit (below),
then:

    code --install-extension synth-lab-kit.vsix

or, in VS Code, **Extensions** view, `...` menu, **Install from VSIX...**. To build it (Node.js and npm needed):

    cd extension
    npm ci
    npx @vscode/vsce package --no-dependencies --out synth-lab-kit.vsix

## Getting started

1. Open the folder that holds your step folders (your contributions repository, say). The extension starts when the
   workspace contains an `slk.toml`; with none yet, run **Synthesis Lab: Start a new step folder** from the Command
   Palette (`Ctrl+Shift+P`) and give a name such as `ledger/MY-STEP`.
2. The **Synthesis Lab steps** view in the Explorer lists every step folder (a folder with its own `slk.toml`), each
   with its `slk.toml` and, when present, its `handin-drafts.md`. A folder whose `slk.toml` holds other step folders
   (the root of a contributions repository, with its `[credit]` table) is not listed as a step.
3. Click the check mark on a step (or run **Synthesis Lab: Check step**). Findings appear in the Problems panel on the
   file and line `slk` names. Findings without a file (such as SL0, the reminder that no scan can catch a value from
   which a sealed reading could be derived) and findings about a file that is not in the folder are shown on the
   step's `slk.toml`. The full text is in the **Synthesis Lab** output channel.
4. Before handing in: **Stage step** builds the clean upload folder (choose an empty folder, or let `slk` make a fresh
   temporary one) and offers to reveal or copy its path. Upload that folder with the upload command your Synthesis
   Lab connector gives you.
5. After the upload: **Verify upload** compares the platform's answer with your files. Pick the answer saved as a
   JSON file, or a `SHA256SUMS` list, or copy the answer and choose **Paste the answer from the clipboard** (it is
   passed to `slk verify -` on standard input; nothing is written).
6. **Check hand-in drafts** checks the aiUse credit sentence and the note's wording in `handin-drafts.md`, and
   **Show credit sentence** shows the sentence to copy.

## Commands

| Command | Runs |
|---|---|
| Synthesis Lab: Check step | `slk check STEP --json` |
| Synthesis Lab: Check hand-in drafts | `slk check --drafts FILE --json` |
| Synthesis Lab: Stage step | `slk stage STEP [--out DIR] --json` |
| Synthesis Lab: Verify upload against the step | `slk verify ANSWER STEP --json` (or `-` with the clipboard on standard input) |
| Synthesis Lab: Start a new step folder | `slk init NAME --json` |
| Synthesis Lab: Show credit sentence | `slk credit WHERE --json` |
| Synthesis Lab: Show output | opens the output channel |

The step is the one you clicked in the view, else the step of the active editor's file, else the only step in the
workspace, else you are asked to choose.

## Settings

| Setting | Default | What |
|---|---|---|
| `synthLab.pythonPath` | empty | The interpreter that runs `slk` (user settings only). Empty: the one selected in the Python extension, if installed (that choice can come from the workspace, so set this for a folder whose settings you have not read), else `python` (Windows) or `python3`, looked for on `PATH` only. |
| `synthLab.kitPath` | empty | A clone of synth-lab-kit (or its `src` folder; `~` allowed), used as the only `PYTHONPATH` (user settings only). Empty: `slk` must be installed. |
| `synthLab.runOnSave` | `false` | Check the step again when a file in it is saved; saving `handin-drafts.md` checks the drafts. |
| `synthLab.runOnSaveDelay` | `800` | Milliseconds after the last save before checking. |
| `synthLab.showNotes` | `true` | Show `slk`'s notes in the Problems panel as information. |

## How it reads `slk`

The extension runs `python -P -m slk COMMAND --json ...` and reads the one JSON object `slk` prints, as documented in
the kit's `docs/usage.md` under "Output for programs". What runs is chosen so a workspace cannot substitute its own
code: `-P` keeps the working folder off the import path; `PYTHONPATH`, `PYTHONHOME` and `PYTHONSTARTUP` from the
editor's environment are not passed on (the kit path, if set, is the only `PYTHONPATH`); the interpreter and kit
path are user settings, which a workspace's `.vscode/settings.json` cannot set; and a bare `python` is looked up on
`PATH`, never in the step folder. The extension runs only in a trusted workspace.

- Exit 0 or 1: a result; its findings become diagnostics (error, warning, information). The object must name the
  command that was run and hold a findings list, and its exit code, `ok` and counts must agree with its findings;
  otherwise it is shown as a failure, never as a clean result. A run that fails clears that step's earlier
  diagnostics.
- Exit 2: a usage problem (a missing file, an `slk.toml` that does not parse, a non-empty stage folder, `init`
  refusing to overwrite); its `error` text is shown, or standard error when there is no JSON.
- `schema_version` other than 1 is refused with a message saying whether the extension or the kit needs updating.
  Fields it does not know are ignored, as the contract allows.

## Licence

MIT; see [LICENSE](LICENSE). Written by Claude (Anthropic's AI model) in Claude Code for a Synthesis Lab contributor; see the
kit's README, "How it was made".
