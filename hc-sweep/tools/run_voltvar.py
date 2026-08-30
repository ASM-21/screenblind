"""Resumable population sweep of volt-var hosting-capacity uplift.

Each call appends up to `--chunk` newly-kept feeders and exits, so a long sweep
survives execution-time limits. The RNG is advanced by the number of draws
already consumed, so results do not depend on chunk size.

    python tools/run_voltvar.py --target 90 --chunk 20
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
from hcsweep.sweep import sample_spec  # noqa: E402
from hcsweep.voltvar import VoltVar, uplift  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=90)
    ap.add_argument("--chunk", type=int, default=20)
    ap.add_argument("--seed", type=int, default=23)
    ap.add_argument("--s-over-p", type=float, default=1.1136)
    ap.add_argument("--out", default="voltvar_sweep.csv")
    args = ap.parse_args()

    out = ROOT / args.out
    existing = pd.read_csv(out) if out.exists() else pd.DataFrame()
    kept = len(existing)
    if kept >= args.target:
        print(f"already have {kept}/{args.target}")
        return 0

    consumed = int(existing["draw_index"].max()) + 1 if kept else 0
    rng = np.random.default_rng(args.seed)
    for _ in range(consumed):
        sample_spec(rng)

    vv = VoltVar(s_rating_factor=args.s_over_p)
    rows, draw = [], consumed
    t0 = time.time()
    while len(rows) < args.chunk and kept + len(rows) < args.target:
        spec = sample_spec(rng)
        if baseline_feasible(spec)[0]:
            row = uplift(spec, vv)
            row["draw_index"] = draw
            row["s_over_p"] = args.s_over_p
            rows.append(row)
        draw += 1

    frame = pd.concat([existing, pd.DataFrame(rows)], ignore_index=True)
    frame.to_csv(out, index=False)
    print(
        f"+{len(rows)} kept ({len(frame)}/{args.target}), "
        f"draws {draw}, {time.time() - t0:.0f}s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
