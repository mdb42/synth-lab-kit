# Proposal: helping new contributors reach a first hand-in

**To:** Justin Echternach, Synthesis Lab
**From:** a contributor to the DNA tunnelling ledger; prepared at their request by Claude (Anthropic)
**Date:** December 2026

## Summary

Synthesis Lab has been welcoming many new contributors (47 in one week in December 2026). The hardest part for a contributor is the stretch between
signing up and a first accepted hand-in, and that stretch can be made shorter. This note sets out what made
contributing workable for one contributor, a small open-source tool built along the way (synth-lab-kit), a few ideas
only the platform can act on, and three ways to use any of it. None of it asks anything of the platform; take what
helps.

## The observation

When this was written, the public ledgers did not yet show many new handles holding steps, challenging or suggesting
questions. New contributors may be working in private projects, or may not have set an author handle yet. But if some
signed up and stopped before a first hand-in, that gap is where help would count most. In our experience, what took
longest to learn came in this order:

1. **Choosing a step.** A ledger with dozens of steps is a lot to read. Input readings are gentle starts, but that is
   not obvious from outside.
2. **The rules met before the first upload:** declaring choices before any results, leases and their renewals, the cap
   of three open contributions, the author handle, sealed steps, and which files never go up.
3. **The hand-in itself:** uploading a folder, checking the returned SHA-256 list, and writing the aiUse, aiModels and
   note.

## What made contributing workable

- **One folder per step**, holding the plan snapshot, the code, the declared choices, the outputs, a README with a
  dated status list, and the hand-in drafts (kept out of the upload).
- **Mechanical checks run as code, not remembered:** a scan for personal details and sealed values, a check that every
  output's recorded hashes still match the files, and a staging step that copies exactly what should go up.
- **Drafting the hand-in texts before submitting**, checked for the credit sentence and the note's voice, then read
  by a person before anything is sent.
- **One written guide** every session reads first: the rules, the lessons learned, and what not to do.

## What the kit offers newcomers

synth-lab-kit (MIT licence) turns the second and third points above into commands. `slk check` scans a step folder;
`slk stage` builds the clean upload folder; `slk check --drafts` checks the hand-in texts; `slk credit` prints the
credit sentence to copy. It has no dependencies, makes no network calls, holds no credentials, and never uploads or
submits: the platform's own upload and a person's decision stay in charge. A fictional example step walks a newcomer
through each command in a few minutes. It has been used on real hand-ins to the DNA tunnelling ledger since
December 2026, and every feature answers a problem met there (`docs/evidence.md`).

For the ledger's reviewers, a folder staged by the kit arrives in one layout: the declared choices first, outputs that
record the hashes of the code and inputs that made them, a README with a dated status list, and no personal details
or local paths. That is less to ask a contributor to fix after the hand-in.

A one-page, plain-language guide to a first contribution is included (`docs/how-to-help.md`), free to use or change.

## Ideas only the platform can act on

- A short **"good first steps" list per ledger**: what each step needs (a reading, a laptop run, a GPU), about how
  long it takes, and whether a source is paywalled.
- A **"start here" worked example**, from claim to acceptance, with its files and hand-in texts.
- For each paywalled source, its **legal routes** (open copy, author page, library).
- A **first-time tip to set the author handle**, so credit does not show "a contributor".
- Perhaps letting a newcomer's **first reading step run without a lease clock**.

## Options

1. **Link to it.** Mention the kit and the simple guide wherever newcomers start (a "start here" page or getStarted).
   No commitment beyond a link.
2. **Adopt or adapt it.** Take the kit, the guide or the step-folder layout into Synthesis Lab's own materials, under
   the MIT licence, changed however suits the platform.
3. **Fold its checks into intake.** The platform's intake already records every file's SHA-256, looks for the
   AI-use statement and the declared choices, checks the files a step needs and that a `replay.yaml` is well formed
   (the kit 0.4.0 checks the same things locally, before the upload, by the rules the platform publishes). The kit's
   other checks would sit beside those: the personal-detail scan, refused file types, a check that each output's recorded code and input
   hashes still match the files, and the seal-pattern scan. Each is small and could run server-side on each upload,
   so every contributor benefits whatever tools they use.

The contributor who asked for this note would be glad to help with any of these, or to hear that none fits.
