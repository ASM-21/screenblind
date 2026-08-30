"""Run the population sweep in resumable chunks.

Each invocation appends up to `--chunk` newly-kept feeders to the output CSV and
exits, so a long sweep survives execution-time limits. Re-running continues
from where the file left off, and the RNG is advanced deterministically by the
number of draws already consumed so results do not depend on chunk size.

    python tools/run_sweep.py --tag regulated --target 150 --chunk 40
    python tools/run_sweep.py --tag explicit --target 150 --chunk 40 --explicit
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
from hcsweep.hosting import hosting_capacity  # noqa: E402
from hcsweep.sweep import sample_spec  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--target", type=int, default=150)
    ap.add_argument("--chunk", type=int, default=40)
    ap.add_argument("--seed", type=int, default=17)
    ap.add_argument("--explicit", action="store_true")
    args = ap.parse_args()

    out = ROOT / f"sweep_{args.tag}.csv"
    existing = pd.read_csv(out) if out.exists() else pd.DataFrame()
    kept = len(existing)
    if kept >= args.target:
        print(f"{args.tag}: already have {kept}/{args.target}")
        return 0

    # Replay the draw sequence so chunking cannot change the sample.
    consumed = int(existing["draw_index"].max()) + 1 if kept else 0
    rng = np.random.default_rng(args.seed)
    for _ in range(consumed):
        sample_spec(rng, args.explicit)

    rows, draw = [], consumed
    t0 = time.time()
    while len(rows) < args.chunk and kept + len(rows) < args.target:
        spec = sample_spec(rng, args.explicit)
        ok, why = baseline_feasible(spec)
        if ok:
            row = hosting_capacity(spec).as_dict()
            row["draw_index"] = draw
            row["explicit_source"] = args.explicit
            rows.append(row)
        draw += 1

    frame = pd.concat([existing, pd.DataFrame(rows)], ignore_index=True)
    frame.to_csv(out, index=False)
    print(
        f"{args.tag}: +{len(rows)} kept ({len(frame)}/{args.target}), "
        f"draws consumed {draw}, {time.time() - t0:.0f}s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
