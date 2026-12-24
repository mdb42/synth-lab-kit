# Triage of the 2026-12-19 cross-family review

Two reviewers from other model families read 0.3.0 (`main` at `0cd5f5e`) in an isolated copy, with the same neutral
prompt ([prompt.md](prompt.md)) and no earlier conclusions:

- **C**: [Codex CLI, gpt-6.3-astra](2026-12-19-codex.md): 3 blocking, 15 major, 9 minor (C-R1 to C-R27).
- **A**: [Antigravity, Gemini 4 Neon (XHigh)](2026-12-19-antigravity.md): 7 blocking, 11 major, 6 minor (A-R1 to
  A-R24).

Claude Opus 5.5 checked each finding against the source (and, where it could be run, by a regression test) and made
the fixes in 0.3.1. Verdicts: **confirmed** (fixed unless stated), **partly confirmed**,
**not confirmed**, **won't fix** (with the reason). Severities are the reviewers'; where they differ, the higher is
listed. Tests are in `tests/test_hardening.py` unless named; extension tests in `extension/test/unit/`.

## Blocking

| Finding | Verdict | What was done |
|---|---|---|
| C-R1, A-R3: default stage folder is shared, predictable and deleted with `rmtree` | confirmed | A new `mkdtemp` folder per run (`slk-stage-<step>-<random>`, mode 0700 on POSIX); nothing existing is deleted. `DefaultStageFolder`. |
| C-R2, A-R1: `extra` `as` and `[lock] file` can write outside the staged folder; `from`, lock lookup follow links | confirmed | Upload names checked before any copy (relative, no `..`, no drive or root, no never-hand-in folder, not `slk.toml`, not a refused type, no collision): ST3, nothing copied. Extras and lock files that are links are not followed (ST1). Lock lookup stops at the repository root, and outside one never reaches the home folder or a drive root. `ExtraDestinations`, `Links`. |
| C-R3, A-R2: `verify` reads paths from the answer outside the folder; extension places diagnostics anywhere; newline injection into `--write` | confirmed | Absolute, `..`, drive and line-break paths are VF12 and never looked up; the step-folder fallback and `[verify] renamed` require the resolved path inside the folder; hashes must be SHA-256; `--write` writes only valid lines. The extension places findings only inside the step (or on the checked file). `VerifyContainment`, `VerifyCompleteness`, `mapping.test.ts`. |
| A-R4: one `[seal] allow` downgrades every seal hit on its line | confirmed | Each hit needs an allowance whose `match` text covers it; another value on the line is SL1. `SealAllowancePerHit`. (Also C-R13, major.) |
| A-R5: bare `python` / `git` can run from the current folder on Windows | confirmed | The extension resolves a bare interpreter on `PATH` only (absolute entries); `slk` runs `git` by its absolute `PATH` location. `resolveInterpreter` tests, `test_git_is_found_on_path_only`. |
| A-R6: workspace settings can choose the interpreter and `PYTHONPATH` | confirmed | `synthLab.pythonPath` and `synthLab.kitPath` are scope `machine` (user settings only). The integration test now sets them in a user-data folder and puts a bogus `pythonPath` in the workspace settings, which must be ignored (it passes). |
| A-R7: unreadable files crash commands or show as "not UTF-8"; `check` on a step drops EX2 | confirmed | Unreadable files are EX2; filesystem errors exit 2 with the envelope; copy failures are ST4; step-folder checks keep the walk's EX2. `Failures`, `SecondReviewer`. |

## Major

