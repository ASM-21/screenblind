"""Actively hunt for a counterexample instead of trusting a random sample.

The population sweep found the Fast Track screen conservative in 300 of 300
valid feeders. That is evidence, but random sampling from a broad box mostly
draws from the middle of the space, and the atlas lesson was precisely that a
sample can miss the region where a claim breaks.

So this module goes looking. It minimizes the screen-conservatism ratio
directly, by coordinate descent over the parameter box, starting from many
random restarts and from hand-constructed adversarial corners. If a feeder
exists inside the stated ranges where the 15% screen is *not* conservative
(ratio < 1), this is what should find it.

A failure to find one is a much stronger statement than 300 random draws.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from .feeder import FeederSpec, baseline_feasible
from .hosting import hosting_capacity
from .siting import der_buses
from .sweep import N_BUSES, RANGES

# Parameters the search is allowed to move, and their bounds.
SEARCH_KEYS = tuple(RANGES)


def ratio_of(spec: FeederSpec, placement: str = "uniform") -> float:
    """Screen conservatism, or +inf for a feeder that is not valid at baseline.

    `placement` is "uniform" (claims 1-2), "tail_quarter" or "end" (claim 8);
    see siting.der_buses.
    """
    ok, _ = baseline_feasible(spec)
    if not ok:
        return float("inf")
    r = hosting_capacity(spec, der_buses=der_buses(spec, placement)).ratio
    return float(r) if np.isfinite(r) else float("inf")


def adversarial_corners() -> list[FeederSpec]:
    """Hand-built specs aimed at making the screen look permissive.

    The screen allows 15% of peak load. To beat it, a feeder needs a large peak
    load (big allowance) paired with a small hosting capacity (weak feeder), so
    every corner here pushes load up and electrical capability down.
    """
    hi = {k: v[1] for k, v in RANGES.items()}
    lo = {k: v[0] for k, v in RANGES.items()}
    common = dict(n_buses=N_BUSES[1] - 1)

    return [
        # Heaviest load on the longest, weakest, thinnest feeder.
        FeederSpec(
            length_km=hi["length_km"],
            sc_mva=lo["sc_mva"],
            peak_load_mw=hi["peak_load_mw"],
            r_ohm_per_km=hi["r_ohm_per_km"],
            x_ohm_per_km=hi["x_ohm_per_km"],
            max_i_ka=lo["max_i_ka"],
            min_daytime_load_frac=lo["min_daytime_load_frac"],
            ltc_setpoint_pu=hi["ltc_setpoint_pu"],
            **common,
        ),
        # Same, but with the LTC low so there is voltage headroom (feasible
        # baseline) while still leaving little DER room.
        FeederSpec(
            length_km=hi["length_km"],
            sc_mva=lo["sc_mva"],
            peak_load_mw=hi["peak_load_mw"],
            r_ohm_per_km=hi["r_ohm_per_km"],
            x_ohm_per_km=hi["x_ohm_per_km"],
            max_i_ka=lo["max_i_ka"],
            min_daytime_load_frac=hi["min_daytime_load_frac"],
            ltc_setpoint_pu=lo["ltc_setpoint_pu"],
            **common,
        ),
        # Thermally tight: heavy load, thin conductor, short line.
        FeederSpec(
            length_km=lo["length_km"],
            sc_mva=hi["sc_mva"],
            peak_load_mw=hi["peak_load_mw"],
            max_i_ka=lo["max_i_ka"],
            min_daytime_load_frac=lo["min_daytime_load_frac"],
            ltc_setpoint_pu=lo["ltc_setpoint_pu"],
            **common,
        ),
    ]


def coordinate_descent(
    start: FeederSpec, rounds: int = 3, grid: int = 7, placement: str = "uniform"
) -> tuple[FeederSpec, float]:
    """Greedily move one parameter at a time to reduce the ratio."""
    best, best_r = start, ratio_of(start, placement)

    for _ in range(rounds):
        improved = False
        for key in SEARCH_KEYS:
            lo, hi = RANGES[key]
            for v in np.linspace(lo, hi, grid):
                cand = replace(best, **{key: float(v)})
                r = ratio_of(cand, placement)
                if r < best_r - 1e-9:
                    best, best_r, improved = cand, r, True
        if not improved:
            break
    return best, best_r


def hunt(
    n_restarts: int = 6,
    seed: int = 5,
    explicit_source_impedance: bool = False,
    placement: str = "uniform",
) -> pd.DataFrame:
    """Run the full counterexample search and report every local minimum found."""
    rng = np.random.default_rng(seed)
    starts = [
        replace(s, explicit_source_impedance=explicit_source_impedance)
        for s in adversarial_corners()
    ]
    for _ in range(n_restarts):
        kw = {k: float(rng.uniform(*v)) for k, v in RANGES.items()}
        kw["n_buses"] = int(rng.integers(*N_BUSES))
        kw["explicit_source_impedance"] = explicit_source_impedance
        starts.append(FeederSpec(**kw))

    rows = []
    for i, start in enumerate(starts):
        spec, r = coordinate_descent(start, placement=placement)
        if not np.isfinite(r):
            continue
        row = hosting_capacity(spec, der_buses=der_buses(spec, placement)).as_dict()
        row.update(
            start_kind="corner" if i < len(adversarial_corners()) else "random",
            min_ratio=r,
            explicit_source=explicit_source_impedance,
            placement=placement,
            **{f"spec_{k}": getattr(spec, k) for k in (*RANGES, "n_buses")},
        )
        rows.append(row)
    return pd.DataFrame(rows)


def summarize_hunt(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"n_starts": 0, "counterexample_found": False}
    best = df.loc[df["min_ratio"].idxmin()]
    return {
        "n_starts": int(len(df)),
        "min_ratio_found": float(df["min_ratio"].min()),
        "counterexample_found": bool((df["min_ratio"] < 1.0).any()),
        "best_binding": str(best["binding"]),
        "best_peak_load_mw": float(best["peak_load_mw"]),
        "best_length_km": float(best["length_km"]),
        "best_hosting_mw": float(best["hosting_mw"]),
        "best_fast_track_mw": float(best["fast_track_mw"]),
    }
