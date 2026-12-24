# Re-check 3: Codex CLI, second round

- Tool: OpenAI Codex CLI 0.179.0-alpha.5.1, `codex exec --sandbox read-only`
- Model: gpt-6.3-astra (as reported by the CLI), reasoning effort medium
- Started: 2026-12-19T10:43:46Z (UTC)
- Input: `git archive` of `phase-4` at 6896e82 (after the first re-check's fixes) without `docs/reviews`, plus `REVIEW-DIFF.patch` (the changes since 8c7236a), in an isolated folder outside any repository (`<scratch>/kit-recheck2b`)
- Prompt: [recheck-prompt.md](recheck-prompt.md), unchanged, sha256 `7c5369e4f9deb14001cbb030c184ba4d8b33cf67bcfdc3b06ebbbb1735159204`
- Triage: [TRIAGE.md](TRIAGE.md#second-re-check)

The review below is verbatim.

---

# Release review — `slk` 0.3.1

**Verdict: hold the release.** I found one blocking defect, eight major defects and five minor defects. Several are incomplete fixes or regressions in `REVIEW-DIFF.patch`.

I reviewed the supplied source, patch, tests, documentation and CI configuration statically. I did not modify files, execute the project, run tests or perform a build. The failure scenarios below are derived from the source.

## Blocking

### B01 — Extra files can escape the repository through a symlink followed by `..`

**Severity:** blocking  
**Location:** `src/slk/stage.py:177–190,206–214`  
**Patch status:** Incomplete security fix.

The repository boundary check and `_through_link()` both normalize the path with `os.path.normpath()` before resolving symlinks. The actual source is constructed separately from the original, unnormalized path. These operations can identify different files on POSIX systems.

**Failure scenario:** A step contains a directory symlink `inputs` pointing to an external directory. An extra specifies `from = "inputs/../private.txt"`. A harmless `private.txt` also exists in the step.

The validation examines the harmless local file because normalization removes `inputs/..`. The actual filesystem lookup follows `inputs` first and then moves to its target's parent. The external file can therefore be copied into the upload folder. No concurrent filesystem modification is required.

The same selection code is used by `check` and `verify`.

**Suggested fix:** Validate the original path component by component, refusing symlinks and junctions before traversing them. Check the final resolved source against the repository boundary and use that exact validated path for subsequent operations. Add a regression test combining a linked directory, `..` and a valid local decoy file.

The existing linked-folder test in `tests/test_hardening.py:491–500` covers a straightforward link but misses this combination.

## Major

### M01 — `verify` silently exempts unexpected uploaded files

**Severity:** major  
**Location:** `src/slk/verify.py:270–271,369–377,417–418`; `src/slk/checks.py:95–107`  
**Patch status:** Regression.

The patch replaces verification's path-specific matching with the shared staging glob matcher. That matcher also compares the basename and ignores case.

**Failure scenario:** An upload contains a correctly hashed `run.py` and an unexpected `private/DECLARATION.json`. There is no corresponding local declaration file. The unexpected nested file is classified as platform-written solely because its basename matches `DECLARATION.json`. Verification can return `complete: true`.

Likewise, an exemption for `redacted.json` now exempts files with that basename anywhere in the upload.

**Suggested fix:** Use separate verification matching semantics. Match exact normalized upload paths for literal exemptions, preserve case, and require explicit glob patterns to exempt multiple directories.

### M02 — Verification can claim completeness despite skipped local entries

**Severity:** major  
**Location:** `src/slk/verify.py:250–259,410–418`; `src/slk/stage.py:322–328`; `src/slk/checks.py:162–195`  
**Patch status:** Incomplete completeness fix.

The filesystem walker records unreadable directories and entries in `skipped`. Both paths through `local_files()` discard that information. Consequently, the completeness calculation has no way to determine that the local inventory was incomplete.

**Failure scenario:** A staged folder contains a readable `run.py` and a directory that the current account cannot enumerate. An answer listing only the matching `run.py` can produce `complete: true`, even though the inaccessible directory may contain additional upload files.

**Suggested fix:** Propagate enumeration failures into verification findings and force `complete` to false whenever the relevant local inventory could not be established. Distinguish deliberately excluded links from unreadable entries.

### M03 — `check` and `stage` still perform different provenance checks

**Severity:** major  
**Location:** `src/slk/stage.py:257–268,279–302`; `src/slk/provenance.py:160–175,198–214`  
**Patch status:** Incomplete fix.

`check_step()` passes additional files to `check_named()`, which performs size, text and seal checks. The provenance pass receives only `w.files`, excluding those additional files.

**Failure scenario:** A manifest adds `../result.json` as an extra. Its recorded script hash is stale. `slk check STEP` can pass, while `slk stage STEP` reports PV1 or PV2 after copying the output.

The reverse also happens when a selected output references a producer script supplied as an extra. `check` can report a missing matching script even though `stage` succeeds.

**Suggested fix:** Construct one inventory mapping upload names to source paths. Run provenance against that inventory in both commands, including outputs and scripts supplied through extras.

### M04 — `verify` and `check` can accept files that staging refuses to copy

**Severity:** major  
**Location:** `src/slk/stage.py:226–251,310–328`; `src/slk/verify.py:250–259`  
**Patch status:** Incomplete fix.

`handin_set()` includes selected files regardless of the per-file size limit. It also silently discards extra-selection errors through `_added()`. Staging applies additional refusal rules at copy time.

**Failure scenario:** A step contains a 3 MiB result file and a small script. Staging refuses the result with SZ1. Verification against the step nevertheless considers that result part of the expected upload. An answer containing both files can be declared complete, while an answer corresponding to what staging actually copied gets an unlisted-file warning.

A missing or refused configured extra can similarly disappear from the verification inventory without an explanation.

**Suggested fix:** Share a validated staging plan across `check`, `stage` and step-folder verification. Preserve selection errors and make completeness conditional on establishing a valid intended inventory.

### M05 — `verify --write` can delete a pre-existing temporary file

**Severity:** major  
**Location:** `src/slk/cli.py:314–323`  
**Patch status:** Regression in the atomic-write fix.

The temporary filename is predictable and opened with exclusive creation. However, the `finally` block unconditionally deletes that path if it exists, including when exclusive creation failed because another file already occupied it.

**Failure scenario:** A previous interrupted invocation left `.SHA256SUMS.slk-1234.tmp` behind. A later process receives PID 1234. Its exclusive open fails, but cleanup deletes the existing file anyway.

**Suggested fix:** Create a unique temporary file using `tempfile.mkstemp()` in the destination directory. Only clean up a file successfully created by the current invocation. Retain the existing `os.replace()` approach.

The new hard-link replacement test covers the destination but misses temporary-file ownership.

### M06 — Malformed upload answers can still break the JSON contract

**Severity:** major  
**Location:** `src/slk/verify.py:191–197`; `src/slk/cli.py:113–121`  
**Patch status:** Incomplete robustness fix.

`parse_answer()` catches `ValueError` from `json.loads()` but does not catch `RecursionError`. The CLI's top-level handler does not catch it either.

**Failure scenario:** A deeply nested JSON upload answer causes `slk verify ANSWER STEP --json` to terminate with a traceback instead of a schema-versioned response. This can also occur through the extension's clipboard verification command.

The new adversarial-input test exercises deeply nested JSON in `check`, whose parsers were hardened, but does not exercise the answer parser in `verify`.

**Suggested fix:** Treat excessive JSON nesting as a controlled input error and return the documented exit-2 envelope. Add equivalent malformed-input tests for every JSON-reading command.

### M07 — The extension can accept a malformed result as clean

**Severity:** major  
**Location:** `extension/src/envelope.ts:50–62,84–97,116–129`; `extension/test/unit/envelope.test.ts:48–77`  
**Patch status:** Incomplete contract fix.

The new consistency checks operate on an already repaired representation of the response. Invalid findings are dropped, unknown severity levels become notes, missing or invalid counts are reconstructed, and a missing `ok` is inferred.

**Failure scenario:** An incompatible CLI returns exit 0 and the following response.

```json
{
  "schema_version": 1,
  "command": "check",
  "findings": [null, {}]
}
```

Both findings are discarded. Counts and `ok` are derived from the resulting empty list. The extension accepts the response as having no errors.

The unit tests explicitly preserve several of these permissive behaviors.

**Suggested fix:** Validate mandatory envelope fields and every finding before deriving display data. Reject malformed findings, invalid levels and missing or invalid required counts and `ok` values. Continue allowing unknown additional fields.

### M08 — Extension initialization can write outside the workspace through a linked parent

**Severity:** major  
**Location:** `extension/src/extension.ts:384–406,494–515`  
**Patch status:** Incomplete containment fix.

`insideReally()` checks containment relative to the resolved *selected parent*. It does not establish that this parent is itself within the real workspace root.

**Failure scenario:** The workspace contains a directory symlink `external` pointing outside the workspace. The user invokes Start a New Step Folder on that directory and enters `new-step`. Both the resolved parent and the existing part of the target point outside the workspace, so their relative containment check succeeds. The scaffold is written outside the workspace.

This contradicts the extension changelog's claim that initialization refuses paths leaving the workspace through links.

**Suggested fix:** Establish the containing workspace folder first. Validate the resolved selected parent and target against that workspace's real root. Retain the existing relative-name and `--` protections.

## Minor

### N01 — Windows device-name validation is incomplete

**Severity:** minor  
**Location:** `src/slk/stage.py:86–111,217–244`  
**Patch status:** Incomplete fix.

Device-name validation checks only `rel.name`, leaving reserved intermediate components unchecked. The validation is also applied to extras and lock names but not to ordinary selected filenames.

**Failure scenario:** An extra uploaded as `CON/data.txt` passes the device-name check. A normal Linux file named `NUL.txt` is selected without validation. Such staged inventories are not portable to Windows.

**Suggested fix:** Validate every upload path component for Windows restrictions, including intermediate device names, and apply the same policy to every selected upload name.

### N02 — An explicit output directory inside the step contaminates subsequent runs

**Severity:** minor  
**Location:** `src/slk/stage.py:42–52,217–224`; `docs/usage.md:46–53`

Only the current output directory is pruned from the step walk. Previously generated output directories inside the step remain eligible for selection.

**Failure scenario:** A contributor stages into `STEP/upload-1` and later stages into `STEP/upload-2`. The second upload can contain the earlier staged copy under `upload-1/`, including outdated files.

**Suggested fix:** Refuse output directories inside the source step, or reliably identify and exclude prior staging directories. At minimum, document the hazard clearly.

### N03 — Lock-file matching is inconsistent

**Severity:** minor  
**Location:** `src/slk/checks.py:577–586`; `src/slk/stage.py:226–231,310–319`  
**Patch status:** Incomplete fix.

`check_lock()` accepts a lock file at any path ending in the requested name. The staging selection checks for an exact upload path before adding a parent lock.

**Failure scenario:** A step contains `archived/requirements-lock.txt`, but its intended root lock is absent. The check accepts the archived file. Staging may add a different parent lock if one exists, or accept only the archived copy otherwise.

**Suggested fix:** Define whether the lock setting specifies an exact upload path or a basename anywhere. Use the same comparison in selection, checking and verification.

### N04 — Removing a parent step can clear a surviving nested step's diagnostics

**Severity:** minor  
**Location:** `extension/src/extension.ts:50–58`; `extension/src/steps.ts:68–84`  
**Patch status:** Regression in diagnostic cleanup.

Draft diagnostic ownership is removed by testing whether the filename starts with the removed folder's path. This also matches drafts belonging to descendant steps.

**Failure scenario:** A previously recognized step becomes a container when a nested step is created. Refresh removes the parent from the step list. Its cleanup handler can clear draft results belonging to the newly recognized child.

**Suggested fix:** Associate draft results with their owning step explicitly, or preserve results whose nearest surviving step is different from the removed one.

### N05 — Documentation overstates guarantees and disagrees about VF14

**Severity:** minor  
**Location:** `CHANGELOG.md:7–8,47–55`; `docs/usage.md:36–45,69–75,193–198`; `docs/design.md:96–101`; `extension/README.md:76,84–94`; `extension/CHANGELOG.md:19–22`

Several published statements are stronger than the implementation supports.

| Claim | Problem |
|---|---|
| Links are never followed and extras cannot leave the repository | B01 demonstrates a bypass. Manifest discovery also follows manifest symlinks through `is_file()` and `open()`. |
| Step checking covers the files staging would hand in | M03 and M04 show differences in provenance and inventory. |
| A complete verification establishes that nothing is missing | M01 and M02 show false-positive completeness. |
| A workspace cannot choose what runs | The Python extension's active interpreter can come from workspace selection. `extension/README.md:76` acknowledges this, while `docs/design.md:99` makes an unconditional claim. |
| Unreadable answer entries are an error, VF14 | `src/slk/verify.py:303–305` emits a warning. The usage documentation correctly calls it a warning. |
| Initialization cannot leave the workspace through links | M08 demonstrates an exception. |

Both changelogs also reference `docs/reviews/TRIAGE.md`, which is absent from the supplied release tree.

**Failure scenario:** A contributor relies on the changelog and gates an automated workflow solely on exit status, expecting VF14 to return exit 1. An otherwise matching answer containing a malformed entry instead returns exit 0 with `complete: false`.

**Suggested fix:** Align the documentation with the actual guarantees, explain the distinction between `ok` and `complete`, and remove or repair unavailable review links.

## Areas that look sound

- **Subprocess invocation and command injection:** Python's Git invocation and the extension's interpreter invocation use argument arrays without a shell. Commit identifiers are constrained to hexadecimal values.
- **Interpreter discovery:** Bare interpreter and Git names are resolved using absolute PATH directories, with no fallback to an unresolved bare executable. The extension also removes inherited Python import-path overrides.
- **VS Code workspace trust:** `extension/package.json` declares untrusted workspaces unsupported and gives interpreter and kit settings machine scope.
- **Ordinary directory walking:** The walker uses non-following stat operations, recognizes relevant Windows reparse tags, avoids recursive Python calls and records skipped entries.
- **Default staging directory:** Fresh temporary directory creation addresses the earlier shared-directory deletion concern.
- **Basic verification traversal:** Ordinary absolute paths, drive components, `..` components and invalid paths remaining after prefix removal are rejected before file comparison.
- **Scaffolding:** Exclusive file creation and rollback substantially improve overwrite protection, including dangling destination links.
- **CI coverage:** The Python matrix covers Windows, macOS and Linux across Python 3.11–3.14. Extension CI covers Windows and Linux, including integration tests and a minimum-supported VS Code run on Linux. These are configuration observations, not verified test results.

## Release verdict

**Do not publish 0.3.1 yet.** B01 is a release blocker because a manifest can cause an external file to enter an apparently legitimate staged upload despite the new repository-boundary protection. The false-positive verification cases, inconsistent provenance checks, temporary-file deletion and remaining JSON-contract weaknesses also warrant correction before the first public release. The patch makes substantial improvements, particularly to subprocess handling, default staging isolation and basic traversal rejection. I would require regression tests covering B01 and M01–M08, followed by successful execution of the existing cross-platform CI matrix, before recommending release.
