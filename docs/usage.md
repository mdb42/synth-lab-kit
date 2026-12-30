# Using slk

Python 3.11 or later. At run time `slk` needs nothing but the standard library. Install with
`python -m pip install .` from a clone (or `pip install git+https://github.com/mdb42/synth-lab-kit`); building the
package fetches `setuptools>=77` from the package index if it is not there. Offline, run the kit in place from the
clone: `PYTHONPATH=src python -m slk ...` in bash or zsh, `$env:PYTHONPATH="src"; python -m slk ...` in PowerShell.
Tests: `python -m unittest` from the repository root.

## A hand-in from scratch

Every command below runs from one folder: your contributions folder (`my-contributions`, a git repository), with
the step at `toy-ledger/STEP-1`. The staged copy and the upload's answer go beside it, outside.

    cd my-contributions
    # once: your [credit] table in my-contributions/slk.toml (keys under "slk.toml" below)
    slk init toy-ledger/STEP-1            # slk.toml, README.md (status list), handin-drafts.md

With the `[credit]` table in place first, `init` writes the credit sentence into the drafts; `slk credit
toy-ledger/STEP-1` prints it. Before any result, and before uploading anything but code and configuration:

1. Save the step's plan as `toy-ledger/STEP-1/step-plan-snapshot-v1.txt` (the plan snapshot).
2. Set `[lock]` and `[provenance]` in `toy-ledger/STEP-1/slk.toml`.
3. Declare the choices: through your connector (the declare-choices tool), and in the script's docstring. The
   platform records the hand-in as declared first only if the declaration came before the first upload of any
   results file, and by its definition that is any file that is not code or configuration: the README and
   transcribed inputs count (DC0 lists them).
4. Optionally, write a `replay.yaml` at the top of the hand-in (`python` 3.9-3.13, `requirements` pinned as
   `name==version`, `run` as one line, `inputs`, `outputs` as one `.json` file of decimal strings; `gpu` and
   `timeout_seconds` optional) so the platform can replay the run; `check` reads it (RP0-RP4).
5. Commit the script and its inputs, then run it once:

       git add toy-ledger/STEP-1
       git commit -m "STEP-1: choices declared before the first run"
       python toy-ledger/STEP-1/run.py

Then check, stage, upload and verify:

    slk check toy-ledger/STEP-1                          # fix every ERROR; fill the README's and drafts' gaps (IN1)
    slk stage toy-ledger/STEP-1 --out ../staged/STEP-1   # the clean folder to upload (new or empty)
    # Upload ../staged/STEP-1 with your connector's upload command (requestContributionUpload),
    # and save its JSON answer, as it came, as ../answers/STEP-1.json.
    slk verify ../answers/STEP-1.json toy-ledger/STEP-1 --write=toy-ledger/STEP-1/SHA256SUMS
    slk check --drafts toy-ledger/STEP-1/handin-drafts.md   # aiUse, aiModels, note: limits and credit

`verify` must end with `0 errors` and "the upload matches the local files"; `--write` keeps the platform's list in
the step folder (`init`'s `slk.toml` leaves it out of a later hand-in). A person reads the drafts, and then the
contribution is submitted. Any other outgoing text (a message, a suggestion) can be checked with
`slk check --text message.md`.

`examples/example-step/` is a complete, fictional step folder to try each command on, and
`examples/example-upload-answer.json` is its upload's answer. Keep a real answer outside the step folder (or pipe it:
`... | slk verify - toy-ledger/STEP-1 --write=toy-ledger/STEP-1/SHA256SUMS`), so a later `stage` does not pick it
up; checksum lists (`SHA256SUMS`, `*-SHA256SUMS`) are never counted as local files by `verify`. Exit codes and
`--json` are described under [Output for programs](#output-for-programs).

## In VS Code

The extension in `extension/` runs these commands for you and shows their findings in the Problems panel: a
**Synthesis Lab steps** view in the Explorer with every step folder and its last result, a status bar item for the
active step, and commands to check a step or its drafts, stage, verify (an answer file, a checksum list, or the
clipboard), start a step and show the credit sentence. Run on save is off by default (`synthLab.runOnSave`). It needs
the kit for its Python interpreter, installed or named by `synthLab.kitPath`. Install the `.vsix` with
`code --install-extension synth-lab-kit.vsix`; build it with
`npx @vscode/vsce package --no-dependencies --out synth-lab-kit.vsix` in `extension/`. Details: [extension/README.md](../extension/README.md).

## Step folders and staged folders

- **A step folder** (one with its own `slk.toml`; a staged folder never has one) is checked under `stage`'s rules:
  only the files `stage` would hand in are checked, and what it would leave out is counted in a CK1 note, not reported
  file by file. Every file of the folder is in one of the two counts, except `slk.toml`, which is never
  handed in and not counted (a never-hand-in folder, such as `.venv`, counts once). Upload only a staged folder; to see exactly what goes in, run `stage`.
- **Any other folder** is checked as it is, file by file, except that never-hand-in folders are reported once (EX1)
  and not entered. A staged folder is such a folder: it has no `slk.toml`, so its step's rules (the lock rule, the
  seal, the outputs) apply only when you name the step's manifest: `slk check STAGED --manifest STEP/slk.toml`.
  `stage` already checks its folder that way.