| Finding | Verdict | What was done |
|---|---|---|
| C-R4: links followed for lock, extras, `--out` | partly confirmed | Lock and extras: fixed (see C-R2). `--out` reached through a link the user typed: won't fix, the user names that folder; it must still be new or empty. |
| C-R5, A-R14(5): `check` does not check what `stage` adds | confirmed | `check` on a step folder scans extras and a parent lock file under their upload names, and reports ST1/ST3; no false EX0 when every file comes from extras. `CheckSeesWhatStageAdds`. |
| C-R6: destination collisions make `stage` and `verify` disagree | confirmed | Collisions refused (ST3), case-insensitively; `handin_set` uses the same rule as `stage`. `ExtraDestinations`. |
| C-R7: `verify` says "matches" without comparing | confirmed | Unhashed or invalid hashes are VF13 (warning) and never counted as matching; "matches" and the new JSON `complete` only when every file was compared and nothing is missing. |
| C-R8: `verify --write` can overwrite its input; invalid lines | confirmed | Refuses its own input and links; only valid lines are written. |
| C-R9: extension accepts incomplete or contradictory JSON | confirmed | A result needs `command` (matching the command run) and `findings`, and exit code, `ok` and counts must agree; else a failure. `envelope.test.ts`. |
| C-R10: inherited `PYTHONPATH`, relative interpreter | confirmed | `PYTHONPATH`, `PYTHONHOME`, `PYTHONSTARTUP` and related variables are dropped; a relative interpreter path resolves against the workspace folder; a bare name on `PATH` only. README narrowed. |
| C-R11: filesystem failures break the JSON contract | confirmed | `OSError` caught at the top (exit 2, envelope); `stage --out` onto a file is a usage problem; hashing and copying handle their own errors. |
| C-R12, A-R11: wrong TOML types silently change rules or crash | confirmed | `slk.toml`, `[credit]` and the user config are type-checked; wrong types exit 2 (user config: PD9). `ManifestTypes`. |
| C-R13: allowances suppress unrelated hits | confirmed | See A-R4. The file match's suffix rule (`README.md` also covers `sub/README.md`) is kept on purpose: findings name files relative to different roots (step and staged folder). |
| C-R14, A-R10: provenance ignores malformed or upper-case hashes; code hash beside `file` | confirmed | Upper case compared; non-SHA-256 values are PV7; a code hash beside a `file` naming a non-code file is still a code hash; `script_sha256_at_start` and similar count. `Provenance`, `SecondReviewer`. |
| C-R15: `init` through a junction in the workspace writes outside the folder shown | won't fix | The junction is the user's own layout and the files land where it points, as the shell would put them; `init` never overwrites. |
| C-R16: huge files copied and read whole | confirmed | Size checked before reading or copying; oversized files are not copied (SZ1) and hashed in blocks. `Sizes`. |
| C-R17: VF10 ignores `[scan] allow`; `SLK.TOML` case; nested manifests | confirmed | VF11 covers `allow` strings; the manifest is left out in any case; other steps' `slk.toml` are listed as left out. |
| C-R18: privacy and network claims too broad | confirmed | README and extension README now say what is read and run (`git`), that staged copies stay on disk, and invalid patterns are shown shortened (PD9). |
| A-R8: a `[scan] allow` string hides any name contained in it, anywhere | confirmed | Allowed only where the hit lies inside an occurrence of the allowed string on that line (or holds it). |
| A-R9: `python` missing on macOS and Linux; Python < 3.11 message | confirmed | Default `python3` outside Windows; "Unknown option: -P" becomes a clear message; CI runs the Python tests on macOS. |
| A-R12: byte-order marks, console code page, `git` encoding | confirmed | Inputs decoded as UTF-8 with an optional BOM, standard input read as bytes; `git` output decoded as UTF-8 with `core.quotepath=false`; standard output never fails on an unencodable path. |
| A-R13: credit `{subject}` too greedy or too strict; names without word boundaries; headings in code fences | partly confirmed | The configured sentence is matched word for word first; another subject may be up to six words without a full stop (a subject at the very end with trailing text and no full stop is still ambiguous: then CR1); names match as whole words; fenced code is skipped. `CreditSubject`, `SecondReviewer`. |
| A-R14: lock in a subfolder, `--out` a file, `include` misses unlisted, nested `slk.toml`, `check` claim | confirmed | All five fixed (see above); the README claim now matches. |
| A-R15: never-hand-in names case-sensitive on Linux; globs differ by OS; case-only names in `verify` | confirmed | Never-hand-in names in any case; globs `fnmatchcase` with `\` read as `/`; a name differing only in case is VF2. |
| A-R16: diagnostics on folders; stale diagnostics | confirmed | Only files get diagnostics; failed runs and removed steps clear theirs. (Also C-R19.) |
| A-R17: `verify` source path, stdin `-` as a file, unwritable paths, `init` dangling link, mixed `check` modes | partly confirmed | Source is relative to the checked folder or the answer's name; stdin findings have no file; write errors exit 2; `init` uses `lexists` and removes partial output; `check` takes one mode. `--manifest` for `[credit]`: won't fix, the credit lookup is documented as its own walk. |
| A-R18, C-R27: test and platform gaps | partly confirmed | Regression tests for every fix above (39 in `tests/test_hardening.py`, 10 more extension unit tests), macOS in CI. A Restricted Mode integration test: won't fix; `untrustedWorkspaces.supported: false` is enforced by VS Code itself. Windows junction tests: not added (CI runners cannot create them without extra setup); the walk's reparse-tag check is unchanged. |

## Minor

| Finding | Verdict | What was done |
|---|---|---|
| C-R19 | confirmed | See A-R16. |
| C-R20 | confirmed | See A-R12. |
| C-R21 | confirmed | See A-R17. |
| C-R22 | confirmed | See A-R13. |
| C-R23, A-R20: a step name starting with `-` is read as an option | confirmed | `--json` goes right after the command and the name after `--`. |
| C-R24, A-R19: timeout message says 0 s | confirmed | Fixed. |
| C-R25: any name ending in `SHA256SUMS` is a checksum list | confirmed | Only `SHA256SUMS` and `*-SHA256SUMS`, as documented. |
| C-R26: MiB limits shown as MB | confirmed | Messages in MiB; the docs say the platform's exact limits are not published. |
| A-R21: unhashed renamed file counted; `seal_state` typo; `slk config` misses invalid patterns | confirmed | All three fixed. |
| A-R22: SL9 only when text is scanned; duplicate findings in `--text`; reads before size; login-name rule undocumented | confirmed | SL9 once per run from the manifest; `--text`/`--drafts` deduplicated; size first; README documents the four-character and generic-name rule. |
| A-R23: negative counts; drafts file not watched; `~` in `kitPath`; line break in a step name | confirmed | All fixed. A change of `synthLab.showNotes` applies at the next run: won't fix. |
| A-R24: changelogs "(unreleased)"; "rule 8"; "Claude" in CR4; named addressee in the proposal | partly confirmed | "rule 8" and "Claude" removed. Dating the release and whether `docs/proposal.md` is published as written were left to the owner (decided before release: published, with the contributor unnamed). |

## Not found by either reviewer, done in the same release

- The walk and the extension's step search skip `.vscode-test`, `.hypothesis`, `.eggs`, `*.egg-info`, `.direnv`,
  `.hg` and `.svn` (`tests/test_walk.py`).

## Re-check

The same two tools re-read the fixed tree (`phase-4` at `8c7236a`, without `docs/reviews`, plus the code diff since
0.3.0) with a second neutral prompt ([recheck-prompt.md](recheck-prompt.md)), not told the earlier findings:
[Codex](2026-12-19-codex-recheck.md) (3 blocking, 13 major, 6 minor, 6 documentation) and
[Antigravity](2026-12-19-antigravity-recheck.md) (2 blocking, 9 major, 4 minor). Both held the release. Fixes are in
the same 0.3.1; tests in `tests/test_hardening.py` (`Recheck`, `RecheckSecond`) and `extension/test/unit/`.

| Finding | Verdict | What was done |
|---|---|---|
| C B01, A F2, A F9: an interpreter name not found on `PATH` was still handed to `spawn` (Windows searches the step folder first); quoted `PATH` entries, `~`, execute bit | confirmed (blocking) | `resolveInterpreter` returns nothing unless it finds a file; the run stops with a message. Quotes stripped, `PATHEXT` used, `~` expanded, X_OK on POSIX. |
| C B02, A F13: a file and a folder of the same name, an `slk.toml` below the root, Windows device names as upload names | confirmed (blocking) | ST3 for each; `stage` drops EX0 when it copied something. |
| C B03: `complete` could be true with nothing compared | confirmed (blocking) | `complete` needs at least one compared file and no VF6, VF8, VF13, VF14 or error. |
| A F1, C M02: a rejected entry with an unsafe path was dropped silently | confirmed (blocking) | Kept as a VF12 `outside` row. |
| C M01, A F4: unsafe paths checked before the common prefix was removed | confirmed | Checked again after stripping. |
| C M03: unreadable answer entries discarded | confirmed | VF14 (warning; `complete` is then false). |
| C M04, A F3: links in a parent folder of `from` or the lock file | confirmed | Every component is checked (`_through_link`); `from` must stay inside the repository (or below the home folder outside one). |
| C M05: `from = "slk.toml"` under another name | confirmed | ST3. |
| C M06: case-sensitive stage globs could stop excluding `Private/` on Windows | confirmed | One matcher for every glob (stage, seal allow, provenance outputs, verify), case-insensitive on every OS, `\` read as `/` (also A F14, C D03). |
| C M07, A F5: `check` and `stage` differ on added files | partly confirmed | Size totals (SZ2, SZ3) now count extras and the lock file. Provenance over extras was left to `stage` here; it was added to `check` after the second re-check (below). |
| C M08, A F7: oversized JSON read whole by provenance; verify hashed whole files | confirmed | PV6 over the size limit; hashes streamed. One unreadable local file in `verify` still ends the run with exit 2 and an envelope (A F7, part), not a per-file finding. |
| C M09: `init` from the extension through a linked folder | confirmed | The extension checks the real path stays in the workspace. The CLI still takes any path it is given, by design. |
| C M10: `--write` through a hard link | confirmed | Temporary file in the same folder, then `os.replace`. |
| C M11: `##` with spaces, deep JSON, huge regex repeats gave tracebacks | confirmed | Each handled with an envelope and exit 1 or 2. |
| C M12: warning and note counts not checked | confirmed | All three counts and `ok` must agree with the findings. |
| C M13: a manifest's own regex can backtrack for long | won't fix | The patterns come from the contributor's own `slk.toml`; Python `re` has no time bound, and a subprocess per pattern is out of scope. Noted in `docs/usage.md`. |
| A F6: `git` lookup quoting, execute bit, empty `PATHEXT` | confirmed | As for the interpreter. |
| A F8: case-only name differences missed on case-insensitive disks | confirmed | Exact-case lookup; a case-only difference is VF2. |
| A F10, C N03: diagnostics of `STEP-2` cleared with `STEP`; a removed step kept its diagnostics; a deleted drafts file | confirmed | Prefix match on a path separator; cleared on removal and on delete. |
| A F11, C D01, D02, D04, D05: documentation behind the code | confirmed | `docs/usage.md` (argparse errors in JSON, `complete`, `outside`, per-hit allow), README (which findings quote text), extension README (the Python extension's choice can come from the workspace), docstrings. |
| A F12, C N04: non-string or upper-case hashes in provenance | confirmed | PV7; HEX40 any case. |
| A F15: `lexists` in `config --init`, duplicate PD9, `..notes.md`, empty base, `PYTHONINSPECT` | confirmed | All five fixed. |
| C N01: a folder named `--json` | confirmed | `--json` goes right after the command; only arguments before `--` are searched. |
| C N02: lexical containment in the extension | confirmed | Real-path option in `within`. |
| C N05: the credit sentence matched as a prefix | confirmed | The configured sentence must end at a sentence boundary; a generic one names at most six words. |
| C N06: `init` rollback overclaimed | confirmed | Rollback reports any file it could not remove. |
| C D06: `TRIAGE.md` missing from the release tree | not confirmed | It is in the repository; the review copy left `docs/reviews` out on purpose. |

## Second re-check

Both re-checks found blocking defects, so the same two tools read the tree again after the fixes above (`phase-4` at
`6896e82`, the same prompt, the diff since `8c7236a`): [Codex](2026-12-19-codex-recheck-2.md) (1 blocking, 8 major,
5 minor) and [Antigravity](2026-12-19-antigravity-recheck-2.md) (2 blocking, 6 major, 6 minor). Both found the same
blocking bypass independently. Tests: `RecheckThird`, `RecheckFourth` and `Recheck.test_extra_through_a_link_then_dotdot_is_not_followed`
in `tests/test_hardening.py`; extension unit tests.

| Finding | Verdict | What was done |
|---|---|---|
| C B01, A B2: an `extra` `from = "inputs/../x"` with `inputs` a link: the checks normalised `..` away, the copy followed the link (POSIX) | confirmed (blocking) | The path is resolved as written and must equal its lexical form; ST1. The test fails on the old code under Linux. |
| A B1: the fake `git` in a test had no execute bit, so Linux and macOS CI failed | confirmed (blocking) | Already seen in CI run 50477687054 and fixed before the re-check finished. |
| C M01: `DECLARATION.json` exempted that name in any folder | confirmed (regression) | Exemptions in `verify` name paths, not file names. |
| C M02: an unreadable local folder did not stop `complete` | confirmed | VF15 (warning), `complete` false. |
| C M03, A M1: `check` ran provenance only over the folder's own files | confirmed | Provenance now sees the files `stage` adds, under their upload names (also closes C M07 / A F5 of the first re-check, and R13 in full). |
| C M04: files `stage` would not copy (over 2 MiB) were expected in the upload | confirmed | Left out of `verify`'s step-folder list. A refused extra still only shows in `check` (ST1, ST3). |
| C M05, A M6: `--write` removed a temporary file it had not made | confirmed (regression) | `mkstemp`; only its own file is removed. |
| C M06: a deeply nested answer gave a traceback | confirmed | Usage error, exit 2 with the envelope. |
| C M07: findings `[null, {}]` were dropped and the result shown clean | confirmed | A result needs well-formed findings, counts and `ok` (`strictProblem`); the lenient reading stays for exit-2 messages. |
| C M08: `init` from a linked folder in the explorer could write outside the workspace | confirmed | Checked against the workspace folder's real path. |
| A M2: `slk bogus --json` printed an envelope with an empty command | confirmed | Standard error when no command is named; docs agree. |
| A M3: outside a repository an `extra` could reach the top of the drive (`/mnt`, `/home`) | confirmed | Outside a repository, `from` stays inside the step's parent folder. |
| A M4: lock name case and `\\` handled differently in `check` and `stage`; a parent lock that clashes with a file | confirmed | One normalised name, compared in any case; a clash is ST3 and the lock is not added. |
| A M5: the extension said "no errors" for an incomplete verify | confirmed | A warning that the upload is not confirmed. |
| C N01, A N1: device names in a folder of an upload name; control characters | confirmed | Every component checked; control characters refused. |
| C N02: `--out` inside the step was picked up by the next stage | confirmed | Refused. |
| C N03: a lock file in a subfolder satisfied LK1 | confirmed | Only the path `[lock] file` names counts. |
| C N04: removing a parent step cleared a nested step's drafts results | confirmed | Only the removed step's own drafts file. |
| C N05, A N6: documentation (VF14 level, interpreter claim in `design.md`, R13, `complete`) | confirmed | VF14 is a warning everywhere; `design.md` qualifies the Python extension's choice; R13 fixed in full. Selected files named `NUL.txt` on Linux are not refused (C N01, part): a Windows limit, not a hand-in problem. |
| A N2: `null` or numbers as hashes in a map skipped PV7 | confirmed | PV7. |
| A N3: `..archive` refused by the init check | confirmed | Separator-aware test, as in `mapping.ts`. |
| A N4: unknown levels now fail a result | confirmed, kept | Intended: a result must be readable in full to be shown clean. `design.md` now says so. |
| A N5: `stage --out` through a link | confirmed | Refused. |

No blocking finding is left open after this round; no third round was run. The full test runs after these fixes:
Python on Windows and Linux (WSL, symlink tests included), extension unit and integration tests on Windows, and CI.
