# Changelog

## 0.4.0 (unreleased)

With slk 0.4.0, whose new findings (TY2, SZ4, DC0, DC1, FL1, RP0-RP3, HF1-HF6, HR2, HR3) show in the Problems panel
like any other: the extension takes each finding's rule and level from `slk` and does not reimplement any check. No
change to the extension's behaviour. Run "Check drafts" on `handin-drafts.md` to see the hand-in fields' limits.

Development tooling only (nothing in the packaged extension changes): npm `overrides` pin patched `minimatch`
(11.0.23+), `glob` (14.0.6+), `diff` (8.0.3+) and `serialize-javascript` (7.1.6+) under mocha 11 and vsce, which
clears the Dependabot alerts; `npm audit` reports none. mocha stays on 11: mocha 12 is ES-module only and needs
Node 20.19, newer than the Node in VS Code 1.90, the oldest version the integration tests run on.

## 0.3.2 (2026-12-24)

With slk 0.3.2. No change to the extension's behaviour: it takes each finding's level from `slk`, so `verify`'s VF6,
now an error, shows as one. Its README says to build the `.vsix` (there is no download) under a name without the
version (`--out synth-lab-kit.vsix`).

## 0.3.1 (not released separately; included in 0.3.2)

With slk 0.3.1; from the review in the kit's `docs/reviews/TRIAGE.md`.

- `synthLab.pythonPath` and `synthLab.kitPath` are user settings only (scope `machine`): a workspace's
  `.vscode/settings.json` can no longer choose what runs. Move them to your user settings if you set them per
  workspace.
- The editor's `PYTHONPATH`, `PYTHONHOME` and `PYTHONSTARTUP` are not passed on; the kit path (with `~` expanded) is
  the only `PYTHONPATH`. A bare `python` is looked up on `PATH`, never in the step folder; the default is `python3`
  outside Windows. An interpreter older than 3.11 gets a clear message.
- A result must name the command that was run and hold a findings list, and its exit code, `ok` and counts must agree
  with its findings; otherwise it is a failure, never a clean result.
- Findings are placed only on files inside the step (or the checked drafts file) and never on a folder; paths that
  leave the step go on `slk.toml` with their name. A failed run, or a step that is gone, clears its old diagnostics.
- `init` passes the folder name after `--`, so a name starting with `-` is a name. The timeout message gives the real
  time. The steps view also refreshes when a `handin-drafts.md` is created or deleted, and skips `.vscode-test` and
  other generated folders.
- After the re-check: an interpreter that does not resolve stops the run (no fallback to another one); `init` refuses
  a folder that leaves the workspace through a link; findings are mapped by real path; a deleted drafts file clears
  its diagnostics, and removing a step clears only that step's.
- After a second re-check: a result with a malformed finding or without counts or `ok` is a failure; `init` checks
  the new folder against the workspace folder (not only the folder it was started from); removing a step keeps the
  drafts results of a step nested in it. A verify that found no mismatch but did not compare every file is a warning,
  not "no errors".

## 0.3.0

The first version, released with slk 0.3.0.

- **Synthesis Lab steps** view in the Explorer: every step folder in the workspace with its last check result, its
  `slk.toml` and its `handin-drafts.md`.
- Commands: Check step, Check hand-in drafts, Stage step (into an empty folder or a fresh temporary one), Verify
  upload (an answer file, a `SHA256SUMS` list, or the clipboard), Start a new step folder, Show credit sentence.
- Findings in the Problems panel on the file and line `slk` names; findings without a file, or about a file that is
  not in the folder, on the step's `slk.toml`. The text form in the **Synthesis Lab** output channel.
- Status bar item for the active editor's step; click to check it.
- Run on save (off by default, debounced).
- Reads `slk`'s output contract: schema version 1 only (others refused with a clear message), unknown fields
  ignored, exit code 2 shown as a usage problem.
- No network calls, no credentials, never uploads or submits; runs only in trusted workspaces.
