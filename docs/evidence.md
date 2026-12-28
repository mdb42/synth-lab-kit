# Evidence: the problems the kit answers

Each item is a problem met while contributing to a Synthesis Lab ledger (December 2026), stated generically: no
values, step contents or conversations. E-items came from the first contributions, made before the kit existed;
R-items came from using the kit on real hand-ins. Status: **built**, **planned** (in [design.md](design.md)), or
**idea**.

## Before the kit

| # | Problem | Kit answer | Status |
|---|---|---|---|
| E1 | A hand-in listed values from which a sealed reading could have been computed. | Sealed-output-kind scan; a reminder that derived values need a question asked by hand. | built (scan), by hand (derived values) |
| E2 | Personal details (machine names, home paths) can slip into logs and environment records. | Personal-detail scan with line-level findings. | built |
| E3 | Uploaded files' hashes were compared by hand. | `stage`, then `verify` on the returned list. | built |
| E4 | Caches and stray files had to be left out and the lock file put in, from a checklist. | Staging rules from a per-step manifest. | built |
| E5 | A replay in a clean, no-network sandbox can differ from the local run, and the difference shows only after hand-in. | Local replay before hand-in. | planned |
| E6 | Findings about a source were asked to be phrased as questions, not verdicts. | Note linter; HR2 and HR3 hints in `check --drafts` (0.4.0). | built (hints), planned (linter) |
| E7 | The hand-in texts have length limits and required parts. | Drafts check. | built (credit, voice; lengths and aiModels in 0.4.0) |
| E8 | Contribution conversations needed keeping verbatim for the contributor's records. | Inbox that keeps each message. | idea (extension) |
| E9 | A newcomer must gather a step's plan, gates, planted errors and house rules from several reads. | Step briefing (extension); `slk init` for the folder layout. | built (`init`), planned (briefing) |
| E10 | An output's recorded code hashes went stale after a module was edited, caught just before upload. A reference script also recorded the machine name. | Provenance pass: recorded hashes against the files, required keys present. | built |
| E11 | The same sealed value can appear in a README or a message as well as in the data. | Seal scan over every staged file and every outgoing text. | built |
| E12 | A review round went to wording conventions and to two claims of absence that the plan or the authors' repository contradicted. | Note linter for absence claims and loose wording. | planned |
| E13 | Long runs started the wrong way failed at their first import while the wrapper reported success; written replay commands were wrong until fixed. | `replay` runs the written commands in a clean copy. | planned |
| E14 | AI usage cost: long sessions re-read their own history and the same sources. | A per-step state file so a fresh session resumes cheaply; a source text cache. | idea |
| E15 | Reading ledger data through a connector took several tries while learning its arguments and result shapes. | A typed read-only client in the extension. | idea (extension) |
| E16 | A step's plan changed between reading and hand-in, and was compared by hand. | Plan-drift check. | idea |
| E17 | Revisions: carried-over files and unchanged numbers were checked with one-off diffs. | `verify` over the full list; `diff-outputs`. | built (`verify`), idea (`diff-outputs`) |
| E18 | The personal-detail pattern list was retyped per upload and drifted. | One configured list: the user config. | built |
| E19 | The lock-file rule did not fit a standard-library-only step, and nothing recorded why. | `lock.required = false` with a required reason. | built |
| E20 | Briefs for independent second checks were written by hand each time. | `review-pack`. | idea |
| E21 | Page references and quotes in drafts were wrong until checked against the sources. | `quotes` against a local source cache. | idea |
| E22 | Files the contributor must not read (seeded results) sat in the workspace. | A warning when such files are present; excluded from packs. | idea |
| E23 | Status records were updated by hand after every state change; one summary undersold a second check's changes. | Status proposed from the contribution's state. | idea (extension) |
| E24 | News was found by asking; the connector sometimes needed a manual refresh after new tools shipped. | Inbox badge; notice when an announced tool is missing. | idea (extension) |
| E25 | Review notes were answered one by one without a tracker. | Review-round view; `note` checks that the changes text covers every open item. | planned |
| E26 | Credit wording and voice in hand-in texts needed corrections. | `check --drafts`: credit sentence word for word and last, no "I" or "you" in the note. | built |
| E27 | Setting up the environment on Windows (WSL, PATH, PDF tools) took several steps; replay versions differed from the pinned ones. | `doctor`. | idea |
| E28 | Upload links expire and were pasted into long commands. | `stage` prints the folder to upload. | built |

## From real use of the kit

