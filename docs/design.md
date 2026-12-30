# Design

## Aim

Make the mechanical parts of contributing impossible to forget, for the human and the AI alike: the checks run as
code, not as rules an assistant must remember. Success: a new contributor goes from "take a step" to a clean, checked
hand-in with fewer reads, fewer manual checks, and no seal or privacy leak that a scan can catch.

## Principles

- The same checks for a person and an AI assistant; neither side's discipline is what keeps a seal.
- Scans catch what they can and say what they cannot: a value that could be derived from the output (evidence E1)
  still needs the question asked by hand, and every run says so.
- Nothing leaves the machine except through the platform's own upload, run by the contributor or their AI connector.
  The command line and the VS Code extension make no network calls and store no credentials. A later view of the
  platform would only read, through its documented connectors.
- A feature answers a problem met in real use, recorded in [evidence.md](evidence.md). A feature without evidence waits.
- Personal patterns live in a per-user file outside every repository; shared files hold only generic rules.

## Phases

### Phase 1: the checks (built, 0.1.0)

- `slk check FOLDER`: personal-detail and key scan, sealed-output-kind scan, never-hand-in files, refused types, size
  and count limits, lock file, and a provenance pass (recorded code, input and commit hashes against the files;
  required keys). On a step folder, it checks what `stage` would hand in.
- `slk stage STEP`: builds the clean upload folder from the step's `slk.toml`, then checks it.
- `slk check --text` and `--drafts`: outgoing texts, and the hand-in drafts' credit sentence and voice.
- `slk credit`, `slk config`: the credit sentence to copy; where the user config is and what it holds.

### Phase 2: completing the command line (built, 0.2.0)

**`slk verify ANSWER [FOLDER]`** (E3, E17, R9, R18, R22, R23, R24). Checks an upload against the local files.

- ANSWER is either the upload's JSON answer, read whole (so the right field is always used, R18), or a checksum list
  in `sha256sum` format (`<hash>  <path>`, also `<hash> *<path>`). In a JSON answer, `manifest.files` is the list
  (`[{path, sha256, ...}]`), `rejected` the refused files (names, or objects with a path and a reason) and `uploaded`
  the files taken (a list or a count). A string field holding checksum lines is read when there is no
  `manifest.files`. A path prefixed with the contribution's folder (the folders every listed path starts with, which
  the local folder does not have) is read without the prefix, and a note says so.
