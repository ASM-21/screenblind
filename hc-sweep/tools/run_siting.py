"""Re-evaluate claim 1's 300 feeders with the generation moved to the feeder end.

    python tools/run_siting.py --tag regulated --chunk 25   # resumable, ~10 s per feeder
    python tools/run_siting.py --tag explicit --chunk 25
    python tools/run_siting.py --hunt --corner 0           # directed search, one corner per call

SYNTHETIC: the feeders are claim 1's synthetic population, replayed from seed 17
by draw index, so every row pairs with a row of sweep_<tag>.csv. The design and
predictions were committed in docs/PREREGISTRATION-SITING.md before this script
was run on any of them.

Population rows go to siting_sweep.csv; the directed search to siting_hunt.csv.
Both are appended a chunk at a time so a run survives execution-time limits.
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

from hcsweep.feeder import FeederSpec  # noqa: E402
from hcsweep.hosting import hosting_capacity  # noqa: E402
from hcsweep.hunt import adversarial_corners, coordinate_descent  # noqa: E402
from hcsweep.siting import (  # noqa: E402
    FAULT_MULTIPLES,
    der_buses,
    eligibility_mw,
    evaluate_siting,
    fast_track_set_mw,
    fault_screen_mw,
)
from hcsweep.sweep import RANGES, sample_spec  # noqa: E402

SWEEP_SEED = 17  # must match tools/run_sweep.py
SUMMARY_COLS = ("n_buses", "length_km", "sc_mva", "peak_load_mw", "end_z_ohm")
SITING_CSV = ROOT / "siting_sweep.csv"
HUNT_CSV = ROOT / "siting_hunt.csv"


def replay(tag: str) -> list[tuple[pd.Series, FeederSpec]]:
    """claim 1's rows for `tag`, each with its spec rebuilt from the seed."""
    sw = pd.read_csv(ROOT / f"sweep_{tag}.csv")
    explicit = bool(sw.explicit_source.iloc[0])
    rng = np.random.default_rng(SWEEP_SEED)
    specs = [sample_spec(rng, explicit) for _ in range(int(sw.draw_index.max()) + 1)]
    out = []
    for _, row in sw.iterrows():
        s = specs[int(row.draw_index)]
        got = s.summary()
        for c in SUMMARY_COLS:
            if abs(float(got[c]) - float(row[c])) > 1e-9:
                raise SystemExit(f"replay mismatch on {tag} draw {row.draw_index}: {c}")
        out.append((row, s))
    return out


def population(tag: str, chunk: int) -> int:
    done = pd.read_csv(SITING_CSV) if SITING_CSV.exists() else pd.DataFrame()
    have = set(done.draw_index[done.tag == tag]) if len(done) else set()
    rows, t0 = [], time.time()
    for row, s in replay(tag):
        if int(row.draw_index) in have:
            continue
        r = {"tag": tag, "draw_index": int(row.draw_index),
             "n_buses": s.n_buses, "length_km": s.length_km, "peak_load_mw": s.peak_load_mw,
             "sc_mva": s.sc_mva, "taper": s.taper, "ltc_setpoint_pu": s.ltc_setpoint_pu,
             "min_daytime_load_frac": s.min_daytime_load_frac,
             "hc_uniform_mw": float(row.hosting_mw), "binding_uniform": row.binding}
        r.update(evaluate_siting(s))
        rows.append(r)
        if len(rows) >= chunk:
            break
    frame = pd.concat([done, pd.DataFrame(rows)], ignore_index=True)
    frame.to_csv(SITING_CSV, index=False)
    n = int((frame.tag == tag).sum())
    print(f"{tag}: +{len(rows)} ({n}/150), {time.time() - t0:.0f}s", flush=True)
    return n


def hunt_corner(i: int) -> None:
    """Claim 2's coordinate descent from adversarial corner `i`, generation at the end."""
    start = adversarial_corners()[i]
    t0 = time.time()
    spec, ratio = coordinate_descent(start, placement="end")
    row = {"corner": i, "min_ratio": ratio, "seconds": round(time.time() - t0)}
    row.update({f"spec_{k}": getattr(spec, k) for k in (*RANGES, "n_buses")})
    if np.isfinite(ratio):
        res = hosting_capacity(spec, der_buses=der_buses(spec, "end"))
        uni = hosting_capacity(spec)
        row.update(hc_end_mw=res.hosting_mw, binding_end=res.binding,
                   hc_uniform_mw=uni.hosting_mw, fast_track_mw=res.fast_track_mw,
                   eligibility_end_mw=eligibility_mw(spec, spec.length_km),
                   stiffness_ratio=spec.stiffness_ratio)
        for k in FAULT_MULTIPLES:
            row[f"fault_screen_end_k{k:g}_mw"] = fault_screen_mw(spec, spec.length_km, k)
            row[f"ft_set_end_k{k:g}_mw"] = fast_track_set_mw(spec, spec.length_km, k)
    done = pd.read_csv(HUNT_CSV) if HUNT_CSV.exists() else pd.DataFrame()
    if len(done) and i in set(done.corner):
        done = done[done.corner != i]
    frame = pd.concat([done, pd.DataFrame([row])], ignore_index=True).sort_values("corner")
    frame.to_csv(HUNT_CSV, index=False)
    print(f"corner {i}: min ratio {ratio:.4f}, {row['seconds']}s", flush=True)


def spec_from_hunt(row: pd.Series) -> FeederSpec:
    kw = {k: float(row[f"spec_{k}"]) for k in RANGES}
    return FeederSpec(n_buses=int(row.spec_n_buses), **kw)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", choices=("regulated", "explicit"))
    ap.add_argument("--chunk", type=int, default=25)
    ap.add_argument("--hunt", action="store_true")
    ap.add_argument("--corner", type=int)
    args = ap.parse_args()
    if args.hunt:
        corners = [args.corner] if args.corner is not None else range(len(adversarial_corners()))
        for i in corners:
            hunt_corner(i)
        return 0
    if not args.tag:
        ap.error("--tag is required unless --hunt")
    population(args.tag, args.chunk)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
