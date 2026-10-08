"""Exploratory analysis of claim 8, written after its data existed.

    python tools/run_siting_explore.py               # closed form vs power flow (~30 s)
    python tools/run_siting_explore.py --neighborhood  # scan around the hunt minimum (~2 min)
    python tools/run_siting_explore.py --section-hunt  # claim 8's falsifier (~25 min)

SYNTHETIC. Same replayed feeders as tools/run_siting.py.

NOT PRE-REGISTERED. docs/PREREGISTRATION-SITING.md fixed claim 8's predictions
before any end-siting data existed; nothing here scores them. This asks three
questions the registered design did not:

1. Does the closed form in hcsweep.headroom (headroom * V^2 / R at the point of
   interconnection) predict end-sited hosting capacity, and so predict where
   the 15% screen fails, without a power flow? -> siting_explore.csv
2. How large is the permissive region around the directed search's minimum?
   One parameter at a time over claim 2's 7-point grid, real power flows.
   -> siting_neighborhood.csv
3. Claim 8's own falsifier: is there a feeder in the box where even the
   per-section reading (sectionalizer at mid-feeder) admits an end project the
   feeder cannot host? Claim 2's coordinate descent and corners, plus the
   end-siting minimum as a fourth start. -> siting_section_hunt.csv
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from hcsweep.headroom import (  # noqa: E402
    hosting_estimate_mw,
    poi_headroom_pu,
    poi_resistance_ohm,
    screen_rise_pu,
)
from hcsweep.hunt import SEARCH_KEYS, adversarial_corners, ratio_of  # noqa: E402
from hcsweep.siting import tail_section_share  # noqa: E402
from hcsweep.sweep import RANGES  # noqa: E402
from run_siting import replay, spec_from_hunt  # noqa: E402

EXPLORE_CSV = ROOT / "siting_explore.csv"
NEIGHBORHOOD_CSV = ROOT / "siting_neighborhood.csv"
SECTION_HUNT_CSV = ROOT / "siting_section_hunt.csv"
SECTION_CUT = 0.5


def _row(spec, **extra) -> dict:
    h = poi_headroom_pu(spec)
    return {**extra, "headroom_end_pu": h, "r_poi_ohm": poi_resistance_ohm(spec),
            "screen_rise_pu": screen_rise_pu(spec),
            "hc_end_est_mw": hosting_estimate_mw(spec, headroom=h)}


def explore() -> pd.DataFrame:
    sit = pd.read_csv(ROOT / "siting_sweep.csv")
    rows = []
    for tag in ("regulated", "explicit"):
        mine = sit[sit.tag == tag].set_index("draw_index")
        for row, spec in replay(tag):
            d = int(row.draw_index)
            if d not in mine.index:
                continue
            rows.append(_row(spec, source=tag, draw_index=d,
                             hc_end_mw=float(mine.at[d, "hc_end_mw"]),
                             binding_end=mine.at[d, "binding_end"],
                             fast_track_mw=float(mine.at[d, "fast_track_mw"])))
    hunt = pd.read_csv(ROOT / "siting_hunt.csv")
    for _, h in hunt.iterrows():
        rows.append(_row(spec_from_hunt(h), source="hunt", draw_index=int(h.corner),
                         hc_end_mw=float(h.hc_end_mw), binding_end=h.binding_end,
                         fast_track_mw=float(h.fast_track_mw)))
    return pd.DataFrame(rows)


def neighborhood(grid: int = 7) -> pd.DataFrame:
    """End-sited ratio moving one parameter at a time from the hunt minimum."""
    hunt = pd.read_csv(ROOT / "siting_hunt.csv")
    base = spec_from_hunt(hunt.sort_values("min_ratio").iloc[0])
    rows = []
    for key, (lo, hi) in RANGES.items():
        for v in np.linspace(lo, hi, grid):
            s = replace(base, **{key: float(v)})
            rows.append({"param": key, "value": float(v),
                         "at_minimum": bool(np.isclose(v, getattr(base, key))),
                         "end_ratio": ratio_of(s, "end")})
        print(f"{key}: done", flush=True)
    return pd.DataFrame(rows)


def section_ratio(spec) -> float:
    """End-sited hosting capacity over 15% of the tail section's own peak."""
    r = ratio_of(spec, "end")
    return r / tail_section_share(spec, SECTION_CUT) if np.isfinite(r) else float("inf")


def section_hunt(rounds: int = 3, grid: int = 7) -> pd.DataFrame:
    hunt = pd.read_csv(ROOT / "siting_hunt.csv")
    starts = [*adversarial_corners(), spec_from_hunt(hunt.sort_values("min_ratio").iloc[0])]
    rows = []
    for k, start in enumerate(starts):
        best, best_r = start, section_ratio(start)
        for _ in range(rounds):
            improved = False
            for key in SEARCH_KEYS:
                for v in np.linspace(*RANGES[key], grid):
                    cand = replace(best, **{key: float(v)})
                    r = section_ratio(cand)
                    if r < best_r - 1e-9:
                        best, best_r, improved = cand, r, True
            if not improved:
                break
        rows.append({"start": k, "section_ratio": best_r,
                     "feeder_ratio": ratio_of(best, "end"),
                     "tail_share": tail_section_share(best, SECTION_CUT),
                     **{f"spec_{key}": getattr(best, key) for key in (*RANGES, "n_buses")}})
        print(f"start {k}: per-section ratio {best_r:.4f}", flush=True)
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--neighborhood", action="store_true")
    ap.add_argument("--section-hunt", action="store_true")
    args = ap.parse_args()
    if args.section_hunt:
        section_hunt().round(8).to_csv(SECTION_HUNT_CSV, index=False)
        print(f"wrote {SECTION_HUNT_CSV.name}")
    elif args.neighborhood:
        neighborhood().round(8).to_csv(NEIGHBORHOOD_CSV, index=False)
        print(f"wrote {NEIGHBORHOOD_CSV.name}")
    else:
        explore().round(8).to_csv(EXPLORE_CSV, index=False)
        print(f"wrote {EXPLORE_CSV.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