- FOLDER (default: the answer's folder) is a step folder or a staged folder. In a step folder the local set is what
  `stage` would hand in, including the lock file found in a parent folder and `extra` files under their upload names,
  so a list saved in the step folder checks cleanly (R9). In any other folder it is the folder's files.
- Each listed file: hash equal, fine; hash different, error (VF1); not found, error (VF2). Rejected uploads are errors
  (VF3). Server-written files (`DECLARATION.json`, and `[verify] server_written`) are notes (VF4). A file uploaded
  under another name (`[verify] renamed = { "upload name" = "local name" }`) is compared with the local file and noted
  (VF5); so is, without configuration, `X.txt` when the local `X` has the same hash, since the platform refuses some
  types and a byte-identical `.txt` copy goes up instead (R23). Files listed in `[verify] absent` (a redacted copy
  made only in the staged folder, say) are notes, not compared (VF5). Local files that would be handed in but are
  not in the upload are errors (VF6; warnings before 0.3.2). A revision's answer also lists the revised
  contribution's files, which the platform copies in: with that contribution's list (`--seeded`, `[verify] seeded`)
  one with the same path and hash is a note (VF17), and without it a note says when the missing files predate the
  upload (VF18, from each file's commit). Checksum lists (`SHA256SUMS`, `*-SHA256SUMS`) and the answer itself are never
  counted as local files.
- `--write [FILE]` writes the list as a normalized `SHA256SUMS` (sorted, prefix removed, LF, `<hash>  <path>`),
  default `SHA256SUMS` beside the answer, so `sha256sum -c` also works without the kit.

**`slk init STEP`** (E9). A new step folder from the layout that worked: `slk.toml` with every option commented and
the never-upload files (`handin-drafts.md`, checksum lists) excluded, a README with the sections the
contribution guide uses (status list, files table, replay, reviews, AI use), and `handin-drafts.md` with `aiModels:`,
`## aiUse` ending in the credit sentence from the nearest `[credit]` table (when there is one), and `## note`. It writes
into a new or empty-of-these-files folder and refuses to overwrite any of the files (exit 2), writing none.

**Manifest refinements**, where real use showed the need:

- `[seal] state = "opened"` (R12): the seal's record stays in `slk.toml`, the seal scan no longer runs, and SL0 says
  when it was opened (`opened = "YYYY-MM-DD"`). Any other state than `sealed` (default) or `opened` is an error (SL8).
- `[seal] allow = [{ file = "...", match = "...", reason = "..." }]` (R16): an SL1 pattern hit that lies inside an
  occurrence of `match` on a line of that file becomes a note (SL2) with the reason; each hit needs its own cover. An allowance without a reason or match is an error (SL8)
  and is not applied; one that matches no hit is a warning (SL7), so an allowance cannot outlive its line silently.
  Forbidden keys have no allowance: a key is a kind of output, not a coincidence.
- CK1 counts what `stage` would add to the folder's own files: the lock file from a parent folder and `extra` files
  (R8).

**One output contract** for every command (for the extension in phase 3): exit 0 (no errors), 1 (errors found),
2 (usage: bad arguments, a missing or unreadable file, a manifest that does not parse, `init` refusing to overwrite);
with `--json`, one JSON object on standard output with `schema_version`, `command`, `ok`, `counts` and `findings`, plus
the command's own fields; a usage problem under `--json` is reported in the same envelope with an `error` field. The
schema is documented in [usage.md](usage.md); fields are only ever added within one `schema_version`.

**Deferred** (evidence thin, or the problem is better solved elsewhere):

- `slk replay` (E5, E13, R6): running written replay commands safely needs a sandbox decision (container or not,
  network off, time limits) that real use has not settled; next candidate.
- Required keys per output pattern (R14) and source hashes kept apart from input hashes (R15): one step each so far.
- A record of what `stage` staged (open question 2): `verify` on a step folder recomputes it instead.
- `stage` offering a `.txt` copy of a type the platform refuses (R23): `verify` recognises such copies; whether
  `stage` should make them waits for the platform's list of accepted extensions (it now names the kinds, not the
  extensions; TY2 warns, 0.4.0).
- `slk note` (E6, E12, E25) and the later candidates below.

Later candidates: `note` lint (E6, E12, E25), `diff-outputs` (E17), `review-pack` for an independent second check
(E20), `quotes` against a local source cache (E21), `doctor` for the environment (E27), `redact` for kept logs (R17).

### Phase 3: a VS Code extension (built, 0.3.0)

`extension/`, TypeScript, no runtime dependencies. A thin view over the command line: it runs
`python -P -m slk ... --json` and reads the output contract; it never reimplements a check (E9, E15, E23 in part).

- **Interpreter:** `synthLab.pythonPath`, else the Python extension's selected interpreter, else `python` (Windows)
  or `python3`, looked up on `PATH` only; `synthLab.kitPath` is the only `PYTHONPATH` (the editor's `PYTHONPATH`,
  `PYTHONHOME` and `PYTHONSTARTUP` are dropped), so the kit runs without an install. Both are user settings (scope
  `machine`), so a workspace's settings cannot set them; the Python extension's choice can come from the workspace,
  so set `pythonPath` for a folder whose settings you have not read. `-P` keeps the working folder off `sys.path`. Trusted
  workspaces only (`untrustedWorkspaces: false`): it runs an interpreter on the workspace's files. A result must name
  the command run, hold well-formed findings, counts and `ok`, and agree with its exit code (review of 2026-12-19, [reviews/TRIAGE.md](reviews/TRIAGE.md)).
- **Steps view** ("Synthesis Lab steps", in the Explorer): every folder with its own `slk.toml`, except one that
  holds other step folders (a contributions repository's root, whose `slk.toml` holds `[credit]`); each with its last
  result, its `slk.toml` and its `handin-drafts.md`. A file watcher on `slk.toml` keeps it current.
- **Commands:** check step, check drafts, stage (an empty folder chosen, or `slk`'s fresh temporary one), verify (an
  answer file, a `SHA256SUMS` list, or the clipboard on standard input as `-`), init (asks a name relative to a
  folder; refuses absolute paths and `..`), credit.
- **Diagnostics:** each finding on its `file` and 1-based `line`, resolved against the command's folder (for `stage`,
  the step's own file first, then the staged copy, so the file to fix is the one marked); findings with no file, or
  naming a file that is not there, on the step's `slk.toml` with the file named in the message. Notes are information
  (`synthLab.showNotes`). Each command owns its diagnostics (a check, a verify and a drafts check do not clear each
  other's). The text form goes to an output channel.
- **Contract:** `schema_version` other than 1 is refused with a message saying which side to update; unknown fields
  are tolerated; a result must have well-formed findings of the three known levels, counts and `ok`, or it is shown
  as a failure, never as clean; exit 2 shows the envelope's `error`, or standard error.
- **Run on save:** off by default; debounced per step; saving `handin-drafts.md` checks the drafts.
- **Status bar:** the active editor's step and its last result; click to check.
- **Tests:** unit tests (mocha) for the envelope, the mapping, the invocation and the runner (a stand-in process);
  an integration test in a downloaded VS Code with the real `slk` on a copy of the example step (activation, the
  view, every command, run on save). CI runs both on Windows and Ubuntu (`xvfb-run`) and packages the `.vsix`.

**Deferred** (they need the platform's connector, which the extension does not call, or more evidence):

- The ledger's steps with their state, the contributor's open contributions and conversations (E8, E24, E25), and a
  step briefing (plan, gates, house rules; E9): these read the platform, which the kit reaches only through the
  documented connectors that the contributor's AI assistant holds. A read-only connector client in the extension
  (E15) would need credentials, which the kit does not store; it waits for a public read-only interface.
- A "ready to hand in" gate on the upload itself: uploading stays outside the kit.
- Publishing to a marketplace: the owner's decision; the `.vsix` is built locally and in CI.

### Phase 5: cold-start fixes (0.3.2)

Two newcomers made a mock contribution with only the documentation (evidence C1 and on). Each change answers one
finding.

- **The credit sentence is not a personal detail** (C1). `check --drafts` finds the required credit sentence in the
  `## aiUse` section (word for word, line breaks allowed, any short subject) and the personal-detail scan skips hits
  that lie inside it. Only that sentence: the same string elsewhere, the note included, is still PD1, and a reworded
  sentence gets no exemption. Merging `[scan] allow` upward like `[credit]` was the other option; it would let a
  root-level allowance hide a name in every file of every step, which is wider than the need.

- **An example upload answer, and the whole prefix removed** (C2). `examples/example-upload-answer.json` answers the
  upload of the example step in the platform's shape (checked against real answers: `manifest.files` paths relative
  to the contribution's folder, the full `contributions/<ledger>/<STEP>/<n>-<handle>/` path only under `uploaded`, a
  list of objects), with the platform's `DECLARATION.json`; it sits outside the step folder, as a contributor's answer
  should. A test keeps it verifying clean and writing the example's `SHA256SUMS`. For lists that do carry a folder
  prefix, `verify` removes the common prefix one folder at a time while the local folder has no folder of that name
  (the old rule removed one folder only).
- **`--write` keeps writing on errors, and says so** (C3). Not writing would lose the platform's record of an upload
  that did happen, which is what a contributor needs to see what went wrong. The text output adds a line, and the
  JSON a `written_with_errors` field, when the list was written and there were errors.
- **An incomplete upload is an error** (C4). VF6 was a warning for two different things: a local file missing from the
  upload (the upload is incomplete, and the hand-in would lack a file) and an uploaded file that `stage` would leave
  out (an extra file, often harmless). The first is now an error, so the exit code alone tells a script that the
  upload is not the hand-in; the second keeps its warning under its own rule, VF16.
- **LK1 on a staged folder points to the step's manifest** (C5). A staged folder has no `slk.toml`, by design (it tells
  a staged folder from a step folder), so `check` on it uses no lock rule while `stage` checks the same files with the
  step's. Making `stage` leave a marker was the other option; it would put a file into every upload. The message now
  says what to do: give `--manifest STEP/slk.toml`.
- **Unfinished work warns** (C6). PV8: a `[provenance] outputs` pattern, set in `slk.toml`, that matches no file to
  hand in (with the default patterns nothing is expected, so nothing is said). IN1: a `<...>` gap from `init`'s
  templates still in the step's `README.md` or `handin-drafts.md`; the gaps are read from the templates themselves, so
  the check follows any change to them, and other angle brackets (`<N>` in a file name, HTML comments, `x < y`) do not
  count. Warnings, not errors: a contributor may check early and often.
- **The templates explain themselves** (C7). usage.md defines each term the templates use. The `[credit]` table in
  `init`'s `slk.toml` is a commented example with gaps (`<name>`, `<what you did and did not do ...>`), since only the
  contributor knows what is true of them. The choices are declared in two places, which are one process: on the
  platform through its connector, and in the step folder (the script's docstring, committed before the run).
- **Documentation a newcomer can follow alone** (C8, C9). Runtime and build requirements are stated apart; usage.md
  lists every `slk.toml` key with its type and default, so no reader needs the source; a hand-in from scratch runs
  every command from one folder; CK1 names what it does not count.

### Phase 6: the platform's published rules (0.4.0)

The platform now states its rules for contributors in its connector: the upload's accepted kinds and limits, the
declaration, the hand-in's fields, the intake's checks, the replay manifest and the sandbox, the leases and the house
rules (evidence P1 and on). The kit follows them where it can check them locally, and says where it assumes.

- **What the platform enforces itself, the kit still checks first.** A refusal at upload or a failed intake check
  costs a round trip (and the intake allows 3 re-checks); the kit's job is to catch it before. The level follows how
  sure the kit is that the platform would refuse: an error where the stated rule settles it (over 2 MiB, aiUse under
  20 characters, a role the platform does not name, `independent: true`, `DECLARATION.json` in the upload), a warning
  where the rule is stated but its exact reading is not (another kind of text, TY2; between 2,000,000 bytes and
  2 MiB, SZ4; the intake's files check, FL1; `replay.yaml` keys, values and named files, RP2-RP4; the model-family guess,
  HF5), and a note where only the contributor can know (DC0: whether the choices were declared yet).
- **"2 MB" is read both ways** (P1). Over the binary reading (2,097,152 bytes) a file is refused under either reading,
  so SZ1 stays an error and `stage` does not copy it; between the two readings SZ4 warns and `stage` copies. Choosing
  the decimal reading alone would make an error of a file the platform may take.
- **Results by the platform's definition, counted from the named kinds only** (P3). The platform's lists of code and
  configuration extensions end in "...". The kit counts only the named ones (`.py`, `.ipynb`, `.js`, `.sh`; `.toml`,
  `.yml`, requirements files; `.yaml` as the same kind as `.yml`), so any doubt makes a file a result, and the DC0
  reminder errs on the early side. DC0 is a note, not a warning: a step whose choices were declared long ago would
  otherwise warn on every check.
- **DECLARATION.json is left out by `stage`, an error elsewhere** (P2). The platform asks that it never be uploaded;
  a local copy (from an earlier upload's answer) is a likely accident. `stage` leaves it out silently, like
  `slk.toml`, and lists it; `check` on any other folder makes it an error (DC1).
- **The intake's files check, only for a hand-in with code** (P4). "Code, environment, outputs and a log" fits a
  computed step; what it asks of a reading step is not stated, so FL1 says nothing there rather than warn every
  reading step. `lock.required = false` with a reason counts as the environment record, since the kit already asks
  for that reason (LK0); whether the platform agrees is not known, and the docs say so.
- **`replay.yaml` read by a small reader, not a YAML library** (P5). The kit stays standard-library only. The reader
  takes block-style top-level keys with `- item` lists, inline lists and `|` or `>` blocks; it reports only what is
  certainly not well formed (a tab in the indentation, a key twice, a top-level line that is not `key: value`), and a
  form it does not read (flow or tagged) is a note, never an error. The keys and the form of each value follow the
  format the ledger owner published (P9); the kit checks the forms it can see (a Python version, one run line, one
  `.json` output, pinned requirements, the timeout's range) and the files named, never the outputs' contents.
- **Hand-in fields in `check --drafts`** (P6). The drafts file keeps its shape; `aiModels:` is read as JSON that may run
  over lines, and optional `submissionId:` and `## changed` are read when present. Lengths are counted on the
  section's text without its surrounding blank lines. Independence: the platform decides model families; HF5 guesses
  from the provider or the model name's first word and only warns when a checked entry looks like a writer's family
  and does not already say `independent: false`.
- **House rules 2 and 3 as notes** (P7, E6). A verdict pattern on sentences that are not questions, and the word
  "resolved", with the rule's own wording. Notes never change the exit code: a pattern cannot judge a sentence, and
  "resolved" has honest uses.
- **Leases and the lease's model family are documented, not checked** (P8): they live on the platform, which the kit
  does not call.

## Decided

- **`stage` leaves `slk.toml` out; `verify` notes it when it was uploaded on purpose** (2026-12-19, R25). `slk.toml`
  is the step's manifest, and reviewers may want it, but it also holds what must never be published for some steps: a
  sealed step's `[seal]` keys and patterns describe the sealed reading, and `[scan]` strings name what must not appear.
  In the contributions the kit has been used on, about half of the step manifests held a `[seal]` table; the two that
  were uploaded on purpose held none. Including it by default would publish seal patterns for those steps, and a
  staged folder would no longer be told apart from a step folder (it has no `slk.toml`). So `verify` reports the
  step's own `slk.toml`, byte for byte, as a note (VF10) that counts as matching, and as a warning (VF11) when it holds
  a sealed `[seal]` table or `[scan]` strings; a changed one is still an error (VF1). A `[stage]` option to include it
  waits for a second need.

- **Uploads stay with the contributor's connector** (2026-12-10). The kit prepares and checks; it needs no credentials.
- **The command line is Python**, standard library only (2026-12-10).
- **Personal patterns in a user config** (2026-12-19): `%APPDATA%\slk\config.toml` or `~/.config/slk/config.toml`,
  plus an optional `[scan]` table per step; the built-in detectors are generic shapes only.

## Open questions

1. How does the kit learn a sealed step's forbidden output kinds? If the platform lists them per step and the list is
   readable through the public connector, `slk init` could write them into `slk.toml`.
2. Should `stage` write a small record of what it staged (file list and hashes)? Deferred: `verify` on a step folder
   recomputes the staged set, which has been enough so far.
