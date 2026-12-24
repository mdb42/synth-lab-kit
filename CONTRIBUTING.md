# Contributing

Issues and pull requests are welcome.

- **Never include real contribution data**: no sealed or seeded values, no files from a contribution that has not been
  accepted, no private conversation text, and no personal details (user names, machine names, home paths, emails),
  in issues, pull requests, tests or docs. Make up a fictional example instead, as `examples/example-step/` does.
- **Evidence first.** A new check or command should answer a problem met in real use. Describe the problem
  generically, and add it to `docs/evidence.md` with the change.
- **Standard library only**, Python 3.11 or later. The kit makes no network calls and handles no credentials; changes
  that would alter that need discussion first.
- **Tests:** `python -m unittest` from the repository root (pytest also works). Add a test for each new rule or fix,
  using temporary folders and synthetic data.
- **The VS Code extension** (`extension/`, TypeScript) is a view over the command line: it runs `slk --json` and never
  reimplements a check. A new check belongs in `slk`. In `extension/`: `npm ci`, `npm run lint`, `npm test` (unit),
  `npm run test:integration` (a real VS Code with the real `slk`; needs Python 3.11+ on PATH).
- Keep messages short and say what a finding means and what to do about it.

By contributing you agree that your contribution is licensed under the MIT licence of this repository.
