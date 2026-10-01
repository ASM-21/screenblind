"""Write the adversarial dispatch re-run to results/, once.

The re-run takes about 40 seconds. Recomputing it inside the claim guard made
every guard invocation, and so every test that invokes the guard, pay that
cost. Instead the results are written here and the guard reads them, with a
single test confirming the files still match what the code produces.

    PYTHONPATH=src python tools/run_robustness.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from gridsignal.ingest import load_all  # noqa: E402
from gridsignal.robustness import per_region, robustness_table  # noqa: E402

RESULTS = ROOT / "results"


def main() -> int:
    RESULTS.mkdir(exist_ok=True)
    regions = load_all()
    robustness_table(regions).round(6).to_csv(RESULTS / "robustness_table.csv", index=False)
    per_region(regions).round(6).to_csv(RESULTS / "robustness_per_region.csv")
    print("wrote results/robustness_table.csv, results/robustness_per_region.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
