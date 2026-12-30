# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org/).

## 0.4.0 (unreleased)

The checks follow the platform's published rules for contributors as of December 2026 ([docs/evidence.md](docs/evidence.md),
P1 and on; [docs/usage.md](docs/usage.md#the-platforms-rules-the-kit-follows) lists each rule and what the kit does
with it). New findings only: no rule changes meaning, and no change to `slk.toml` is needed.

**Behaviour changes a script may notice:** `check --drafts` now fails (exit 1) on hand-in fields the platform would
refuse, including an `aiModels:` list of plain names, the shape the earlier template and example used: write
`[{"model": "...", "role": "wrote"}, ...]`. `stage` leaves a top-level `DECLARATION.json` out, and `check` on any
other folder that holds one exits 1 (DC1).

- Upload kinds and limits: TY2 warns on UTF-8 text of a kind the platform does not name (it may be refused by type;
  a `.txt` copy is the way round, which `verify` recognises). SZ4 warns between 2,000,000 bytes and 2 MiB a file (and
  20,000,000 bytes and 20 MiB in all), since the platform's "2 MB" does not say which megabyte; SZ1 and SZ2 are
  unchanged. SZ3 says to send the rest in another request.
- `DECLARATION.json`: the platform writes it and asks that it never be uploaded. `stage` leaves it out, an `extra`
  may not take its name (ST3), and DC1 is an error on any other folder.
- Results and declared-first: DC0 (note) lists the files to hand in that are results by the platform's definition
  (anything not code or configuration, the README and inputs included), since the choices must be declared before
  the first upload of any of them.
- The intake's files check: FL1 (warning) when a hand-in with code lacks an environment record, outputs or a log, by
  the kit's reading of "code, environment, outputs and a log".
- `replay.yaml`: when the hand-in has one, `check` and `stage` read its top level (standard library only) and report a
  malformed file (RP1), a key that is none of `python`, `requirements`, `tests`, `run`, `outputs`, `plants` or no
  `run` (RP2), and a script, requirements file or output it names that is not in the hand-in (RP3); RP0 says what
  was read and what is not checked.
- `check --drafts`: aiUse 20-4000 characters (HF1), note up to 4000 (HF2), `## changed` up to 2000 (HF3); `aiModels:`
  as JSON, at most 8 entries with `model` and a `role` of `wrote`, `ran`, `checked`, `wrote-text` or `other`, and
  `independent` never true (HF4); a checked entry that looks like the family of a writer without
  `"independent": false` (HF5, a warning); an optional `submissionId:` line's form (HF6). Notes for house rules 2
  (a verdict on published work that is not a question, HR2) and 3 ("resolved", HR3).
- `init`: the drafts template states the fields' limits and the aiModels shape; the README template says to declare
  before the first upload of any results file and names `replay.yaml` and its sandbox.
