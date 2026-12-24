aiModels: [
  {"model": "Example Model 1 (fictional)", "role": "wrote"},
  {"model": "Example Model 1 (fictional)", "role": "ran"},
  {"model": "Example Model 1 (fictional)", "role": "wrote-text"},
  {"model": "Another Model 2 (fictional)", "role": "checked"}
]

## aiUse

Example Model 1 transcribed Table 1 of the source into inputs.json, wrote cooling.py with its declared choices
before the first run, ran it once and drafted this text. Another Model 2, a different model family, checked the
transcription against the source and recomputed k by hand for two readings; it was not shown the result first.
I, A. Example (@a-example), read and approved these texts; I did not write or verify the analysis.

## note

Inputs: Table 1, p. 14 of the source, transcribed into inputs.json (its sha256 is recorded in result.json).
Declared choices are in the docstring of cooling.py, committed before the first run. Gate: largest residual under
0.5 degC for each mug; passed (0.243 and 0.168 degC). Reading: k ratio with milk over black 0.912. Replay:
`python cooling.py` (standard library only, under a second). The second check agreed with the transcription and
found no discrepancy; one question for the ledger owner: is the 30 min reading in Table 1 rounded to 0.1 degC like
the others?
