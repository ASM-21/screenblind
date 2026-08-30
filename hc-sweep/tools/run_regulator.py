"""Resumable sweep of the regulated feeder population.

Two questions, neither answerable from the unregulated sweep:

1. **How much of the rejected 58% was rejected only because it had no
   regulator?** Those feeders are real, they exist in the field, and excluding
   them biased the sample toward short runs. This re-draws from the same box
   and gates on feasibility *with* a regulator.
2. **Does the screen stay conservative on them?** Long feeders had the lowest
   ratios in the unregulated sweep, so the feeders a regulator adds back are
   exactly the ones nearest to a counterexample.

Both regulator control modes are run on the same specs, so the bidirectional
and locked cases are paired rather than sampled separately.

    python tools/run_regulator.py --target 60 --chunk 12
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hcsweep.feeder import baseline_feasible  # noqa: E402
from hcsweep.regulator import (  # noqa: E402
    Regulator,
    baseline_feasible_with_regulator,
    hosting_capacity_regulated,
)
from hcsweep.sweep import sample_spec  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=60)
    ap.add_argument("--chunk", type=int, default=12)
    ap.add_argument("--seed", type=int, default=41)
    ap.add_argument("--out", default="regulator_sweep.csv")
    args = ap.parse_args()

    out = ROOT / args.out
    done = pd.read_csv(out) if out.exists() else pd.DataFrame()
    kept = len(done)
    if kept >= args.target:
        print(f"complete ({kept}/{args.target})")
        return 0

    consumed = int(done["draw_index"].max()) + 1 if kept else 0
    rng = np.random.default_rng(args.seed)
    for _ in range(consumed):
        sample_spec(rng)

    rows, draw, t0 = [], consumed, time.time()
    while len(rows) < args.chunk and kept + len(rows) < args.target:
        spec = sample_spec(rng)
        draw += 1
        reg = Regulator()

        plain_ok, _ = baseline_feasible(spec)
        reg_ok, why = baseline_feasible_with_regulator(spec, reg)
        if not reg_ok:
            continue

        row = {"draw_index": draw - 1, "feasible_without_regulator": plain_ok}
        for mode in ("bidirectional", "locked"):
            r = hosting_capacity_regulated(spec, Regulator(mode=mode))
            prefix = "bi" if mode == "bidirectional" else "lk"
            row[f"{prefix}_hosting_mw"] = r["hosting_mw"]
            row[f"{prefix}_ratio"] = r["ratio"]
            row[f"{prefix}_binding"] = r["binding"]
            row[f"{prefix}_tap"] = r["locked_tap"]
            row.update({k: v for k, v in r.items() if k in
                        ("length_km", "sc_mva", "peak_load_mw", "end_z_ohm",
                         "line_z_ohm", "source_z_ohm", "n_buses",
                         "fast_track_mw")})
        rows.append(row)

    frame = pd.concat([done, pd.DataFrame(rows)], ignore_index=True)
    frame.to_csv(out, index=False)
    print(f"+{len(rows)} ({len(frame)}/{args.target}), draws {draw}, "
          f"{time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