- The example step's drafts list aiModels in the platform's shape.
- `check --drafts` given a folder says it wants the text's file (exit 2), not a read error.
- `verify` on a revision: the platform copies the revised contribution's files onto the new branch, so the answer
  lists them beside the files just uploaded, and each was an error (VF2). `--seeded LIST` (or `[verify] seeded` in
  `slk.toml`) names that contribution's checksum list or saved upload answer: a listed file with no local copy that
  the list holds with the same path and hash is a note (VF17, new), and the upload can be complete; a different hash
  stays an error. Without the list, VF18 (new, note) says when the files not found locally were committed before this
  upload (the answer gives each file's commit; a file sent again unchanged keeps its first commit and is left out).
  Found on a real revision, whose 23 seeded files were reported as errors.
- `replay.yaml` follows the format the ledger owner published: the keys are `python`, `requirements`, `run`,
  `inputs`, `outputs`, `gpu` and `timeout_seconds` (`tests` and `plants`, from an earlier tool description the
  platform has corrected, are now unknown keys, RP2). RP2 also warns when one of `python`, `requirements`, `run`,
  `outputs` is missing or the file is below the top of the hand-in; RP3 checks `inputs`; RP4 (new, warning) checks
  each value's form: Python 3.9-3.13, one run line, one `.json` output that is not also an input, `gpu` true or
  false, `timeout_seconds` 30-14400, and every requirements line pinned as `name==version`.
- Docs: usage.md has a section on the platform's rules and what the kit cannot know (the `replay.yaml` schema beyond
  its keys, the intake's criteria, the extensions behind the named kinds, which megabyte); the hand-in from scratch
  declares before the first upload; how-to-help.md has the lease, independence, upload and hand-in facts;
  platform-suggestions.md asks for the rules a local tool must otherwise assume. The kit, the package and the
  extension are 0.4.0.

## 0.3.2 (2026-12-24)

Fixes from two cold starts: newcomers of two model families each made a mock contribution with only the kit's
documentation ([docs/evidence.md](docs/evidence.md), C1 and on).

**Behaviour change:** `verify` now reports a local file that would be handed in but is missing from the upload as an
error (VF6, exit 1); it was a warning, so an incomplete upload exited 0. An uploaded file that `stage` would leave out
keeps its warning under a new rule, VF16 (it was part of VF6). A script that relied on exit 0 for a partial upload
will now see exit 1. Upgrade: no change to `slk.toml` is needed. The kit, the package and the extension are 0.3.2;
the README now builds the `.vsix` as `synth-lab-kit.vsix`, a name that does not change with the version.

- `check --drafts`: a personal-detail hit inside the required credit sentence (in the `## aiUse` section, word for
  word) is not reported, so a handle kept in the user config no longer makes that sentence an error. The same string
  anywhere else is still PD1.
- `verify`: the whole folder prefix the platform puts before each path (`contributions/<ledger>/<STEP>/<n>-<handle>/`)
  is removed, folder by folder, while the local folder has no folder of that name; only the first folder was removed.
- `examples/example-upload-answer.json`: a fictional upload answer in the platform's shape for the example step; the
  quickstart verifies against it, and usage.md shows it.
- `check` on a folder without `slk.toml` (a staged folder): LK1 says to give `--manifest STEP/slk.toml`, instead of
  advice to edit an `slk.toml` the folder does not have.
- `check` on a step folder warns when a declared `[provenance] outputs` pattern matches no file yet (PV8), and when a
  `<...>` gap from `init`'s templates is left in `README.md` or `handin-drafts.md` (IN1).
- `init`: `slk.toml` holds a commented `[credit]` example with gaps for what only the contributor knows; the README's
  status list names both records of the declared choices; usage.md explains the templates' terms (plan snapshot,
  script committed before its first run, planted errors). how-to-help.md names the platform's declare-choices tool
  and says how the kit's record goes with it.
- Docs: the README separates runtime requirements (none) from build requirements (`setuptools>=77`, fetched by
  `pip install`) and gives the run-in-place commands for bash and PowerShell; usage.md lists every `slk.toml` key with
  its type and default and adds "A hand-in from scratch", run from one folder; CK1 says `slk.toml` is not counted;
  the extension's README says to build the `.vsix` (there is no download).