| # | Problem | What changed | Status |
|---|---|---|---|
| R1 | Forbidden JSON keys were also matched in scripts that only name them. | Keys are looked for in `.json` files only. | fixed |
| R2 | `check` and `stage` crashed on Windows on a WSL-made virtualenv's Linux symlinks. | One pruned walk: never-hand-in folders are not entered, links never followed, unreadable entries reported. | fixed |
| R3 | The walk entered a large virtualenv: slow, and one finding per file. | The same walk; `check` on a step folder applies `stage`'s rules. | fixed |
| R4 | Outputs without provenance passed silently when the manifest named the outputs. | Once `outputs` is set, every match is held to the required keys. | fixed |
| R5 | `check --text` did not use the step's manifest, so seal patterns were not applied to a note. | The nearest `slk.toml` is used, and named (MF0). | fixed |
| R6 | A second-check log was edited by hand to remove lines with a home path; nothing could tell. | Caught by reading; rerun unedited. `replay` would compare regenerated logs. | planned |
| R7 | One hand-in (contribution 9) was made before R4's fix, so a second-check output lacks provenance keys; the fixed check now warns on it. A tool warns only on what it was told to look for. | Kept as a record; later outputs meet the same rule. | noted |
| R8 | `check` and `stage` reported different file counts (the lock file and `extra` files are added only at staging). | CK1 counts the files `stage` would add. | fixed |
| R9 | `sha256sum -c` on the returned list reports a server-written file, and a staged-only file when run in the step folder. | `verify` computes the staged set from a step folder; server-written files are a note. | fixed |
| R10 | A superseded run's output recorded the hash of an older script. | The old script was kept beside the run; `stage` could suggest this. | idea |
| R11 | A second check found a line of code using a number the declared choices said would only be transcribed. No tool compares code with the declaration. | Only a reader can; SL0 says so. | noted |
| R12 | A sealed step's manifest has no "opened" state, so after the opening the seal table had to be deleted. | `[seal] state = "opened"` keeping the record. | fixed |
| R13 | An input from a sibling step was copied in with `extra`, but `check` before staging did not follow it. | `check` follows `extra`, provenance included (0.3.1); a replay path for it is still open. | fixed |
| R14 | Main and second-check outputs record provenance under different key names; `required` is one list. | Required keys per output pattern. | planned |
| R15 | Hashes of local-only sources were reported as inputs not in the folder. | Keep source hashes apart from input hashes. | planned |
| R16 | A seal pattern matched an unrelated reading, and the only way through was to drop the whole seal table. | `[seal] allow` for a file and line text, with a required reason. | fixed |
| R17 | A home path in a kept crash log was redacted by hand. | `slk redact` writing a recorded, repeatable copy. | idea |
| R18 | The wrong field of the upload answer was saved as the checksum list. | `verify` reads the answer itself. | fixed |
| R19 | A reviewer read the manifest's required keys as top-level keys. | A dotted key is a path from the top level; plain keys match anywhere. | fixed |
| R20 | Hand-in texts needed wording fixes for the credit sentence and voice twice. | `check --drafts` and `slk credit`. | fixed |
| R21 | The personal patterns were specific to one machine. | Generic built-in detectors; personal strings in a user config. | fixed |
| R22 | An upload refused one file for its type; the file was renamed and the folder sent again. Nothing compared the refusal with the local list. | `verify` reports rejected files as errors. | fixed |
| R23 | The platform refuses some text types, so files went up as byte-identical copies named `*.txt`; `sha256sum -c` then reported them as missing. | `verify` recognises a `.txt` copy with the local file's hash, and `[verify] renamed` names other renames. | fixed (`verify`), idea (`stage` making the copies) |
| R24 | One step kept a checksum list per upload under its own name; after later edits the older lists fail by design, and the step's exclusions had to list each one. | `verify --write FILE`; checksum lists are never counted as local files; `init` excludes them. | fixed |
| R25 | Two revision uploads included the step's `slk.toml` on purpose (it records the provenance keys and exclusions for reviewers); `verify` warned (VF6) each time, though nothing was wrong. About half of the step manifests in use held a `[seal]` table, which must not be published. | `stage` still leaves `slk.toml` out; `verify` notes an uploaded one that matches (VF10), and warns when it holds a sealed `[seal]` table or `[scan]` strings (VF11). | fixed |

## From cold starts

Two newcomers (a fresh AI agent of one model family and one of another) each made a mock contribution with the kit,
learning only from its documentation, on 2026-12-24. Their friction, stated generically:

