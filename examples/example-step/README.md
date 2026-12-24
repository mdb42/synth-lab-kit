# EX-COOLING: a fictional example step

**Everything here is made up**, for the synth-lab-kit quickstart and tests: the question, the source ("Journal of
Imaginary Thermals", 2031), the readings and the contributor "A. Example". It is laid out the way a real step folder
can be.

| File | What it is |
|---|---|
| `inputs.json` | Readings transcribed from the (fictional) source, with page and table. |
| `cooling.py` | The producer script. Its docstring declares every choice before the first run. |
| `result.json` | The output, with provenance: the script's hash, the input's hash, the environment. |
| `run.log` | What the run printed. |
| `sources/` | Local-only copies of sources. `slk stage` leaves PDFs out. |
| `handin-drafts.md` | The aiUse and note, drafted for a person to read before submitting. Never uploaded. |
| `slk.toml` | What to stage, the lock rule, which files are outputs, extra scan strings, the credit sentence. |
| `SHA256SUMS` | The checksum list a (fictional) upload returned, for `slk verify`. Never uploaded. |

## Status

- Choices declared in `cooling.py`; first and only run: gate passed.
- Second check (a different model family): transcription confirmed; no discrepancy.
- Staged and uploaded; `slk verify SHA256SUMS` matches every file but the platform's own DECLARATION.json.

## Replay

    python cooling.py

Standard library only; writes `result.json` and prints the log.