- `verify --write`: the list is still written when verify finds errors (it is the platform's record), and now the text
  says so and the JSON has `written_with_errors`.
- `verify`: `--write` takes an optional value, so `--write ANSWER FOLDER` made the answer its file (and could have
  written over it) and `ANSWER --write FOLDER` made the folder its file. Both now stop with exit 2 and say to write
  `--write=FILE` or put `--write` last, before anything is read or written.

## 0.3.1

Fixes from an independent review by two other model families before the first public release
([docs/reviews/TRIAGE.md](docs/reviews/TRIAGE.md)). Upgrade: no change to `slk.toml` is needed, but one that holds a
value of the wrong type (a string where a list belongs, `required = "false"`) now stops with exit 2 instead of being
misread.

- `stage`: without `--out`, each run makes a new folder of its own (`slk-stage-<step>-<random>` in the temporary
  directory); it no longer reuses, and deletes, a shared folder by the step's name.
- `stage`: every upload name stays inside the staged folder. An `extra` whose `as` is absolute, holds `..`, names a
  never-hand-in folder, `slk.toml` or a refused type, or would replace a file already selected is refused (ST3) and
  nothing is copied for it. Extras and the lock file that are links are not followed (ST1). The lock file is looked
  for up to the repository root, and outside a repository never in the home folder or a drive's root. Files over
  2 MiB are not copied (SZ1); a copy that fails is an error (ST4), not a traceback. Files `include` does not match,
  and other steps' `slk.toml`, are listed as left out.
- `check` on a step folder also checks the files `stage` adds from outside it (extras, a parent lock file), reports
  missing or refused extras (ST1, ST3), and keeps link and unreadable-entry warnings (EX2).
- `verify`: listed paths that are absolute, hold `..`, a drive or a line break are never looked up (VF12, error).
  Files listed without a valid SHA-256 are a warning (VF13, was a note) and are not counted as matching. The text says
  "matches" only when every file was compared and nothing is missing; the JSON has a new `complete` field.
  `--write` refuses to overwrite its own input and writes only valid lines. Names that differ from a local file only
  in case are an error. Only `SHA256SUMS` and `*-SHA256SUMS` count as checksum lists. VF11 also covers `[scan] allow`
  strings and any seal not opened.
- `[seal] allow` covers only the hit inside its own `match` text: another sealed value on the same line is still an
  error. A `[scan] allow` string no longer hides a personal string that is merely part of it elsewhere.
- `slk.toml` and the user config are checked for types; `[credit]` too. Invalid `[seal]` patterns are reported once
  per run (SL9), including when no text file was scanned.
- Provenance: upper-case hashes are compared; a `*sha256*` value that is not a SHA-256 is a warning (PV7); a code
  hash beside a `file` key naming the output is still compared with the scripts; keys such as
  `script_sha256_at_start` count as code hashes. Files are hashed in blocks; an unreadable file is a warning.
- `git` is run from `PATH` only (on Windows a bare name could run a `git.exe` from the current folder).
- Robustness: an unreadable file is EX2, not "not UTF-8"; oversized files are not read whole; filesystem errors exit
  2 with the envelope; input with a byte-order mark, and standard input in any console code page, read as UTF-8;
  output never fails on a path the console cannot show; `init` writes all three files or none (a dangling link counts
  as there); `check` takes one of a folder, `--text` or `--drafts`.
- Drafts: any configured credit subject passes its own check; names match as whole words; headings inside fenced
  code blocks are not sections; CR4 names "the AI model", not one product.
- The walk also never enters `.vscode-test`, `.hypothesis`, `.eggs`, `*.egg-info`, `.direnv`, `.hg` and `.svn`, and
  matches never-hand-in names in any case on every OS. Globs in `slk.toml` match the same on every OS.
- Size messages in MiB, matching the limits. CI also runs the Python tests on macOS.

After a re-check of these fixes by the same two reviewers:

- `stage`: a file and a folder of the same name, Windows device names (`CON`, `NUL`, `COM1`...), an `slk.toml` at
  any depth and an extra whose `from` leaves the repository are refused (ST3); a file at the `--out` path is an
  error, not a deleted file.
- `verify`: entries the platform rejected stay in the comparison; entries that name no file are a warning (VF14); `complete`
  needs at least one compared file and no missing, rejected, unhashed or unreadable entry.
- Drafts: the configured credit sentence must end at a sentence boundary to count as written; a generic credit
  sentence names at most a short subject.
- `slk config` reports each invalid user pattern (PD9); the lock file name matches in any case.

After a second re-check by both reviewers:

- `stage`: an `extra` reached through a link and then `..` (`inputs/../x`) is refused (ST1); a Windows device name in
  any folder of an upload name is refused; `--out` inside the step folder is refused.
- `verify`: `DECLARATION.json`, `server_written` and `absent` exempt the path they name, not a file of that name in
  any folder; a local file or folder that cannot be read is a warning (VF15) and the result is not complete; files
  `stage` would not copy (over 2 MiB) are not expected in the upload; a deeply nested answer is a usage error (exit
  2); `--write` uses a temporary file of its own.
- The lock file counts only at the path `[lock] file` names, as `stage` looks for it; its name is read the same in
  `check` and `stage` (any case, `\` as `/`), and a parent lock that clashes with a file is not added (ST3).
- `check` runs provenance over the files `stage` adds too (R13). Outside a repository an `extra`'s `from` stays
  inside the step's parent folder. Control characters in upload names are refused; `--out` may not be a link. A
  `null` or number as a hash in a map is PV7. `slk bogus --json` answers on standard error, not with an envelope
  without a command.

## 0.3.0

- A VS Code extension in `extension/` (its own [CHANGELOG](extension/CHANGELOG.md)): a view over `slk --json` with
  the workspace's step folders and their last result, the Problems panel, a status bar item, run on save (off by
  default), and commands for check, drafts, stage, verify (from a file or the clipboard), init and credit. It makes no
  network calls, stores no credentials and never uploads or submits. Install from the `.vsix`; not on a marketplace.
- `slk verify`: the step's own `slk.toml` in an upload, byte for byte, is now a note (VF10) rather than a VF6
  warning, and counts as matching; it is a warning (VF11) when it holds a sealed `[seal]` table or `[scan]` strings,
  which is why `stage` still leaves it out. A changed `slk.toml` in an upload is still an error (VF1).
- CI builds, lints and tests the extension (unit tests, and an integration test in VS Code on Windows and Ubuntu) and
  packages the `.vsix`.

## 0.2.0

- `slk verify ANSWER [FOLDER]`: checks an upload's JSON answer, or a `SHA256SUMS` list, against the local files. In a
  step folder it compares with what `stage` would upload (the lock file from a parent folder included). Changed,
  missing and rejected files are errors; the platform's own `DECLARATION.json`, byte-identical `.txt` copies of
  refused types and renames named in `[verify]` are notes; local files missing from the upload are warnings. A folder
  prefix on the listed paths is removed. `--write` saves a normalized `SHA256SUMS`.
- `slk init STEP`: starts a step folder with a commented `slk.toml`, a README with a status list, and a drafts file
  ending in the credit sentence. Never overwrites.
- `[seal] state = "opened"` keeps a seal's record in `slk.toml` and stops its scan; `[seal] allow` lets one known
  pattern hit through as a note, with a required reason (SL2, SL7, SL8).
- CK1 also counts the files `stage` would add (the lock file from a parent folder, `extra` files).
- One output contract: every command takes `--json` (now also `credit`, `config`, `verify`, `init`) and prints one
  object with `schema_version`, `command`, `version`, `ok`, `counts` and `findings`; exit codes 0, 1, 2 throughout. An
  `slk.toml` that does not parse, a missing file and `stage --out` into a non-empty folder now exit 2 with a message
  (they exited 1, some with a traceback). `stage --json` and `check --json` keep their earlier fields. Finding paths
  in JSON use forward slashes.
- The example step has a fictional `SHA256SUMS` for `slk verify`.

## 0.1.0

The first version prepared for public release.

- `slk check FOLDER`: personal-detail and key scan, sealed-output-kind scan, never-hand-in files, refused file types,
  size and count limits, lock file, and a provenance pass (recorded code, input and commit hashes against the files;
  required keys, plain or dotted). On a step folder it checks what `stage` would hand in.
- `slk stage STEP`: builds the clean upload folder from the step's `slk.toml`, adds the lock file from a parent folder
  when needed, and checks the result.
- `slk check --text` and `slk check --drafts`: outgoing texts, and the hand-in drafts' credit sentence and voice.
- `slk credit`: the credit sentence from the nearest `[credit]` table.
- `slk config [--init]`: a per-user config outside every repository for personal scan patterns
  (`%APPDATA%\slk\config.toml`, `~/.config/slk/config.toml`, or `SLK_CONFIG`), and a `[scan]` table in `slk.toml`
  (`[personal]` is still read).
- Built-in detectors are generic: home paths, default machine names (Windows, Windows Server, macOS), email
  addresses, and common key and token shapes; this machine's name and the login name are added at run time.
- One pruned, top-down walk: virtualenvs, `.git` and caches are never entered, links never followed, unreadable
  entries reported rather than fatal.
- A fictional example step folder (`examples/example-step/`) for the quickstart and the tests.
- Tests run with `python -m unittest`; CI on Windows and Ubuntu, Python 3.11 to 3.14.