| # | Problem | What changed | Status |
|---|---|---|---|
| C1 | The README says to put a handle in the user config, and the credit sentence that `check --drafts` requires holds that handle, so the required sentence itself was a PD1 error. | Hits inside the required credit sentence, in the aiUse, are not reported; the same string elsewhere still is. | fixed |
| C2 | The upload answer was described in a parenthesis and never shown; a newcomer guessed its shape and a prefix of two folders, and only the first folder was removed, so every file was reported missing. | `examples/example-upload-answer.json` in the platform's shape (checked against real answers, whose manifest paths are already relative); for a list that carries a prefix, the whole common folder prefix is removed, folder by folder; the rule is written out in usage.md. | fixed |
| C3 | `verify --write` wrote the checksum list after a failed verify, over the step's earlier list; the output said only that it wrote it. | It still writes (the list is the platform's), and says so in the text and as `written_with_errors` in the JSON. | fixed |
| C4 | An upload missing a file that would be handed in was a warning, exit 0; a script trusting the exit code (and the README, which said missing files are errors) would accept an incomplete upload. | VF6 is an error; the other half of the old VF6 (an uploaded file `stage` leaves out) is the warning VF16. | fixed |
| C5 | `slk check` on a staged folder failed LK1 with advice to edit `slk.toml`, which a staged folder never has, while `stage`'s own check of the same files passed. | Without an `slk.toml`, LK1 says to give `--manifest STEP/slk.toml` (and that `stage` already checks it so). | fixed |
| C6 | `check` said a step was ready to hand in while its declared output did not exist yet and the README and drafts were still `init`'s templates. | Warnings for a `[provenance] outputs` pattern that matches no file (PV8) and for `<...>` gaps left from the templates (IN1). | fixed |
| C7 | `init`'s templates used terms no document explained (the plan snapshot file, a script committed before its first run, planted errors); the drafts template's credit line could only be filled with an approval the newcomer had not given; the first-contribution guide named a platform tool for declaring choices while the kit's template said a docstring, and the two read as alternatives. | The terms explained in usage.md; a commented `[credit]` example that assumes nothing; both records of the choices described as one process. | fixed |
| C8 | An offline install failed: the README said there were no dependencies, but building the package needs `setuptools>=77` from the index. | Runtime (none) and build requirements stated apart, with the run-in-place commands for bash and PowerShell. | fixed |
| C9 | The docs sent readers into the source for the `slk.toml` keys; the quickstart counted "four checks" over five commands; the hand-in recipe changed working folder between commands; CK1's counts did not add up to the folder's files (the manifest is in neither); the extension's README offered a download that does not exist. | Every key in usage.md with type and default; the quickstart's wording; a hand-in from scratch, run from one folder; CK1 says `slk.toml` is not counted; "build" only. | fixed |

## From the platform's published rules

In December 2026 the platform began stating its contributor rules in its connector's tool descriptions: the upload,
the declaration, the hand-in, the intake checks, the replay sandbox, the leases and the house rules. Each item is a
place where the kit disagreed with them, was out of date, or could check a stated rule before the upload.

| # | Problem | What changed | Status |
|---|---|---|---|
| P1 | The kit's size limits were its own reading of unpublished limits (2 MiB, 20 MiB, 60 files). The platform now states "2 MB a file and 20 MB in all" and 60 files per request, without saying which megabyte. Its accepted kinds are stated as text, code, JSON, CSV, YAML, Markdown and notebooks; the kit refused binaries and non-UTF-8 text but said nothing of other text kinds, some of which the platform had refused (R23). | SZ4 warns between the decimal and binary readings; SZ3 says to send the rest in another request; TY2 warns on a text file of another kind. | fixed |
| P2 | The platform asks that `DECLARATION.json` never be uploaded (it writes its own). The kit treated it as server-written in `verify` only; `stage` would have copied a local one. | `stage` leaves it out; an `extra` may not take its name; DC1 on any other folder. | fixed |
| P3 | Whether a hand-in counts as declared first depends on the first upload of any results file, and results are anything not code or configuration: a README or transcribed inputs uploaded before the declaration count. The kit's templates said "before the first run", which is not the same moment. | DC0 lists the results files to hand in; usage.md, how-to-help.md and `init`'s status list say "before the first upload of any results file". | fixed |
| P4 | The intake's files check asks that code, environment, outputs and a log are all present; the kit checked the lock file only. | FL1 (warning, the kit's reading) on a hand-in with code. | fixed |
| P5 | A hand-in with code is replayed when it carries a `replay.yaml`, and the intake checks that it is well formed; the kit did not know the file. | RP0-RP3: form, key names, a `run`, the files it names; what is not published is said. `init`'s README names it. | fixed |
| P6 | The hand-in fields have stated limits (aiUse 20-4000, note 4000, changed 2000, aiModels at most 8 entries with five roles and an independence rule, submissionId's form). The kit's drafts template wrote `aiModels` as a list of names, and its example used that shape. | HF1-HF6 in `check --drafts`; the example and the template in the platform's shape. | fixed |
| P7 | The house rules ask that a finding in published work be a question, and define "resolved" (E6). | HR2 and HR3 as notes. | fixed (hints) |
| P8 | Leases now run 30 minutes on the platform or 4 hours externally, with renewals, and the lease's model family is checked against aiModels; how-to-help.md spoke only of "a timer". | Documented in usage.md and how-to-help.md; not checked (the kit does not read the platform). | documented |
| P9 | The ledger owner published the `replay.yaml` format (December 2026): `python` (3.9-3.13), `requirements` (every package pinned as `name==version`), `run` (one command on one line), `inputs`, `outputs` (a `.json` file of decimal strings), optional `gpu` and `timeout_seconds` (30 s to 4 h, default 600), at the top of the hand-in folder. The platform's tool description had listed `tests` and `plants`, which it has since corrected; the kit had followed that list. | RP2 knows the published keys and which are required; RP4 checks each value's form and the requirements file's pins; RP3 checks `inputs`; a `replay.yaml` below the top is a warning. | fixed |

What worked as meant, across these uses: the personal-detail scan caught home paths in second-check output and a crash
log before upload; the provenance pass confirmed recorded hashes on every output it was given; per-step lock files and
the root lock were handled; PDFs and local-only sources were always left out.
