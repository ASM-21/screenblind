"""Hosting capacity under voltage-deviation criteria (claim 9).

    python tools/run_deviation.py --sample regulated   # claim 5's 60 regulated feeders, ~7 min
    python tools/run_deviation.py --sample claim1      # claim 1's 300 feeders, ~10 min

SYNTHETIC: the feeders are this repo's synthetic populations, replayed from
their seeds by draw index. The design and predictions were committed in
docs/PREREGISTRATION-DEVIATION.md before this script was run on any of them.

Resumable: rows already in deviation_sweep.csv are skipped and progress is
written every 10 feeders.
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
sys.path.insert(0, str(ROOT / "tools"))

from hcsweep.deviation import deviation_hosting  # noqa: E402
from hcsweep.hosting import fast_track_limit, hosting_capacity  # noqa: E402
from hcsweep.regulator import Regulator  # noqa: E402
from hcsweep.sweep import sample_spec  # noqa: E402

REGULATOR_SEED = 41  # must match tools/run_regulator.py
OUT = ROOT / "deviation_sweep.csv"
KEY = ("sample", "tag", "draw_index")


def replay_regulated() -> list[tuple[pd.Series, object]]:
    rg = pd.read_csv(ROOT / "regulator_sweep.csv")
    rng = np.random.default_rng(REGULATOR_SEED)
    specs = [sample_spec(rng) for _ in range(int(rg.draw_index.max()) + 1)]
    out = []
    for _, r in rg.iterrows():
        s = specs[int(r.draw_index)]
        if abs(s.length_km - r.length_km) > 1e-9:
            raise SystemExit(f"replay mismatch at regulated draw {r.draw_index}")
        out.append((r, s))
    return out


def _done(have, sample, tag, draw) -> bool:
    return (sample, tag, str(int(draw))) in have


def rows_regulated(have: set):
    for r, s in replay_regulated():
        if _done(have, "regulated", "regulated", r.draw_index):
            continue
        reg = Regulator()
        d = deviation_hosting(s, float(r.bi_hosting_mw), reg)
        row = {"sample": "regulated", "tag": "regulated", "draw_index": int(r.draw_index),
               "length_km": s.length_km, "peak_load_mw": s.peak_load_mw,
               "fast_track_mw": fast_track_limit(s), "bi_hosting_mw": float(r.bi_hosting_mw),
               "regulator_dev_mw": d["regulator_dev_mw"], "reg_primary_dev_mw": d["primary_dev_mw"],
               "feasible_without_regulator": bool(r.feasible_without_regulator)}
        if row["feasible_without_regulator"]:
            plain = hosting_capacity(s).hosting_mw
            row["plain_hosting_mw"] = plain
            row["plain_primary_dev_mw"] = deviation_hosting(s, plain)["primary_dev_mw"]
        yield row


def rows_claim1(have: set):
    from run_siting import replay
    for tag in ("regulated", "explicit"):
        for r, s in replay(tag):
            if _done(have, "claim1", tag, r.draw_index):
                continue
            h = float(r.hosting_mw)
            yield {"sample": "claim1", "tag": tag, "draw_index": int(r.draw_index),
                   "length_km": s.length_km, "peak_load_mw": s.peak_load_mw,
                   "c1_fast_track_mw": fast_track_limit(s), "c1_hosting_mw": h,
                   "c1_primary_dev_mw": deviation_hosting(s, h)["primary_dev_mw"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", choices=("regulated", "claim1"), required=True)
    args = ap.parse_args()
    done = pd.read_csv(OUT) if OUT.exists() else pd.DataFrame()
    have = set(map(tuple, done[list(KEY)].astype(str).values)) if len(done) else set()
    # The generators skip finished feeders before computing anything.
    gen = rows_regulated(have) if args.sample == "regulated" else rows_claim1(have)
    rows, t0 = [], time.time()
    for row in gen:
        rows.append(row)
        if len(rows) % 10 == 0:
            pd.concat([done, pd.DataFrame(rows)], ignore_index=True).to_csv(OUT, index=False)
            print(f"{args.sample}: +{len(rows)}, {time.time() - t0:.0f}s", flush=True)
    pd.concat([done, pd.DataFrame(rows)], ignore_index=True).to_csv(OUT, index=False)
    print(f"{args.sample}: done, +{len(rows)}, {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
