"""EX-COOLING (a FICTIONAL example step for synth-lab-kit): does milk slow the cooling of coffee?

Fits Newton's law of cooling, T(t) = T_env + (T0 - T_env) exp(-k t), to the readings transcribed in inputs.json,
for each mug, and reports k with the ratio k_milk / k_black.

Declared choices (made before the first run):
  - k is the least-squares slope of -ln((T - T_env) / (T0 - T_env)) against t, through the origin.
  - All readings are used; none is dropped.
  - Gate: the fit's largest residual is under 0.5 degC for each mug, else the reading is "no fit".
Self-tests: the fit recovers k exactly from noise-free data; 212 degF converts to exactly 100 degC.

Replay:  python cooling.py      (standard library only; writes result.json and prints the log)
"""

import hashlib
import json
import math
import platform
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fit_k(readings, t_env):
    t0, temp0 = readings[0]
    xs = [t - t0 for t, _ in readings]
    ys = [-math.log((temp - t_env) / (temp0 - t_env)) for _, temp in readings]
    k = sum(x * y for x, y in zip(xs, ys)) / sum(x * x for x in xs)
    resid = max(abs(t_env + (temp0 - t_env) * math.exp(-k * x) - temp) for x, (_, temp) in zip(xs, readings))
    return k, resid


def f_to_c(f):
    return (f - 32) * 5 / 9


def self_test():
    exact = [[t, 20 + 60 * math.exp(-0.05 * t)] for t in (0, 4, 9, 16)]
    k, _ = fit_k(exact, 20.0)
    assert abs(k - 0.05) < 1e-12, k
    assert f_to_c(212) == 100.0
    return "passed"


def main():
    inputs = HERE / "inputs.json"
    data = json.loads(inputs.read_text(encoding="utf-8"))
    log = [f"self-test: {self_test()}"]
    result = {"step": "EX-COOLING (fictional example)", "k_per_min": {}, "max_residual_C": {}}
    for mug, readings in data["readings_C"].items():
        k, resid = fit_k(readings, data["ambient_C"])
        result["k_per_min"][mug] = round(k, 5)
        result["max_residual_C"][mug] = round(resid, 3)
        log.append(f"{mug}: k = {k:.5f} /min, largest residual {resid:.3f} degC")
    gate = all(r < 0.5 for r in result["max_residual_C"].values())
    ratio = result["k_per_min"]["with_milk"] / result["k_per_min"]["black"]
    result["reading"] = {"k_ratio_milk_over_black": round(ratio, 3), "gate_passed": gate}
    log.append(f"gate (residuals < 0.5 degC): {'passed' if gate else 'failed'}; k ratio {ratio:.3f}")
    result["provenance"] = {
        "code_sha256": sha256(Path(__file__).resolve()),
        "inputs": [{"file": "inputs.json", "sha256": sha256(inputs)}],
        "environment": {"python": platform.python_version(), "implementation": platform.python_implementation()},
    }
    (HERE / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(log))


if __name__ == "__main__":
    sys.exit(main())
