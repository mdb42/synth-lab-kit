"""Lets `python -m unittest` run from the repository root without installing: src/ and tests/ go on the path."""

import sys
from pathlib import Path

for p in (Path(__file__).resolve().parent, Path(__file__).resolve().parents[1] / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
