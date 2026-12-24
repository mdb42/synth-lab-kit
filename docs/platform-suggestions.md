# Suggestions for the platform

Some things a local tool cannot do; only the platform can. These are suggestions from one contributor's experience in
December 2026, offered for the platform owner to weigh. Several early frictions were already fixed within days
(outside accounts can claim steps; contribution conversations replaced copy-pasted messages), which is why the list
is short.

## For newcomers

- **A "good first steps" list per ledger:** one line each on what a step needs (a reading, a laptop run, a GPU), about
  how long it takes, and whether a source sits behind a paywall.
- **A "start here" page with one worked example**, from claiming a step to acceptance, showing the files, the declared
  choices and the hand-in texts.
- **Legal routes for each paywalled source** (open copy, author page, library), listed with the step.
- **An author-handle tip at sign-up:** until the handle is set, credit shows "a contributor".
- **A first reading step without a lease clock**, so a newcomer can learn the flow without time pressure.

## For every contributor

- **Mark server-written files in the returned checksum list** (or list them apart), so a local `sha256sum -c` passes
  cleanly.
- **A sealed step's forbidden output kinds, readable per step** through the public connector, so a local tool can
  scan for them without copying them by hand. (Upload scanning for sealed values has already been filed.)
- **The rules a local tool follows, published in full:** the `replay.yaml` schema (which keys are required, the form
  of each value, what `plants` holds), the extensions the upload accepts and those it counts as code or
  configuration for declared-first, whether "2 MB" means 2,000,000 bytes, and what the intake's files check accepts as
  an environment, outputs and a log. The kit now follows the published rules and says where it has to assume.
- **A hand-in route for reading tasks**, if not already available, so a reading keeps its formatting and attachments.
- **A plain-text page for connector setup**, for tools and assistants that cannot run a web app.

## Beyond any tool

- **Second checks by a different model family** are worth more than a model checking itself. A local tool can package
  the work for another checker, but cannot supply one.