- **The walk** (both commands) goes through the folder once, top-down, and never enters `.git`, `.venv`, `venv`,
  `.hg`, `.svn`, `node_modules`, `.vscode-test`, tool caches and build leftovers (`__pycache__`, `.pytest_cache`,
  `.mypy_cache`, `.ruff_cache`, `.tox`, `.nox`, `.hypothesis`, `.eggs`, `*.egg-info`, `.direnv`, `.ipynb_checkpoints`), or any folder holding `pyvenv.cfg` or `conda-meta` (a virtualenv or conda environment,
  whatever its name). Links are never followed: `stage` leaves them out and `check` warns (EX2); so are entries that
  cannot be read, such as a WSL virtualenv's Linux symlinks seen from Windows.
- **What `stage` hands in:** the `include` globs (default: every file), minus the built-in exclusions, the `exclude`
  globs, refused file types, `slk.toml` itself and a top-level `DECLARATION.json` (the platform writes its own when
  the choices are declared, and says not to upload one), plus the `extra` files. If the lock file is required and not
  selected, it is looked for in the step folder's parents up to the repository root and added (ST2); outside a
  repository, never in the home folder or a drive's root. Every upload name must stay inside the staged folder
  (ST3), and no file is copied over another. An `extra`'s `from` must stay inside the repository (outside one,
  inside the step's parent folder), reached without links (ST1, ST3). Files that `include` does not match, and any other step's `slk.toml` in
  a subfolder, are listed as left out. Files over 2 MiB are not copied (SZ1); files over 2,000,000 bytes are copied
  with a warning (SZ4). Without `--out`, each run makes a new
  folder of its own under the temporary directory (`slk-stage-<step>-<random>`); nothing that exists is deleted, so
  remove old staged folders yourself. `--out` must be outside the step folder.
- **Which manifest** (always named in an MF0 note): `--manifest FILE` if given; for a folder, its own `slk.toml`; for
  `--text` and `--drafts`, the nearest `slk.toml` from the text's folder upward (from the current folder for
  `--text -`), stopping at the repository root (the first folder holding `.git`).
- **Which files are outputs** (the provenance pass): those matching a `[provenance] outputs` pattern, matched against
  the file's name and its path relative to the folder, at any depth. When `outputs` is not set, a `.json` with no
  hash, environment or provenance block is taken for an input and skipped; once it is set, every match is an output
  and must hold the required keys (PV4 otherwise).

## slk verify

`slk verify ANSWER [FOLDER]` compares an upload with the local files. ANSWER is the upload's JSON answer, read whole,
or a checksum list (`<sha256>  <path>` or `<sha256> *<path>` lines, as `sha256sum` writes them); `-` reads standard
input. FOLDER defaults to the answer's folder.

An upload's JSON answer looks like this (shortened from `examples/example-upload-answer.json`, which answers the
upload of `examples/example-step`; the ledger, step, handle and commit are fictional; the sizes are the example's):

    {
      "kind": "contribution",
      "uploaded": [
        {"filename": "README.md", "ok": true, "path": "contributions/example-cooling-ledger/EX-COOLING/1-a-example/README.md",
         "bytes": 1234, "sha256": "5a45...", "commit": "0123...", "change": "created"},
        ...
      ],
      "rejected": [],
      "manifest": {
        "count": 6, "bytes": 5678,
        "files": [
          {"path": "DECLARATION.json", "size": 1180, "sha256": "2495...", "commit": "0123..."},
          {"path": "README.md", "size": 1234, "sha256": "5a45...", "commit": "0123..."},
          ...
        ],
        "sha256sums": "2495...  DECLARATION.json\n5a45...  README.md\n...",
        "check": "..."
      },
      "next": "..."
    }

