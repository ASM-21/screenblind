"""Write the supplemental-review minimum-load screen results to CSV.

    python tools/run_supplemental.py            # per-feeder table (seconds)
    python tools/run_supplemental.py --hunt     # also the directed search (~4 min)

The per-feeder table replays the capacitor-bank sweep's specs from their seed,
so it pairs row for row with capbank_sweep.csv. The directed search attacks
this screen without any bank, starting from the corner the physics says is
most hostile: substation at the top of the ANSI band and load concentrated at
the head.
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

from hcsweep.feeder import FeederSpec, baseline_feasible  # noqa: E402
from hcsweep.hosting import hosting_capacity  # noqa: E402
from hcsweep.supplemental import (  # noqa: E402
    sectioned_factor,
    fast_track_to_minimum_load,
    minimum_load_allowance,
    section_factor,
)
from hcsweep.sweep import RANGES, sample_spec  # noqa: E402

CAPBANK_SEED = 59  # must match tools/run_capbank.py


def replay_specs(draws: set[int], seed: int = CAPBANK_SEED) -> dict[int, FeederSpec]:
    rng = np.random.default_rng(seed)
    out = {}
    for i in range(max(draws) + 1):
        s = sample_spec(rng)
        if i in draws:
            out[i] = s
    return out


def per_feeder(source: str = "capbank_sweep.csv", seed: int = CAPBANK_SEED) -> pd.DataFrame:
    cb = pd.read_csv(ROOT / source)
    specs = replay_specs(set(int(i) for i in cb.draw_index), seed)
    rows = []
    for _, r in cb.iterrows():
        s = specs[int(r.draw_index)]
        if abs(s.length_km - r.length_km) > 1e-9:
            raise SystemExit(f"spec replay does not match {source}: wrong seed?")
        sf = section_factor(s)
        row = {"draw_index": int(r.draw_index), "min_frac": s.min_daytime_load_frac,
               "taper": s.taper, "section_factor": sf,
               "headroom_fixed_pu": r.headroom_fixed_pu,
               "misapplied_fixed": bool(r.misapplied_fixed)}
        for mode in ("base", "fixed", "voltage"):
            feeder = fast_track_to_minimum_load(r[f"ratio_{mode}"], s.min_daytime_load_frac)
            row[f"ml_{mode}"] = feeder
            row[f"ml_sec_{mode}"] = feeder / sf
        rows.append(row)
    return pd.DataFrame(rows)


# Sectionalizer configurations tested against claim 7's own falsifier. Each is
# the list of device positions as fractions of the trunk. Positions past 0.9
# are excluded: with 6-16 load buses a device that close to the end can leave
# no bus downstream, an empty section that constrains nothing.
SECTIONALIZER_CONFIGS: dict[str, list[float]] = {
    "none": [],
    "1@0.50": [0.5],
    "1@0.67": [2 / 3],
    "2@0.33,0.67": [1 / 3, 2 / 3],
    "3@0.25,0.50,0.75": [0.25, 0.5, 0.75],
    "1@0.75": [0.75],
    "1@0.80": [0.80],
    "1@0.85": [0.85],
    "1@0.90": [0.90],
}
SAMPLES = (("original", "capbank_sweep.csv", CAPBANK_SEED),
           ("holdout", "capbank_holdout.csv", 61))


def sectionalizer_table() -> pd.DataFrame:
    """Permissive count under every sectionalizer configuration, both samples.

    Hosting capacity is physical and does not change with protection devices;
    only the screen's allowance does, so this needs no new power flows.
    """
    rows = []
    for sample, source, seed in SAMPLES:
        cb = pd.read_csv(ROOT / source)
        ok = cb[~cb.misapplied_fixed.astype(bool)]
        specs = replay_specs(set(int(i) for i in ok.draw_index), seed)
        ml = np.array([fast_track_to_minimum_load(r, specs[int(i)].min_daytime_load_frac)
                       for r, i in zip(ok.ratio_fixed, ok.draw_index)])
        for name, cuts in SECTIONALIZER_CONFIGS.items():
            f = np.array([sectioned_factor(specs[int(i)], cuts) for i in ok.draw_index])
            rows.append({"sample": sample, "config": name, "scored": len(ok),
                         "permissive": int((ml / f < 1).sum()),
                         "median_factor": float(np.median(f))})
    return pd.DataFrame(rows)


def _ratio(s: FeederSpec) -> float:
    if not baseline_feasible(s)[0]:
        return float("inf")
    return hosting_capacity(s, tol_mw=0.02).hosting_mw / minimum_load_allowance(s)


def directed_search() -> pd.DataFrame:
    lo = {k: v[0] for k, v in RANGES.items()}
    hi = {k: v[1] for k, v in RANGES.items()}
    starts = [
        FeederSpec(n_buses=15, length_km=hi["length_km"], sc_mva=lo["sc_mva"],
                   peak_load_mw=4.0, r_ohm_per_km=hi["r_ohm_per_km"],
                   x_ohm_per_km=hi["x_ohm_per_km"], max_i_ka=0.35,
                   min_daytime_load_frac=hi["min_daytime_load_frac"],
                   ltc_setpoint_pu=hi["ltc_setpoint_pu"], taper=hi["taper"]),
        FeederSpec(n_buses=15, length_km=12, sc_mva=200, peak_load_mw=6,
                   min_daytime_load_frac=0.4, ltc_setpoint_pu=1.05, taper=1.5),
    ]
    keys = ("ltc_setpoint_pu", "taper", "min_daytime_load_frac", "length_km",
            "peak_load_mw", "r_ohm_per_km", "max_i_ka")
    rows = []
    for i, best in enumerate(starts):
        br = _ratio(best)
        for key in keys:
            for v in np.linspace(*RANGES[key], 5):
                cand = replace(best, **{key: float(v)})
                r = _ratio(cand)
                if r < br - 1e-9:
                    best, br = cand, r
        rows.append({"start": i, "min_ratio": br, **{k: getattr(best, k) for k in keys},
                     "n_buses": best.n_buses, "sc_mva": best.sc_mva,
                     "x_ohm_per_km": best.x_ohm_per_km})
        print(f"start {i}: {br:.4f}", flush=True)
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hunt", action="store_true")
    ap.add_argument("--source", default="capbank_sweep.csv")
    ap.add_argument("--seed", type=int, default=CAPBANK_SEED)
    ap.add_argument("--out", default="supplemental_capbank.csv")
    args = ap.parse_args()
    per_feeder(args.source, args.seed).round(8).to_csv(ROOT / args.out, index=False)
    sectionalizer_table().round(8).to_csv(ROOT / "supplemental_sectionalizers.csv", index=False)
    print("wrote supplemental_sectionalizers.csv")
    print(f"wrote {args.out}")
    if args.hunt:
        directed_search().to_csv(ROOT / "supplemental_hunt.csv", index=False)
        print("wrote supplemental_hunt.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
