# Re-check 1: Codex CLI

- Tool: OpenAI Codex CLI 0.179.0-alpha.5.1, `codex exec --sandbox read-only`
- Model: gpt-6.3-astra (as reported by the CLI), reasoning effort medium
- Started: 2026-12-19T10:25:39Z (UTC)
- Input: `git archive` of `phase-4` at 8c7236a (0.3.1, first fixes) without `docs/reviews`, plus `REVIEW-DIFF.patch` (the code changes since 0cd5f5e), in an isolated folder outside any repository (`<scratch>/kit-recheck`)
- Prompt: [recheck-prompt.md](recheck-prompt.md), sha256 `7c5369e4f9deb14001cbb030c184ba4d8b33cf67bcfdc3b06ebbbb1735159204`
- Triage: [TRIAGE.md](TRIAGE.md#re-check)

The review below is verbatim.

---

# Release review — slk 0.3.1

**Recommendation: hold the public release.** I found three blocking defects, several incomplete security fixes, and regressions in the 0.3.1 changes.

This is a static review of the supplied source, patch, tests, documentation and CI configuration. I did not modify files, execute the project, run tests or perform a build. Failure scenarios below are derived from the source.

## Blocking

### B01 — Interpreter lookup can still execute workspace code

**Severity:** Blocking  
**Location:** `extension/src/runner.ts:37–48,120`, `extension/src/extension.ts:88–91`

`resolveInterpreter()` searches absolute PATH entries, but returns the original bare command when that search fails. `spawn()` then performs executable lookup again with the step folder as its working directory. This defeats the new PATH-only guarantee.

**Failure scenario:** On Windows, Python is unavailable on PATH and a trusted workspace contains a `python.exe` in the step folder. Running a check can launch that executable. Relative PATH entries on Unix present a similar fallback problem. The unit test at `extension/test/unit/mapping.test.ts:167` explicitly expects the unsafe fallback.

**Fix:** Fail closed when an interpreter cannot be resolved. Require an absolute executable path before spawning, and test that lookup failure never reaches `spawn()`.

### B02 — Staging can silently overwrite a selected file

**Severity:** Blocking  
**Location:** `src/slk/stage.py:143–165,176–191`

The new collision check compares complete filenames but misses file-versus-directory collisions. `shutil.copy2()` treats an existing directory destination specially, appending the source basename.

**Failure scenario:** The step contains `inputs/data.json`. Its manifest adds an extra with `from = "../data.json"` and `as = "inputs"`. The selected file is copied first. The extra's destination is now an existing directory, so `copy2()` silently replaces `inputs/data.json`. ST3 never fires. The staged upload contains different bytes from the file `check` examined.

**Fix:** Validate the entire destination tree before copying, rejecting ancestor and descendant collisions. Create destination files exclusively and copy into the opened files. Include automatically added locks in the same validation.

### B03 — Verification can certify files that were never compared

**Severity:** Blocking  
**Location:** `src/slk/verify.py:327–335,372–380`, `src/slk/cli.py:296–298`

The new `complete` calculation counts all non-rejected listed entries, including `server` and `absent` entries. Those branches perform no hash comparison and produce none of the warnings that invalidate completeness.

**Failure scenario:** An empty local folder and an answer containing only `DECLARATION.json`, even without a hash, produce `complete: true` and “the upload matches the local files.” The summary simultaneously reports zero of one files matching. The same problem occurs with configured absent files alongside ordinary matched files.

**Fix:** Derive completeness from explicit successful hash comparisons and complete local coverage. If server-generated files are intentionally exempt, define that exemption separately in the contract and summary. Never certify a comparison with zero compared files.

The existing server-file test in `tests/test_verify.py:46–53` checks the note and row statuses without asserting completeness.

## Major

### M01 — Verification validates paths before removing their prefix

**Severity:** Major  
**Location:** `src/slk/verify.py:198–211,253–266,350–352`

The new VF12 validation runs before `_strip_prefix()`. Removing a prefix can turn a seemingly relative path into an absolute, drive-qualified or UNC path. The resulting name reaches filesystem resolution without another VF12 check.

**Failure scenario:** A prefixed answer contains `contribution//outside/file` or `contribution/C:/outside/file`. After removing `contribution/`, the path is rooted or drive-qualified. On Windows, a similarly constructed UNC path can cause a network filesystem lookup during `resolve()`. `_inside()` generally prevents hashing an external file, but the external lookup has already occurred.

**Fix:** Validate both original and transformed names before filesystem access. Reject empty path components and drive-qualified components, and check prefix candidates without following links.

### M02 — Rejected files can disappear from verification

**Severity:** Major  
**Location:** `src/slk/verify.py:253–259,267–275`

The patch reports unsafe paths in `a.files`, then silently removes unsafe paths from `a.rejected`. A reported rejection can therefore vanish without VF3 or VF12.

**Failure scenario:** An answer lists a correctly hashed `run.py` and includes `rejected: ["../notes.pdf"]`. With only `run.py` locally, verification can exit 0 and declare a complete match despite an explicit platform rejection.

**Fix:** Preserve every rejection as an error. Report unsafe rejected names without using them for local lookup.

### M03 — Malformed answer entries are silently discarded

**Severity:** Major  
**Location:** `src/slk/verify.py:133–143,169–181,372–374`

`_entry()` returns `None` for entries without a recognized string path. The parser filters those entries out, losing evidence that part of the answer could not be interpreted.

**Failure scenario:** An answer lists one correct file and a second object containing only a SHA-256. The verifier sees one file, compares it successfully and returns `complete: true`.

**Fix:** Record malformed entries with their array index, issue an error or explicit incompleteness warning, and prevent a complete result. Validate duplicate normalized paths as well.

### M04 — Extras and locks can traverse linked parent directories

**Severity:** Major  
**Location:** `src/slk/stage.py:115–139,157–164`, `src/slk/manifest.py:125–130`

The new `_plain_file()` uses `lstat()` on the final component only. Intermediate symlinks and junctions are followed during lookup. Manifest loading also follows a linked `slk.toml`.

**Failure scenario:** `inputs` is a symlink or Windows junction to another directory. An extra naming `inputs/private.txt` passes `_plain_file()` when the target is a regular file. The file is copied even though the normal walk skips `inputs`. A nested lock path has the same problem.

The existing regression test covers a linked leaf, not a linked ancestor.

**Fix:** Inspect every traversed component for symlinks and reparse points, including manifest discovery. Preserve intentional external extras through an explicit source policy, and document that policy.

### M05 — A manifest can include itself under another name

**Severity:** Major  
**Location:** `src/slk/stage.py:64–67,106–111,143–165`

The manifest exclusion applies to ordinary selected files and the root destination name. It does not prevent an extra from copying the manifest under another name or into a nested destination named `slk.toml`.

**Failure scenario:** An extra uses `from = "slk.toml"` and `as = "metadata.txt"`. A sealed step's forbidden keys, patterns or scan allowances can be included in the upload. The ordinary content scan does not reliably detect disclosure of the rules themselves.

**Fix:** Reject manifest sources and manifest destination basenames at every depth, including lock additions. Test renamed and nested manifests.

### M06 — Windows exclusions can stop working after upgrading

**Severity:** Major  
**Location:** `src/slk/stage.py:39–45`, `CHANGELOG.md:7–10`

**Regression.** The patch changes staging from `fnmatch.fnmatch()` to case-sensitive `fnmatch.fnmatchcase()` on every platform. Existing Windows manifests may silently select previously excluded files.

**Failure scenario:** A Windows contributor excludes `private/**`, while the directory on disk is `Private`. The previous implementation matched it case-insensitively. Version 0.3.1 can stage its contents. The changelog says no manifest change is needed.

**Fix:** Preserve safe exclusion behavior or warn about case-only exclusion mismatches during migration. Document the chosen semantics prominently and add Windows regression coverage.

### M07 — `check` and `stage` still examine different upload sets

**Severity:** Major  
**Location:** `src/slk/stage.py:201–215,223–236`, `src/slk/checks.py:224–248,457–477`

The added-file fix runs individual content and size checks but excludes extras and parent locks from aggregate limits and provenance. The provenance pass receives only `w.files`.

**Failure scenario:** Ten selected files total 19 MiB, and a 1.5 MiB extra takes the upload over 20 MiB. `check` can pass while `stage` reports SZ2. An extra output JSON containing a stale hash can similarly escape provenance checking until staging. An extra script can also be missed when resolving a legitimate code hash.

**Fix:** Construct one upload-name-to-source mapping and use it for aggregate checks, lock checks, provenance and verification. Run equivalent fixtures through both commands and compare their findings.

### M08 — Oversized JSON files are still read in full

**Severity:** Major  
**Location:** `src/slk/checks.py:443–445`, `src/slk/provenance.py:166–172`, `src/slk/verify.py:232–233`

The new size guard skips oversized files during the content pass, but provenance independently reads and parses every matching JSON file. Verification also hashes by loading the entire file into memory.

**Failure scenario:** A step contains a several-gigabyte `result.json`. `check` records SZ1, then attempts to allocate memory for the complete JSON document. The process may terminate without producing its JSON envelope.

**Fix:** Apply the size guard before provenance parsing, and use streaming hashes in verification. Report skipped provenance explicitly.

### M09 — Extension initialization can leave the chosen folder

**Severity:** Major  
**Location:** `extension/src/mapping.ts:99–104`, `extension/src/extension.ts:369–391`, `src/slk/scaffold.py:115–132`

The extension validates the spelling of a relative path without checking its resolved location. Existing symlinks and junctions can redirect the scaffold outside the selected parent.

**Failure scenario:** `ledger` inside the workspace points to an external directory. Entering `ledger/new-step` creates all three files in that external directory. Exclusive creation protects existing files but does not enforce the extension's promised containment.

**Fix:** Validate the resolved parent and every existing component against the selected root, rejecting linked components. Keep the CLI's ability to intentionally accept an explicit external path separate from the extension's constrained workflow.

### M10 — Checksum writing can overwrite unrelated files through hard links

**Severity:** Major  
**Location:** `src/slk/cli.py:279–289`

The new checks prevent overwriting the answer itself and reject a final symlink, but `open("w")` truncates an existing regular file in place. It does not distinguish a standalone file from a hard link to unrelated data.

**Failure scenario:** A supplied step folder contains `SHA256SUMS` hard-linked to another local file. Running `verify --write` beside the answer truncates that other file too. There is also a check-to-open race on the destination.

**Fix:** Write to a newly created temporary file in the destination directory and atomically replace the destination directory entry after validation. Preserve the input identity check.

### M11 — The JSON contract can still be broken by ordinary malformed input

**Severity:** Major  
**Location:** `src/slk/drafts.py:77–83`, `src/slk/checks.py:278–282,480–485`, `src/slk/cli.py:87–96`

Several input-dependent exceptions remain outside the CLI's error handling.

**Failure scenario:** A drafts file contains a Markdown heading consisting of `##` followed by several spaces. The heading regex can capture whitespace, after which `split()[0]` raises `IndexError`. Deeply nested JSON can raise `RecursionError`, and excessively large regex repeat counts can raise `OverflowError`. These paths can produce a traceback instead of a JSON result.

**Fix:** Validate heading tokens, handle parser depth and regex compilation failures explicitly, and add adversarial input tests asserting both exit status and a parseable envelope.

### M12 — The extension accepts contradictory warning and note counts

**Severity:** Major  
**Location:** `extension/src/envelope.ts:86–96,116–127`, `extension/src/extension.ts:152–154,224–233`

The consistency check added in 0.3.1 validates only the error count. Missing and malformed counts are also silently reconstructed.

**Failure scenario:** An exit-0 response contains a VF13 warning but reports `counts.warning = 0`. The extension accepts it and can display “no errors” without showing the warning in its summary. A malformed finding can also be silently dropped during parsing.

**Fix:** Validate every required envelope field, all three counts and the structure of individual findings before presenting a result. Continue accepting unknown additional fields for forward compatibility.

### M13 — Manifest-controlled regular expressions can exhaust the checker

**Severity:** Major  
**Location:** `src/slk/checks.py:367–396,401–403,421–428`

The scanner accepts arbitrary Python regular expressions without a time or work bound. The new allowance implementation also materializes every matching span and repeatedly searches the line for each allowance.

**Failure scenario:** A poorly written seal pattern applied to a long single-line JSON file causes excessive backtracking. Even a simple pattern matching most characters can create millions of match objects and repeated scans. The CLI has no timeout, and the extension may wait two minutes before killing the process.

**Fix:** Bound scan work, avoid materializing unnecessary matches, precompute allowance spans, and consider isolated execution with a timeout for user-provided patterns.

## Minor

### N01 — The literal folder name `--json` breaks extension initialization

**Severity:** Minor  
**Location:** `extension/src/runner.ts:85–88`, `extension/src/extension.ts:390–391`

The new argument construction searches the entire argument list for `--json`, including positional arguments following `--`.

**Failure scenario:** Initializing a folder named `--json` produces `init -- --json`. The CLI creates the folder and emits text. The extension reports failure because it expected JSON, and retrying encounters existing files.

**Fix:** Check for an existing JSON option only before the option terminator, or always insert it when constructing extension invocations.

### N02 — The extension's diagnostic containment is lexical

**Severity:** Minor  
**Location:** `extension/src/mapping.ts:49–61`, `extension/src/extension.ts:475–480`

`within()` checks normalized path strings, while `statSync()` follows links.

**Failure scenario:** A finding names `linked/output.json`, where `linked` points outside the step. The extension accesses the external target and can attach a diagnostic to it despite the changelog's containment guarantee.

**Fix:** Check canonical locations or reject linked components before mapping diagnostics. Use the manifest fallback when containment cannot be established.

### N03 — Removing a step does not always clear its diagnostics

**Severity:** Minor  
**Location:** `extension/src/steps.ts:76–82`, `extension/src/extension.ts:50–55`

The removal event is generated by iterating the checks map. Draft-only and verify-only runs need not populate that map. Draft results are also retained separately, and prefix matching lacks a directory boundary.

**Failure scenario:** Verify a step without first checking it, then remove its manifest. Old diagnostics can remain. Removing a checked step named `A` can also clear draft diagnostics belonging to `AB`.

**Fix:** Compare the previous and new discovered step sets, remove all associated results using path-component boundaries, and invalidate pending work for removed steps.

### N04 — Provenance validation still accepts malformed values

**Severity:** Minor  
**Location:** `src/slk/provenance.py:82–98,175–187`

PV7 covers malformed strings but skips non-string hash values. Explicitly selected JSON outputs that parse as a scalar are skipped before required-key checking.

**Failure scenario:** An output containing `"code_sha256": null` and an environment block can satisfy the required-key check without any hash comparison or PV7 warning. An explicitly selected output containing only `42` receives no missing-key warning.

**Fix:** Validate the supported hash value shapes and report unsupported types. Apply required-key validation to every explicitly selected output.

### N05 — The credit check introduces a subject-prefix regression

**Severity:** Minor  
**Location:** `src/slk/drafts.py:121–139`

The new literal default-subject search can match the beginning of a different valid subject and prevent the alternate-subject matcher from running.

**Failure scenario:** The configured subject is `physics`, but a draft uses `physics analysis`. The literal search consumes `physics`, and CR2 treats `analysis` as prohibited trailing text.

**Fix:** Match the configured sentence with a sentence boundary before falling back to alternate-subject matching. Add a subject-prefix regression test.

### N06 — Initialization's rollback guarantee is too strong

**Severity:** Minor  
**Location:** `src/slk/scaffold.py:124–140`, `CHANGELOG.md:34–38`

Rollback ignores errors while deleting partially created files and still reports that nothing was kept.

**Failure scenario:** A later write fails, and a permission change or file lock prevents cleanup of an earlier file. The contributor receives a message claiming successful rollback while a partially initialized step remains.

**Fix:** Collect and report cleanup failures and surviving paths. Describe the operation as best-effort rollback unless atomic creation can be guaranteed.

## Additional documentation overclaims

These are separate from the documentation problems identified alongside the defects above.

| ID | Severity | Location | Problem, scenario and suggested fix |
|---|---|---|---|
| D01 | Minor | `docs/usage.md:203–206`, `src/slk/cli.py:87` | The unconditional one-object JSON promise excludes argparse failures. `slk stage --json` without a step exits 2 with stderr and no envelope. Document the exception or implement JSON-aware argument errors. |
| D02 | Minor | `docs/usage.md:225–226`, `src/slk/verify.py:257`, `src/slk/cli.py:292–294` | The verify schema table omits `complete` and the new `outside` row status. A strict consumer following the table can reject legitimate VF12 results. Update the schema and examples. |
| D03 | Minor | `CHANGELOG.md:39–42`, `src/slk/provenance.py:64`, `src/slk/verify.py:237`, `src/slk/checks.py:356` | The claim that manifest globs behave identically on every OS is inaccurate. Provenance, verify and seal allowances still use platform-dependent `fnmatch()`. A case-only filename difference changes results. Adopt one documented matcher. |
| D04 | Minor | `docs/usage.md:132–134`, `docs/design.md:65–67` | These describe the previous line-wide seal allowance. A line containing the allowed phrase and another forbidden value now correctly fails. Document that the allowed substring must cover each individual hit. |
| D05 | Minor | `README.md:97–106`, `src/slk/checks.py:409–414`, `src/slk/verify.py:247–248` | The blanket masking guarantee is inaccurate. A literal seal pattern is printed in full, and VF8 echoes malformed checksum text. A personal string or token can enter logs. Narrow the guarantee and redact untrusted excerpts where appropriate. |
| D06 | Minor | `CHANGELOG.md:7–8`, `extension/CHANGELOG.md:5` | Both refer readers to `docs/reviews/TRIAGE.md`, which is absent from the supplied release tree. Remove the public reference or include a sanitized review summary. |

## Areas that look sound

- **Shell command injection:** The extension uses argument arrays with `shell: false`. Git also receives an argument list, and commit identifiers are constrained to hexadecimal text.
- **Workspace Trust:** `extension/package.json:33–35,100–106` disables untrusted workspaces and makes the interpreter and kit settings machine-scoped.
- **Python import isolation:** `-P` and the removal of inherited Python import-path variables are meaningful improvements, subject to B01.
- **Default staging directory:** `tempfile.mkdtemp()` removes the previous shared-directory deletion hazard.
- **Ordinary traversal:** The pruned walk rejects ordinary symlinks and recognized Windows link/reparse tags before recursion.
- **Manifest validation:** Explicit list and boolean validation addresses the previous silent misinterpretation of common TOML mistakes.
- **Seal allowances:** Requiring each matched span to be covered addresses the earlier same-line bypass for ordinary non-overlapping matches.
- **JSON version handling:** Schema-version rejection, command matching and exit/error consistency checks are useful safeguards.
- **CI configuration:** The Python matrix covers Windows, Linux and macOS across Python 3.11–3.14. The extension has unit and integration jobs on Windows and Linux, plus an oldest-supported VS Code job on Linux. Actual execution remains unverified.

## Verdict

**Yes, public release is blocked.** Version 0.3.1 substantially improves the previous implementation, but the interpreter fallback still permits unintended executable selection, staging can silently replace selected data, and verification can affirm a match without comparing any files. Those defects compromise the core safety and correctness guarantees of the tool. I would fix B01–B03 and the major containment, verification, exclusion and resource-handling defects before publishing either the Python package or the VSIX, add regression tests covering the scenarios above, and require a successful cross-platform CI run before tagging the release.