`verify` reads three fields: `manifest.files` (each file's `path` and `sha256`; also `files` at the top level),
`rejected` (the files the platform refused: names, objects with a `path` and a `reason`, or a count) and `uploaded`
(a count or a list; reported, not compared). Other fields, such as `kind` and `next`, are not read; their values in
the example are only illustrations. The platform adds its own `DECLARATION.json` to the list, so a good upload of
five files lists six. Save the answer as it came, outside the step folder, and try it on the example:

    slk verify examples/example-upload-answer.json examples/example-step

- **Which local files:** in a step folder (one with `slk.toml`), what `stage` would upload, including the lock file
  from a parent folder and `extra` files under their upload names; in any other folder (a staged folder), every file.
  Checksum lists and the answer itself are never local files.
- **The folder prefix is removed** (VF9). In the platform's answer, `manifest.files` paths are already relative to
  the contribution's folder (`README.md`); the full path, such as
  `contributions/<ledger>/<STEP>/<n>-<handle>/README.md`, appears only under `uploaded`. A list whose paths do carry a
  folder prefix (one copied from elsewhere, or a `SHA256SUMS` written with full paths) has it removed: `verify`
  removes the folders that every listed path starts with, one at a time from the left, until the paths part ways or
  the next folder is one the local folder also has. So that path is compared as `README.md`; if every file sat under
  `out/` and the local folder has `out/`, the paths would be compared as `out/...`.
- **The platform's own files** (`DECLARATION.json`, and `[verify] server_written`) are notes (VF4).
- **Renames:** a file the platform refuses by type can go up as a byte-identical `.txt` copy; `X.txt` with the hash of
  the local `X` is a note (VF5) without configuration. Other renames go in `[verify] renamed`, as
  `{ "uploaded name" = "local name" }`, and are compared by hash. Uploaded files with no local copy on purpose (a
  redacted copy made only in the staged folder) go in `[verify] absent` and are not compared.
- **The step's own `slk.toml`** is left out by `stage`, since it can hold a sealed step's `[seal]` patterns and `[scan]`
  strings. If you upload it on purpose (as the step's record of its provenance keys and exclusions), `verify` notes it
  (VF10) and counts it as matching; if it holds a sealed `[seal]` table or `[scan]` strings, it warns (VF11). Any other
  file of the step folder that `stage` leaves out but the upload holds is a warning (VF16).
- **A revision** starts from the files of the contribution it revises: the platform copies them onto the new branch,
  so the answer lists them beside the files just uploaded, and with no local copy each would be an error (VF2). Name
  that contribution's checksum list (its `SHA256SUMS`) or saved upload answer with `--seeded LIST` (more than once if
  needed) or `[verify] seeded` (paths relative to `slk.toml`): a file the list holds with the same path and hash is a
  note (VF17) and counts toward a complete upload; with another hash it stays an error. Without a list, when the
  files not found locally were committed before this upload (the answer gives each file's commit), a note says so and
  suggests `--seeded` (VF18).

      slk verify upload-answer.json revision-1 --seeded SHA256SUMS

- **An incomplete upload is an error** (VF6). A local file that would be handed in (in a step folder, what `stage`
  would upload; in any other folder, every file) but is not in the upload makes `verify` exit 1. Upload it too, or
  leave it out of the hand-in (`[stage] exclude`) and stage again.
- `--write [FILE]` writes the list as the platform gave it, normalized (sorted, prefix removed, `<hash>  <path>`, LF),
  by default to `SHA256SUMS` beside the answer. It takes the next word as FILE, so write `--write=FILE` or put it
  last; a folder where the answer or FILE belongs stops with exit 2 before anything is written.
- **`--write` writes even when `verify` finds errors.** The list is the platform's record of what it holds, and it is
  worth keeping either way; it does not say that the local files match. When there are errors, the text output ends
  with a line saying the list was written all the same, and the JSON has `"written_with_errors": true`. Fix the
  errors (upload again if needed) and verify again; a later `--write` replaces the file.

## slk init

`slk init STEP` creates STEP (or uses it, if it is a folder without these files) and writes `slk.toml` (every table,
commented, with `handin-drafts.md` and checksum lists excluded from the hand-in), `README.md` (title, status list,
files table, replay, reviews, AI use) and `handin-drafts.md` (`aiModels:`, `## aiUse` ending in the credit sentence of
the nearest `[credit]` table, `## note`, and a line on the fields' limits). If any of the three exists it writes
nothing and exits 2.

The README and the drafts hold `<...>` gaps to fill, such as `<one-line title>`. While any is left, `slk check` on
the step warns (IN1), with the file and line. A declared output that does not exist yet (`[provenance] outputs`
matching no file) is a warning too (PV8), so "ready to hand in" is not said of a step that has not run.

The templates use a few terms of the contribution process:

- **Plan snapshot** (`step-plan-snapshot-v<N>.txt`): a copy of the step's plan as you read it on the ledger, saved
  in the step folder before the work starts. `<N>` is the plan's version. If the plan changes while you work, save
  the new version beside the old one; the note says which version the work follows.
- **Choices declared before the first run:** the method, the inputs and what counts as a pass are fixed before any
  result is seen. The platform records them through its connector (the declare-choices tool,
  `declareContributionChoices`); the kit's layout also writes them in the script's docstring, so the step folder keeps
  the same record beside the code.
- **Script committed before its first run:** proof that the choices came first. In a git repository, commit the
  script (and its inputs) before running it. Without git, record the script's SHA-256 and the time before the run.
  Either way, have the output record the script's hash (`code_sha256`): the provenance pass then checks that the
  script handed in is the one that ran (PV1, PV2).
- **Planted errors:** some steps say in their plan that they hold planted errors, deliberate mistakes put in to test
  the checking. If the plan says so, the note lists each one found and where; if it does not, leave the item out.
- **`[credit]`:** `slk.toml` from `init` holds a commented example of the table. The sentence must be true of you;
  the kit checks only that the drafts hold it word for word.

## The scan's patterns

Three sources, all applied to every text file and every outgoing text:

1. **Built in:** home paths (Windows, also JSON-escaped; Linux; macOS; WSL's `/mnt/c/Users`), default machine names
   (`DESKTOP-`, `LAPTOP-`, `WIN-`, macOS's `<name>s-MacBook-Pro`), email addresses, key and token shapes (private key
   blocks, cloud and code-host tokens, JWTs, signed URLs, bearer tokens, `password = ...`), and, found at run time,
   this machine's name and your login name.
2. **The user config**, outside every repository: `%APPDATA%\slk\config.toml` on Windows,
   `$XDG_CONFIG_HOME/slk/config.toml` or `~/.config/slk/config.toml` elsewhere, or the file named by `SLK_CONFIG`
   (set but empty: none). `slk config` shows the path; `slk config --init` writes a template. Put your own handles,
   other user names (a WSL login, say) and machine names here, never in a shared `slk.toml`.
3. **The step's `slk.toml`**, its `[scan]` table: strings and patterns that belong to that step.

Both tables have the same keys: `extra` (strings, matched as whole words in any case), `patterns` (regular
expressions, any case) and `allow` (a hit is not reported when it lies inside an occurrence of an allowed string on that line, or holds one).
`[personal]` is read as an older name for `[scan]`. Hits are shown shortened; the line number finds them.

`check --drafts` does not report a personal-detail hit that lies inside the credit sentence it requires (the
`[credit]` line, word for word, in the `## aiUse` section, also when it is broken over lines). That sentence names you
on purpose, so a handle in your user config does not make it an error. The same string anywhere else in the drafts,
the note included, is still an error (PD1), and a reworded sentence is not exempt.

## slk.toml

Every key is optional, and a value of the wrong type (a string where a list belongs, `"false"` for `false`) stops
with exit 2. `slk init` writes them all, commented. Every key, with its type and default:

| Table | Key | Type | Default | What |
|---|---|---|---|---|
| `[stage]` | `include` | list of globs | every file | Files to hand in, relative to the step folder (`dir/**` for a folder). |
| | `exclude` | list of globs | none | Files to leave out, added to the built-in exclusions. |
| | `extra` | list of `{ from, as }` | none | Files from outside the step folder: `from` relative to the step, staying inside the repository; `as` the upload name (default: `from`'s file name). |
| `[lock]` | `file` | string | `requirements-lock.txt` | The lock file; looked for in the step folder, then its parents up to the repository root. |
| | `required` | true or false | `true` | Whether the lock file must be handed in. |
| | `reason` | string | none | Why there is no lock file; needed when `required = false`. |
| `[seal]` | `forbidden_keys` | list of strings | none | JSON keys that must not appear, at any depth, in `.json` files. |
| | `forbidden_patterns` | list of regular expressions | none | Patterns that must not match, in every text file. |
| | `state` | `"sealed"` or `"opened"` | `"sealed"` | `"opened"`: the record stays, the seal scan stops. |
| | `opened` | string (a date) | none | When the seal was opened; shown in SL0. |
| | `allow` | list of `{ file, match, reason }` | none | Known hits let through, with a reason (below). |
| `[scan]` | `extra` | list of strings | none | More strings that must not appear (whole words, any case). |
| | `patterns` | list of regular expressions | none | More patterns that must not match. |
| | `allow` | list of strings | none | A hit inside (or holding) one of these is not reported. |
| `[provenance]` | `outputs` | list of globs | `["*.json"]` | Which files are outputs, matched against the name and the path. Once set, every match must hold the required keys, and a pattern that matches no file warns (PV8). |
| | `required` | list of keys | `["code_sha256", "environment"]` | Keys each output must hold: a plain key anywhere; a dotted key such as `provenance.script_sha256` at that path from the top level. |
| `[verify]` | `renamed` | table of strings | none | `{ "uploaded name" = "local name" }`, compared by hash. |
| | `absent` | list of names or globs | none | Uploaded files with no local copy on purpose; not compared. |
| | `server_written` | list of names or globs | none | More files the platform writes itself (`DECLARATION.json` always is). |
| | `seeded` | list of paths | none | A revision: the checksum lists (or saved upload answers) of the contribution it revises, relative to `slk.toml`; a listed file with no local copy and the same path and hash there is carried over (VF17). |
| `[credit]` | `line` | string | none | The credit sentence, with an optional `{subject}`. |
| | `subject` | string | `"physics"` | What `{subject}` becomes. |
| | `names` | list of strings | none | Your name and handle: they may appear only in the credit sentence (CR3). |

`[personal]` is read as an older name for `[scan]`.

**`[seal] allow`** lets one known hit through, with a reason, when a seal pattern also matches something unrelated (a
bond length that shares digits with the sealed value, say):

    [seal]
    forbidden_patterns = ['2\.4\d']
    allow = [{ file = "README.md", match = "bond length 2.45", reason = "a geometry from Table 1, not the reading" }]

A pattern hit that lies inside an occurrence of `match` on a line of `file` (a path relative to the folder, or a
glob) is reported as a note with the reason (SL2) instead of an error. Each hit needs its own cover: another value on
the same line that `match` does not contain is still an error (SL1). An entry without `file`, `match` or `reason` is an error and is not
applied (SL8); an entry that matched nothing in a folder check is a warning (SL7). Forbidden keys have no allowance.

Patterns in `[seal]` and `[scan]` are Python regular expressions and run without a time limit: a pattern that
backtracks badly (nested repeats such as `(a+)+`) can make a check on a long line very slow. Keep them simple.

`[credit]` is merged from every `slk.toml` from the drafts' folder up to the repository root, the nearest value of
each key winning, so the line can sit at the root of a contributions repository and a step can change only `subject`.

## The platform's rules the kit follows

As the platform stated them to contributors in December 2026 (its connector's descriptions of the upload, the
declaration, the hand-in and the leases). What the kit checks, and what it cannot know:

| Rule | The kit |
|---|---|
| An upload takes UTF-8 text, code, JSON, CSV, YAML, Markdown and notebooks; archives, programs and files holding a key or password are refused. | TY1 (refused kinds, binaries, not UTF-8), TY2 (another kind of text: the platform's list of extensions is not published), KY1. |
| At most 2 MB a file, 20 MB in all, 60 files per request (more go in later requests while the link works, 60 minutes). | SZ1-SZ4. Which megabyte is meant is not stated. |
| Do not upload `DECLARATION.json`: the platform writes it when the choices are declared. | `stage` leaves it out; DC1. |
| Choices are declared before any result; the hand-in counts as declared first when the declaration came before the first upload of any results file (anything not code or configuration, or under an output, results or out folder). Declared names can only be added to, never rewritten. | DC0 lists the results files. Whether the choices were declared, and when, only the platform knows. |
| The intake checks the AI-use statement, the declared choices, that "code, environment, outputs and a log are all present", every file's SHA-256, and a well-formed `replay.yaml` when there is one. A failing check says what to fix, up to 3 re-checks. | FL1 (the kit's reading of the files check), RP0-RP4, and `verify` for the hashes. The intake's own criteria are not published. |
| A hand-in with code is replayed when it carries a `replay.yaml` at the top of the hand-in folder (`python` 3.9-3.13; `requirements`, every package pinned as `name==version`; `run`, one command on one line that makes the whole run and writes the outputs; `inputs`, the files it reads, never the outputs file; `outputs`, a `.json` file holding each value the step's checks read as a decimal string; optional `gpu` and `timeout_seconds`, 30 s to 4 h, default 600), in a fresh sandbox: only the declared run command, no network, no secrets, an empty environment, CPU and memory limits, the inputs read-only and without the contributor's outputs. The outputs are compared with the declared checks on the server, exactly, reading only decimal strings; level 2 plants the platform's own errors in the inputs, each of which must fail. | RP0-RP4 check the manifest's form, each value's form and the files it names. The kit does not replay, and does not check that the outputs hold the step's values: the sandbox's limits and the server's checkers are not published. |
| aiUse 20-4000 characters, saying which app and which model did what; note up to 4000; changed up to 2000; aiModels at most 8 entries with a role (`wrote`, `ran`, `checked`, `wrote-text`, `other`), `independent` false on a checked entry that is not independent and never true; a check counts as independent only when its model family differs from every `wrote` and `ran` entry; submissionId 1-100 characters of `[A-Za-z0-9._:-]`. | HF1-HF6 in `check --drafts`. HF5 guesses families from the provider or the model name's first word. |
| The model family a lease named is checked against aiModels at hand-in; if they differ, the slot is released and the work can still be accepted as an alternative route. | Not checked: the kit does not know the lease. |
| Leases (v19 ledgers): a platform lease of 30 minutes or an external one of 4 hours, renewed with a progress text (20-600 characters, never the last one repeated, at most every 10 minutes) or a scheduler receipt; 72 hours at most per lease and per person per step in any 7 days; after 2 missed renewals the slot is offered again. At most 3 open contributions per account; v18 ledgers have 14-day claims without renewal. | Not checked: leases live on the platform. |
| House rules: declare first; a finding in published work is a question for its authors, never a verdict; in an audit "resolved" means exactly one reading fits every printed statement; a typed-in input carries its page and table or figure, and a publisher's PDF is never uploaded or quoted beyond short quotations; each AI model and what it did is named honestly, and a check by the same model is not independent; a fresh, short session per step. | DC0; HR2 and HR3 (notes, by pattern); TY1 for PDFs; HF4 and HF5. The rest is for a person (and SL0 reminds of the seal). |

## Rules

| Rule | Level | What |
|---|---|---|
| PD1 | error | A personal detail: a built-in pattern, a string or pattern from the user config or `[scan]`. |
| PD9 | error | The user config cannot be read, or a `[scan]` pattern is not a valid regular expression. |
| UC0 | note | Which user config was used, with counts only. |
| KY1 | error | Something that looks like a key, token or password. |
| SL1 | error | A forbidden output kind of a sealed step (`[seal]` key or pattern). |
| SL9 | error | A `[seal]` pattern is not a valid regular expression. |
| SL2 | note | A seal pattern hit allowed by `[seal] allow`, with its reason. |
| SL7 | warning | A `[seal] allow` entry matched no hit (folder checks only). |
| SL8 | error | `[seal] state` is not `sealed` or `opened`, or an `allow` entry lacks `file`, `match` or `reason`. |
| SL0 | note | Always: no scan can catch a value from which a sealed reading could be derived; ask by hand. Or: the seal was opened, and the scan did not run. |
| EX0 | error | The folder is empty. |
| EX1 | error | Caches, editor and OS files; a virtualenv, `.git` or cache folder is reported once and not entered. |
| EX2 | warning | A link (never followed) or an entry that cannot be read: not checked (also on a step folder). |
| CK1 | note | `check` on a step folder: how many files `stage` would hand in from the folder (those were checked), how many it would add (the lock file from a parent folder, `extra` files) and leave out. The step's own `slk.toml` is in neither count: it is never handed in. A checksum list (`SHA256SUMS`) is counted as left out once it exists, so the counts change after `verify --write`. |
| MF0 | note | Which `slk.toml` was used, or that none was found. |
| TY1 | error | A file the platform refuses: archives and programs (its words), PDFs and other binaries, text that is not UTF-8. |
| TY2 | warning | UTF-8 text whose extension is none of the kinds the platform names (text, code, JSON, CSV, YAML, Markdown, notebooks), such as `.dat`: it may be refused by type. If it is, upload a byte-identical `.txt` copy (VF5). The platform's list of extensions is not published; the kit's reading is `ACCEPTED_EXT` in `src/slk/checks.py`. A file with no extension is taken for text. |
| SZ1, SZ2, SZ3 | error, error, warning | Over 2 MiB (2,097,152 bytes) a file, 20 MiB in all, more than 60 files (one upload request takes at most 60; send the rest in another request while the link works). |
| SZ4 | warning | Over 2,000,000 bytes a file (or 20,000,000 in all) but within 2 MiB (20 MiB). The platform says "2 MB a file and 20 MB in all" without saying which megabyte: over the binary reading is refused either way (SZ1, SZ2); between the two readings it may be. |
| LK1 / LK0 / LK2 | error / note / error | The lock file is missing / left out on purpose, with the reason / left out without a reason. On a folder without `slk.toml` (a staged folder), LK1 says to give `--manifest STEP/slk.toml`, since the lock rule is the step's. |
| ST1 / ST2 | error / note | An `extra` file was not found, or is a link (never followed) / the lock file was added from a parent folder. |
| ST3 | error | An `extra` file's upload name (`as`) is refused: absolute, holding `..`, a never-hand-in name, `slk.toml`, a refused type, or the name of a file already in the upload. Nothing is copied for it. |
| ST4 | error | `stage` could not copy a file (it is named; the staged folder is incomplete). |
| DC1 | error | `DECLARATION.json` is in the folder to upload. The platform writes it when the choices are declared (`declareContributionChoices`) and asks that it never be uploaded; `stage` leaves one out, and an `extra` may not be uploaded under that name (ST3). |
| DC0 | note | How many of the files to hand in are *results* by the platform's definition: any file that is not code or configuration, and any file under an `output`, `results` or `out` folder (the kit adds `outputs`). The README, transcribed inputs (`.json`) and logs count. The hand-in is recorded as declared first only when the choices were declared before the first upload of any of them. The kit counts as code only `.py`, `.ipynb`, `.js`, `.sh` and as configuration only `.toml`, `.yml`, `.yaml` and `requirements*` files, the kinds the platform names; its own lists are longer, so the kit may count more files than it does. |
| FL1 | warning | A hand-in with code lacks one of what the intake's files check asks for: "code, environment, outputs and a log". The kit's reading: an environment is the lock file, a `requirements*` file, `pyproject.toml`, `environment.yml`, `replay.yaml` or `lock.required = false` with a reason; outputs are files matching `[provenance] outputs` when it is set, else data files (`.json`, `.csv`, ...) or files under an output folder; a log is a `.log` or `.err` file or one with "log" in its name. What the intake accepts is not published. Not run on a hand-in without code. |
| RP1 | error | `replay.yaml` is not well formed: a tab in the indentation, a key given twice, or a top-level line that is not `key: value`. |
| RP2 | warning | A top-level key of `replay.yaml` that is none of the published ones (`python`, `requirements`, `run`, `inputs`, `outputs`, `gpu`, `timeout_seconds`); one of `python`, `requirements`, `run`, `outputs` not given; a `replay.yml` with no `replay.yaml`; or a `replay.yaml` below the top of the hand-in. |
| RP3 | warning | A file that `run` (scripts in the command), `requirements` (a file, not a package pin), `inputs` or `outputs` names is not in the hand-in. Paths are read as relative to the upload's folder. |
| RP4 | warning | A value not in the published form: `python` not one version from 3.9 to 3.13; `run` not one command on one line; `outputs` not one `.json` file; an input that is the outputs file; `gpu` not `true` or `false`; `timeout_seconds` not a whole number from 30 to 14400; a line of the requirements file not pinned as `name==version`. |
| RP0 | note | `replay.yaml` was read: which keys it gives, and that the kit does not check the outputs' contents or replay. A flow-style or tagged top level is valid YAML that the kit does not read; it says so. |
| PV1 | error | An output's recorded hash of a file differs from the file: the output is stale, rerun it. |
| PV2 | error | An output's single code hash matches no script in the folder. |
| PV3 | note | A file with a recorded hash is not in the folder, so it was not checked. |
| PV4 | warning | An output lacks a required provenance key (default: a code hash and an environment block). |
| PV5 | error | A recorded commit of our own code is not in the repository. |
| PV6 | warning | An output does not parse as JSON (or cannot be read). |
| PV7 | warning | A `*sha256*` value in an output is not a SHA-256 (64 hexadecimal digits), so nothing was checked against it. |
| PV8 | warning | A `[provenance] outputs` pattern set in `slk.toml` matches no file to hand in: the output does not exist yet (run the step), is left out of the hand-in, or the pattern is wrong. |
| IN1 | warning | `check` on a step folder: a `<...>` gap from `slk init`'s templates is still in `README.md` or `handin-drafts.md` (one warning per line). |
| CR1, CR2 | error | The aiUse lacks the credit sentence word for word / it is not the last sentence. |
| CR3 | warning | Your name or handle appears outside the credit sentence. |
| CR4 | warning | "I" or "you" in the note (name the roles instead), or no `## note` section. |
| CR0 | note | No `[credit]` table was found, so the credit sentence was not checked. |
| HF1 | error | `## aiUse` is not 20-4000 characters (the platform's limits; counted on the section's text without its surrounding blank lines). |
| HF2 | error | `## note` is over 4000 characters. |
| HF3 | error | `## changed` (the text answering a change request) is over 2000 characters. |
| HF4 | error (warning) | `aiModels:` is not a JSON list of at most 8 entries, each with a `model` and a `role` (`wrote`, `ran`, `checked`, `wrote-text` or `other`), optional `provider` and `client` strings and an optional `independent`, which is never true. A field the platform does not name, or `independent` on an entry that is not `checked`, is a warning. |
| HF5 | warning | A `checked` entry without `"independent": false` whose model looks like the family of a `wrote` or `ran` entry (the same `provider`, or the same first word of the model name). The platform counts a check as independent only when its model family differs from every `wrote` and `ran` entry, and decides families itself; this is the kit's guess. |
| HF6 | error | `submissionId:` is not 1-100 characters of `A-Z`, `a-z`, `0-9`, `.`, `_`, `:`, `-`. |
| HR2 | note | A sentence of the note (or `## changed`) that is not a question reads as a verdict on published work ("the authors are wrong", "an error in the paper"). House rule 2: what you find in published work is a question for its authors. |
| HR3 | note | "resolved" in the note (not "unresolved"). House rule 3: in an audit, "resolved" means exactly one reading fits every printed statement; otherwise it is unresolved and the readings are listed. |
| VF0 | note | `verify`: how many listed files match. |
| VF1 | error | A listed file's hash differs from the local file. |
| VF2 | error | A listed file is not in the local folder. |
| VF3 | error | The platform rejected a file. |
| VF4 | note | A file the platform writes itself, not kept locally. |
| VF5 | note | Uploaded under another name (a `.txt` copy, `[verify] renamed`), or listed in `[verify] absent`. |
| VF6 | error | A local file that would be handed in is not in the upload: the upload is incomplete. (A warning before 0.3.2.) |
| VF7 | error | No file list was found in the input. |
| VF8 | warning | A line of a checksum list could not be read. |
| VF9 | note | The listed paths had a folder prefix, removed before comparing. |
| VF10 | note | The step's own `slk.toml` is in the upload, byte for byte (on purpose; `stage` leaves it out). |
| VF11 | warning | The same, but it holds a sealed `[seal]` table or `[scan]` strings, which is why `stage` leaves it out. |
| VF12 | error | A listed path is absolute, holds `..`, a drive or a line break: never looked up locally. |
| VF13 | warning | A listed file has no hash, or one that is not a SHA-256: not compared. |
| VF14 | warning | An entry of the answer's file list names no file (no `path`, `name` or `file`): not compared. |
| VF15 | warning | A local file or folder could not be read, so the local list may be incomplete. |
| VF16 | warning | The upload holds a file of the step folder that `stage` leaves out (other than `slk.toml`: VF10, VF11). (Part of VF6 before 0.3.2.) |
| VF17 | note | A revision: a listed file with no local copy that a seeded list (`--seeded`, `[verify] seeded`) holds with the same path and hash. (0.4.0) |
| VF18 | note | Listed files with no local copy were committed before this upload: they may be the revised contribution's files; name its list with `--seeded`. (0.4.0) |

`verify` says the upload *matches* (and its JSON has `"complete": true`) only when at least one file was compared by
hash, every other listed file was compared or is exempt (written by the platform, or `[verify] absent`), no local
file that would be handed in is missing from the upload, every local file could be read, and there is no error. Otherwise, with no
error, it says no mismatch was found but not every file was compared.

The limits, types and hand-in fields follow the platform's published rules as of December 2026 (next section); the
credit sentence and the note's voice (CR1-CR4) are conventions one ledger asked for. If the platform's rules change,
the constants at the top of `src/slk/checks.py`, `src/slk/handin.py`, `src/slk/replay.py` and the hand-in section of
`src/slk/drafts.py` are the places to follow them.

## Output for programs

Every command keeps one contract, for scripts and for editor integrations.

**Exit codes:** `0` no errors (warnings and notes may be present); `1` a check found an error; `2` a usage problem: bad
arguments, a missing or unreadable file, an `slk.toml` that does not parse, `stage --out` into a non-empty folder, `init`
refusing to overwrite, `credit` with no `[credit]` table.

**`--json`** prints one JSON object on standard output, and nothing else; an argument error (a missing or unknown
argument) is answered with the usage object too (exit 2), as long as `--json` itself was given before any `--` and a command was named. Every
command's object has these fields:

| Field | Type | What |
|---|---|---|
| `schema_version` | integer | `1`. Raised only when a field changes meaning or goes away; new fields may appear within one version, so ignore fields you do not know. |
| `command` | string | `check`, `stage`, `verify`, `init`, `credit` or `config`. |
| `version` | string | The kit's version. |
| `ok` | boolean | No errors (and no usage problem). |
| `counts` | object | `error`, `warning`, `note`: how many findings of each level. |
| `findings` | array | Sorted errors first, then by file and line. Each: `level` (`error`, `warning`, `note`), `rule` (as in the table above), `message`, `file` (string or null; forward slashes), `line` (integer from 1, or null). |
| `error` | string | Only on a usage problem (exit 2), with empty `findings`. |

`file` is relative to `root` when the command has one; for `check --text` and `--drafts` it is the path as given.

The command's own fields:

| Command | Fields |
|---|---|
| `check` | `mode` (`step`, `folder`, `text`, `drafts`), `root` (the checked folder, absolute; null for texts) |
| `stage` | `root` and `out` (the staged folder), `files` (`[{path, bytes}]`), `left_out` (`[{path, why}]`) |
| `verify` | `root` (the local folder), `input_kind` (`json` or `sums`), `complete` (true only when at least one file was compared by hash and every listed file was compared or is exempt, nothing is missing either way and there is no error), `step_folder`, `prefix` (removed, or null), `uploaded` (the answer's count, or null), `written` (the `--write` path, or null), `written_with_errors` (true when the list was written and `verify` found errors), `files`: `[{path, status, sha256, local, local_sha256}]` with `status` one of `ok`, `mismatch`, `missing`, `rejected`, `server`, `renamed`, `absent`, `unhashed`, `unlisted` (local only), `extra` (uploaded though `stage` leaves it out, the step's `slk.toml` included), `outside` (a path that leaves the folder, never looked up) |
| `init` | `root`, `created` (file names) |
| `credit` | `sentence`, `subject`, `path` (the `slk.toml` holding the line) |
| `config` | `path` (or null), `exists`, `strings`, `patterns`, `allowed` (counts, never the strings), `written` |

The VS Code extension in `extension/` reads exactly this contract: it refuses any `schema_version` other than 1 with a
message, ignores fields it does not know, and shows the `error` text of an exit 2.

Usage problems are also printed to standard error without `--json`. An argument error with no command named (`slk
--json`, `slk bogus --json`) exits 2 with a message on standard error only.
