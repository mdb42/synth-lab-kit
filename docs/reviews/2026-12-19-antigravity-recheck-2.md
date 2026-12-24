# Re-check 4: Antigravity, second round

- Tool: Antigravity CLI (`agy`) 1.6.1, headless print mode, `--sandbox`, read permission for the review folder only
- Model: Gemini 4 Neon (XHigh), `--model gemini-4-neon-xhigh`
- Started: 2026-12-19T10:43:46Z (UTC)
- Input: `git archive` of `phase-4` at 6896e82 (after the first re-check's fixes) without `docs/reviews`, plus `REVIEW-DIFF.patch` (the changes since 8c7236a), in an isolated folder outside any repository (`<scratch>/kit-recheck2b`)
- Prompt: [recheck-prompt.md](recheck-prompt.md), unchanged, with the same tool note (sha256 of the prompt as sent: `7ae2569a76d41e814a8c8ad98dc18191eee5c5749e01cfc3519c4b94dc095270`)
- Triage: [TRIAGE.md](TRIAGE.md#second-re-check)

The review below is verbatim, except that the local folder in its file links is shown as `<scratch>`.

---

### Findings

#### Blocking

- **B1 — blocking** — [src/slk/provenance.py:133](file:///<scratch>/kit-recheck2b/src/slk/provenance.py#L133), [tests/test_hardening.py:451-465](file:///<scratch>/kit-recheck2b/tests/test_hardening.py#L451-L465)
  - **What is wrong:** Regression introduced by `REVIEW-DIFF.patch`. `provenance.git_executable()` now requires `os.access(c, os.X_OK)` on non-Windows platforms (`provenance.py:133`), but `SecondReviewer.test_git_is_found_on_path_only` still creates its fake `git` binary with `self.write(exe, "", bindir)` (mode `0o644`, no execute bit).
  - **Failure scenario:** Running `python -m unittest -v` on Linux (`ubuntu-latest`) or macOS (`macos-latest`) in [.github/workflows/test.yml](file:///<scratch>/kit-recheck2b/.github/workflows/test.yml#L17-L22) fails: `os.access(bindir / "git", os.X_OK)` returns `False`, `git_executable()` returns `None`, and `Path(found)` at `test_hardening.py:465` raises `TypeError`. CI breaks on two of the three target OSes.
  - **Suggested fix:** When `os.name != "nt"`, `os.chmod(..., 0o755)` both fake `git` files in `test_git_is_found_on_path_only`, and add a check confirming a non-executable `git` on `PATH` is skipped.

- **B2 — blocking** — [src/slk/stage.py:177-190](file:///<scratch>/kit-recheck2b/src/slk/stage.py#L177-L190), [src/slk/stage.py:206-214](file:///<scratch>/kit-recheck2b/src/slk/stage.py#L206-L214)
  - **What is wrong:** Incomplete fix in `REVIEW-DIFF.patch` for `extra` symlink and repository-bound checks. Both `_extras()` (`stage.py:179`) and `_through_link()` (`stage.py:208`) apply `os.path.normpath(step.resolve() / f)` *before* resolving symlinks, lexically collapsing `<symlink>/..`. However, `src = step / e["from"]` (`stage.py:177`) and `out[key] = src.resolve()` (`stage.py:190`) operate on the un-normalized path, where Linux and macOS resolve the symlink *first* and then apply `..`.
  - **Failure scenario:** On Linux or macOS, a step folder inside a repo contains a symlink `step/sub -> /etc/ssl`, an excluded decoy regular file `step/passwd`, and `extra = [{ from = "sub/../passwd", as = "leak.txt" }]`. `os.path.normpath` collapses both checks to `step/passwd`: `_source_bound(step)` accepts `step/passwd`, and `_through_link()` resolves `step/passwd` to itself and returns `False`. Meanwhile `src.exists()`, `_plain_file(src)`, and `src.resolve()` all follow `sub` then `..` to `/etc/passwd` (a plain regular file), and `slk stage` copies `/etc/passwd` into the staged upload folder as `leak.txt` with no `ST1` or `ST3`.
  - **Suggested fix:** Resolve `real = (step.resolve() / f).resolve(strict=True)` without pre-normalizing `..` (or walk each component of `f` from `step.resolve()`, rejecting any link via `os.lstat` / `_is_link` before traversing), require both `os.path.normcase(str(real)) == os.path.normcase(str(lexical))` and `real.is_relative_to(_source_bound(step))`, and stage `real` directly.

#### Major

- **M1 — major** — [src/slk/stage.py:268](file:///<scratch>/kit-recheck2b/src/slk/stage.py#L268), [docs/evidence.md:57](file:///<scratch>/kit-recheck2b/docs/evidence.md#L57), [README.md:44](file:///<scratch>/kit-recheck2b/README.md#L44)
  - **What is wrong:** `REVIEW-DIFF.patch` marked R13 ("An input from a sibling step was copied in with `extra`, but `check` before staging did not follow it") as `fixed` in `docs/evidence.md:57` and removed it from Deferred in [docs/design.md](file:///<scratch>/kit-recheck2b/docs/design.md). While `check_step` scans `added` (`extra` and parent lock) files for size/type/PD1/KY1/SL1 via `checks.check_named()`, `run_checks()` still passes only `files=w.files` to `provenance.check_provenance()` (`stage.py:268`).
  - **Failure scenario:** A step stages `extra = [{ from = "../sibling/input.json", as = "inputs/input.json" }]` and `result.json` records an outdated SHA-256 for `inputs/input.json`. `slk check STEP` does not see `inputs/input.json` in `check_provenance`, emits only `NOTE PV3` ("not in the folder, so its hash was not checked"), and exits `0` ("ready to hand in"), whereas `slk stage STEP` fails with `ERROR PV1`. Likewise, an `extra` output JSON skips provenance and an `extra` script causes a false `PV2` on `check` while `stage` passes.
  - **Suggested fix:** Pass `added` (upload name -> `Path`) into `provenance.check_provenance` so `_outputs`, `_resolve`, and `scripts` see the same virtual file set that `stage` builds.

- **M2 — major** — [src/slk/cli.py:105-108](file:///<scratch>/kit-recheck2b/src/slk/cli.py#L105-L108), [extension/src/envelope.ts:84](file:///<scratch>/kit-recheck2b/extension/src/envelope.ts#L84), [docs/usage.md:212-214](file:///<scratch>/kit-recheck2b/docs/usage.md#L212-L214), [docs/usage.md:242-243](file:///<scratch>/kit-recheck2b/docs/usage.md#L242-L243)
  - **What is wrong:** Regression and doc contradiction introduced by `REVIEW-DIFF.patch`. When `_ArgumentError` is caught with `--json` before `--` and no valid subcommand is present, `cli.py:105` sets `cmd = ""` and prints `usage_envelope("", e.message)`. That violates `docs/usage.md:219` (non-empty command name) and causes `parseEnvelope()` (`envelope.ts:84`) to throw `SchemaError("slk's output names no command")`, which `interpret()` (`envelope.ts:111`) turns into a `failure` hiding the actual argument error. Meanwhile, `docs/usage.md:242-243` was left unedited and still states that parser argument errors write to stderr only, contradicting `docs/usage.md:212-214`.
  - **Failure scenario:** Running `slk --json` or `slk bogus --json` outputs `{"schema_version": 1, "command": "", ..., "error": "slk: error: ..."}` with exit 2; any consumer using `envelope.ts`'s `interpret()` reports `"slk's output names no command"` instead of the usage message.
  - **Suggested fix:** Emit the JSON usage envelope on parser errors only when `cmd` is non-empty (falling back to stderr when no subcommand was recognized), or define a non-empty command value accepted on exit 2; remove the contradictory last sentence in `docs/usage.md:242-243`.

- **M3 — major** — [src/slk/stage.py:114-131](file:///<scratch>/kit-recheck2b/src/slk/stage.py#L114-L131)
  - **What is wrong:** Incomplete containment in `REVIEW-DIFF.patch`'s `_source_bound()`. Outside a Git repository, `_source_bound(step)` walks `step.parents` upward until it hits `Path.home()` or a filesystem root, stopping one level below. Whenever `step` is not located beneath `Path.home()`, `Path.home()` is never matched and the bound climbs all the way to a top-level directory (`/mnt`, `/Volumes`, `/tmp`, `/home`, etc.).
  - **Failure scenario:** Under WSL, a step folder outside Git at `/mnt/c/Users/alice/work/STEP` has `Path.home() == /home/alice`; `_source_bound` climbs to `/mnt`, allowing `extra = [{ from = "../../../../Windows/win.ini", as = "x.txt" }]` or `../../AppData/Roaming/slk/config.toml` to pass `ST3` and stage arbitrary files from the Windows `C:` drive. Similarly, `/home/bob/STEP` run by user `alice` gets bound `/home`, allowing `../../alice/.config/slk/config.toml`.
  - **Suggested fix:** When no Git root (nor `.git` ancestor) exists, bound `extra` sources to `step.resolve()` (or at most `step.resolve().parent` when not equal to home/root/mount root).

- **M4 — major** — [src/slk/stage.py:225-231](file:///<scratch>/kit-recheck2b/src/slk/stage.py#L225-L231), [src/slk/stage.py:298](file:///<scratch>/kit-recheck2b/src/slk/stage.py#L298), [src/slk/stage.py:314-319](file:///<scratch>/kit-recheck2b/src/slk/stage.py#L314-L319)
  - **What is wrong:** Incomplete fix in `REVIEW-DIFF.patch` for lock-file handling between `check_step` and `stage`. (1) `checks.check_lock` now matches `m.lock_file` case-insensitively and in subdirectories (`r.endswith("/" + want)`), and `_added` checks `lock.lower()` case-insensitively (`stage.py:315`), but `check_step:298` suppresses `LK1` with exact case-sensitive membership `Path(m.lock_file).as_posix() in added`. (2) `Path(m.lock_file).as_posix()` in `stage.py:225,298,314` does not convert `\` to `/` on POSIX (unlike `upload_name_problem` and `check_lock`). (3) Neither `stage()` nor `_added()` runs `_collision()` before adding a parent lock file.
  - **Failure scenario:** With `[lock] file = "requirements-lock.txt"` and `[stage] extra = [{ from = "../Requirements-Lock.txt", as = "Requirements-Lock.txt" }]` (or `as = "env/requirements-lock.txt"`), `slk stage STEP` exits `0`, while `slk check STEP` fails with `ERROR LK1` (exit `1`). With `[lock] file = "env\\lock.txt"`, `stage` looks for a literal backslash filename on Linux/macOS. And if a step has a file `env` while a parent holds `env/lock.txt`, `check_step` exits `0` while `stage` fails with `ST4` (`FileExistsError` on `mkdir`).
  - **Suggested fix:** Normalize `lock_name = Path(m.lock_file.replace("\\", "/")).as_posix().removeprefix("./")` consistently in `stage.py`, match `added` keys with the same case-insensitive / suffix rule as `check_lock` (or pass `added` names to `check_lock`), and check `_collision(lock_name, [*names, *extras])` before staging a parent lock file.

- **M5 — major** — [extension/src/extension.ts:375-378](file:///<scratch>/kit-recheck2b/extension/src/extension.ts#L375-L378)
  - **What is wrong:** JSON contract gap between CLI and extension. `slk verify --json` introduced `complete` (tightened in `REVIEW-DIFF.patch`) specifically so callers distinguish a full hash-verified match from an incomplete comparison, but `verifyUpload()` never inspects `o.envelope.raw.complete` and passes `o.envelope` straight to `report()`.
  - **Failure scenario:** A contributor verifies an upload answer listing only `[{"path": "DECLARATION.json"}]` against a step with zero staged files (or only `[verify] absent` entries): `slk verify` returns `ok: true`, `complete: false`, `0 errors, 0 warnings`. The CLI warns `"no mismatch found, but not every file was compared or listed"`, but the VS Code extension displays an info notification `"Verify <step>: no errors."`, giving a false positive impression of a verified upload.
  - **Suggested fix:** When `o.envelope.counts.error === 0 && o.envelope.raw.complete === false`, show a warning notification (e.g., `"Verify <step>: incomplete — not every file was compared (${summary(o.envelope.counts)})."`).

- **M6 — major** — [src/slk/cli.py:315-323](file:///<scratch>/kit-recheck2b/src/slk/cli.py#L315-L323)
  - **What is wrong:** Regression introduced by `REVIEW-DIFF.patch`. `_verify --write` uses a predictable PID-based sibling filename `tmp = target.with_name(f".{target.name}.slk-{os.getpid()}.tmp")` and runs `if tmp.exists(): tmp.unlink()` unconditionally in `finally:`.
  - **Failure scenario:** If `.SHA256SUMS.slk-<pid>.tmp` already exists (left over from an interrupted process, PID reuse, or pre-created in a shared directory), `tmp.open("x")` raises `FileExistsError`, and the `finally:` block immediately deletes that pre-existing file it never created (or raises `IsADirectoryError`/`PermissionError` if it is a directory, masking the original error).
  - **Suggested fix:** Create the temp file with `tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=target.parent, prefix=f".{target.name}.slk-", suffix=".tmp", delete=False)` and unlink only that newly created path if `os.replace` fails.

#### Minor

- **N1 — minor** — [src/slk/stage.py:97](file:///<scratch>/kit-recheck2b/src/slk/stage.py#L97), [src/slk/stage.py:104](file:///<scratch>/kit-recheck2b/src/slk/stage.py#L104)
  - **What is wrong:** Incomplete fix in `REVIEW-DIFF.patch`. `upload_name_problem()` checks Windows reserved device names only on `rel.name` (`stage.py:104`), not on parent directory segments (`parts`), and line 97 rejects only `'<>:"|?*\0'`, allowing ASCII control characters `\x01`–`\x1f` (including `\n` and `\r`).
  - **Failure scenario:** `extra = [{ from = "../a.txt", as = "CON/data.json" }]` passes `slk check` and fails `slk stage` on Windows (`ST4`); `as = "a\nb.txt"` stages on Linux/macOS, fails on Windows (`ST4`), and is rejected by `slk verify` (`VF12`).
  - **Suggested fix:** Check `any(x.split(".")[0].upper() in _RESERVED for x in parts)` and reject `any(ord(c) < 32 for c in n)`.

- **N2 — minor** — [src/slk/provenance.py:81-86](file:///<scratch>/kit-recheck2b/src/slk/provenance.py#L81-L86)
  - **What is wrong:** Incomplete fix in `REVIEW-DIFF.patch`. Scalar `*sha256*` values (`provenance.py:94`) were broadened to flag `null`, numbers, and booleans as `PV7`, but the dict-map loop (`provenance.py:85`) still checks `elif isinstance(h, str):`.
  - **Failure scenario:** An output JSON with `{"inputs_sha256": {"inputs.json": null}}` or `{"code_sha256": {"run.py": 123}}` silently skips the entry with no `PV7` warning.
  - **Suggested fix:** Change `elif isinstance(h, str):` at `provenance.py:85` to `elif not isinstance(h, (dict, list)):` (or flag any non-matching map value).

- **N3 — minor** — [extension/src/extension.ts:515](file:///<scratch>/kit-recheck2b/extension/src/extension.ts#L515)
  - **What is wrong:** Inconsistency in `REVIEW-DIFF.patch`. `mapping.ts:66` was fixed to allow names starting with `..`, but the newly added `insideReally()` still tests `!rel.startsWith("..")`.
  - **Failure scenario:** Running **Start a new step folder** for `..archive/MY-STEP` when `..archive` already exists computes `rel = "..archive"` and falsely refuses it as leaving the workspace through a link.
  - **Suggested fix:** Use `rel !== ".." && !rel.startsWith(".." + path.sep) && !path.isAbsolute(rel)`.

- **N4 — minor** — [extension/src/envelope.ts:122-128](file:///<scratch>/kit-recheck2b/extension/src/envelope.ts#L122-L128), [docs/design.md:117](file:///<scratch>/kit-recheck2b/docs/design.md#L117)
  - **What is wrong:** Regression in `REVIEW-DIFF.patch`. `parseFinding()` maps unknown future levels (e.g. `"fatal"` or `"info"`) to `"note"`, and `docs/design.md:117` promises `"unknown levels (read as notes) are tolerated"`, but `interpret()` now fails if `envelope.counts.note !== n("note")`.
  - **Failure scenario:** A future `schema_version: 1` `slk` emitting `{"level": "fatal", ...}` with `counts: {"error": 0, "warning": 0, "note": 0, "fatal": 1}` has `n("note") === 1 !== counts.note === 0` and is rejected as a failure instead of tolerated as a note.
  - **Suggested fix:** Validate `counts` against raw finding levels before coercing unknown levels to `"note"`, or update `docs/design.md:117` to remove the unknown-level tolerance claim.

- **N5 — minor** — [src/slk/stage.py:73-83](file:///<scratch>/kit-recheck2b/src/slk/stage.py#L73-L83), [src/slk/stage.py:220](file:///<scratch>/kit-recheck2b/src/slk/stage.py#L220)
  - **What is wrong:** `stage()` calls `out.resolve()` before `_prepare_out()`, without refusing symlinks (unlike `verify --write`, `init`, and `config --init`).
  - **Failure scenario:** `slk stage STEP --out link`, where `link` is a dangling symlink pointing to `/elsewhere/newdir`, resolves to `/elsewhere/newdir`, creates that directory, and writes staged copies there.
  - **Suggested fix:** Check `if out.is_symlink(): raise UsageError(...)` before calling `out.resolve()`.

- **N6 — minor** — [CHANGELOG.md:51](file:///<scratch>/kit-recheck2b/CHANGELOG.md#L51), [extension/README.md:76](file:///<scratch>/kit-recheck2b/extension/README.md#L76), [extension/README.md:86-90](file:///<scratch>/kit-recheck2b/extension/README.md#L86-L90), [src/slk/verify.py:16-34](file:///<scratch>/kit-recheck2b/src/slk/verify.py#L16-L34)
  - **What is wrong:** Documentation inaccuracies and overclaims (in addition to `docs/evidence.md:57` in M1 and `docs/usage.md:242-243` in M2):
    1. `CHANGELOG.md:51` (added in `REVIEW-DIFF.patch`) states `"unreadable entries are an error (VF14)"`, whereas `src/slk/verify.py:304` and `docs/usage.md:193` implement `VF14` as a **`warning`** (exit `0`, not exit `1`); `src/slk/verify.py:16-34`'s module docstring also omits `VF14`.
    2. `extension/README.md:86-90` (and [docs/design.md:102](file:///<scratch>/kit-recheck2b/docs/design.md#L102)) still claim unconditionally `"What runs is chosen so a workspace cannot substitute its own code ... the interpreter and kit path are user settings, which a workspace's .vscode/settings.json cannot set"`, without qualifying that when `synthLab.pythonPath` is empty (the default), `pythonFor()` delegates to the Python extension whose interpreter can come from a workspace `.venv` or `.vscode/settings.json` (`python.defaultInterpreterPath`), as line 76 acknowledges — and line 76 advises `"in a folder you do not trust set this instead"`, even though `extension/package.json:33-36` disables the extension entirely in untrusted workspaces (the risk is in a workspace you *trust* without auditing its Python setting).
  - **Failure scenario:** Users rely on `VF14` failing CI with exit `1` based on the changelog, or assume the extension's default configuration prevents a trusted workspace's `.venv`/Python-extension setting from running.
  - **Suggested fix:** Change `CHANGELOG.md:51` to say `VF14` is a warning (and sets `complete: false`), add `VF14` to `verify.py`'s docstring, and qualify `extension/README.md:76,86-90` and `docs/design.md:102` consistently.

---

### Areas That Look Sound

- **Directory walk, personal-detail/key/seal scanning, and user config ([src/slk/checks.py](file:///<scratch>/kit-recheck2b/src/slk/checks.py), [src/slk/config.py](file:///<scratch>/kit-recheck2b/src/slk/config.py)):** Top-down pruned walk avoids virtualenvs/caches and never follows symlinks or Windows junctions/WSL reparse points; built-in regexes are linear-time; per-hit `[seal] allow` / `[scan] allow`, oversized-file guards, and dangling-link refusal in `write_template` are sound.
- **Manifest parsing and drafts checking ([src/slk/manifest.py](file:///<scratch>/kit-recheck2b/src/slk/manifest.py), [src/slk/drafts.py](file:///<scratch>/kit-recheck2b/src/slk/drafts.py)):** Strict TOML type validation fails closed with exit 2; fenced-code awareness, whole-word name matching, and sentence-boundary credit matching are sound.
- **Scaffolding ([src/slk/scaffold.py](file:///<scratch>/kit-recheck2b/src/slk/scaffold.py)):** `slk init` checks `os.path.lexists` (refusing dangling links), opens files exclusively with `"x"`, cleans up partial writes on failure, and strips newlines from step names embedded in comments.
- **Subprocess invocation and command injection ([src/slk/provenance.py](file:///<scratch>/kit-recheck2b/src/slk/provenance.py), [extension/src/runner.ts](file:///<scratch>/kit-recheck2b/extension/src/runner.ts)):** All subprocesses pass argument arrays with `shell=False`, `--` before user-entered `init` names, `-P` with `PYTHON*` env vars stripped, and `PATH`-only lookup for `git` and bare Python names (failing cleanly when unresolved).
- **Verify path containment ([src/slk/verify.py](file:///<scratch>/kit-recheck2b/src/slk/verify.py)):** Pre- and post-prefix `outside()` validation, `_inside()`, `_exists_exact()`, case-only mismatch errors, and retention of `rejected` entries are sound.
- **Extension workspace trust and diagnostics mapping ([extension/package.json](file:///<scratch>/kit-recheck2b/extension/package.json), [extension/src/mapping.ts](file:///<scratch>/kit-recheck2b/extension/src/mapping.ts), [extension/src/steps.ts](file:///<scratch>/kit-recheck2b/extension/src/steps.ts)):** `untrustedWorkspaces: false`, `machine`-scoped interpreter/kit settings, realpath-verified diagnostic placement, and step/drafts removal cleanup are sound.

---

### Verdict

**Yes — two blocking defects block a public release right now**, both introduced or left incomplete by `REVIEW-DIFF.patch`: **B1** breaks the Python unit test suite on Linux and macOS CI immediately (`test_git_is_found_on_path_only` creates a non-executable `git` file that `git_executable()` now skips), and **B2** allows a `<symlink>/..` path in `[stage] extra` to bypass both `_source_bound` and `_through_link` on Linux/macOS and stage arbitrary files outside the repository. Both fixes are small and localized; fixing them together with the major issues (**M1–M6** — especially passing `added` files into provenance, fixing the `--json` empty-command envelope and `docs/usage.md` contradiction, tightening `_source_bound` outside Git, aligning `check_step`/`stage` lock handling, surfacing `verify`'s `complete` flag in VS Code, and using `NamedTemporaryFile` in `verify --write`) will make 0.3.1 ready for public release.
