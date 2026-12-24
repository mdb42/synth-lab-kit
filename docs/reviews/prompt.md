You are reviewing a small open-source project before its first public release. The project is in the current folder (and only this folder): a Python command-line tool `slk` (src/slk/, tests in tests/) that checks a local "step folder" before a contributor hands files in to a research platform, stages the files to upload, verifies an upload answer against local files, and scaffolds new step folders; plus a VS Code extension (extension/, TypeScript) that runs `slk --json` and shows the results. Docs are in README.md, docs/ and extension/README.md. CI is .github/workflows/test.yml.

Read the code, tests and docs in this folder only. Do not modify any file, and do not run the code, its tests or any build; reason from the source (read-only commands that only read files are fine where your tools need them).

Review for:
1. Correctness bugs in the CLI commands (check, stage, verify, init, config, credit) and in the extension.
2. Security: how the extension invokes subprocesses (argument handling, which interpreter/executable it runs, shell use, command injection), path traversal in stage/verify/init (paths from an upload answer, `--out`, step names, manifest entries), VS Code workspace trust (settings an untrusted workspace could set to run code), symlinks and junctions during the folder walk and staging.
3. Robustness on Windows, macOS and Linux: path separators, case sensitivity, line endings, encodings, long paths, permissions, unreadable files.
4. The JSON contract between the CLI and the extension (schema_version 1): fields the extension relies on that the CLI may not emit, exit-code handling, malformed or partial output, version skew.
5. Test gaps: important behaviour with no test.
6. Documentation that overclaims (says the tool does or guarantees something the code does not).
7. Anything else that would embarrass a public release (packaging metadata, licence, leftover debugging, broken links, confusing UX).

Report each finding as:
- ID (R1, R2, ...)
- Severity: blocking (must fix before public release), major (should fix), or minor
- Location: file:line (one or more)
- What is wrong
- A concrete failure scenario (inputs, steps, and what goes wrong)
- Suggested fix (brief)

Order findings by severity. Be specific and do not pad: if an area looks sound, say so in one line. End with a short overall assessment.
