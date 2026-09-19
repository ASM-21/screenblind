"""Assemble the cross-region tables, gated on whether the MEF is identified.

The gate matters. In a hydro-dominated grid the marginal unit is itself
near-zero-carbon, so the first-difference regression has almost nothing to
explain: BPAT fits at R2 = 0.08 with a pooled MEF near 5 kg/MWh. Percentage
changes computed against a baseline that small explode into meaningless
three-digit numbers. Any region below `MIN_R2` is reported but flagged, and
its percentages are excluded from the headline range.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .dispatch import Flexible, atlas
from .breakeven import criterion_table
from .ingest import RegionData, inventory, load_all
from .marginal import fit_table, signal_table

MIN_R2 = 0.5


def identified(regions: dict[str, RegionData]) -> pd.DataFrame:
    fits = fit_table(regions)
    fits["mef_identified"] = fits["r2"] >= MIN_R2
    return fits


def headline(regions: dict[str, RegionData] | None = None,
             flex: Flexible | None = None) -> dict[str, pd.DataFrame]:
    regions = regions or load_all()
    fits = identified(regions)
    disp = atlas(regions, flex=flex)

    keep = dict(zip(fits["region"], fits["mef_identified"]))
    disp["mef_identified"] = disp["region"].map(keep)

    avg_on_marg = disp[
        (disp.optimized_on == "average") & (disp.scored_on == "marginal")
    ].copy()
    marg_on_marg = disp[
        (disp.optimized_on == "marginal") & (disp.scored_on == "marginal")
    ].copy()

    penalty = avg_on_marg.merge(
        marg_on_marg[["region", "pct_change"]].rename(
            columns={"pct_change": "marginal_signal_pct"}
        ),
        on="region",
    )
    penalty = penalty.rename(columns={"pct_change": "average_signal_pct"})
    penalty["swing_points"] = (
        penalty["average_signal_pct"] - penalty["marginal_signal_pct"]
    )

    crit = criterion_table(regions, flex=flex)
    penalty = penalty.merge(
        crit[["region", "block_spread", "margin", "pays", "achieved_spread",
              "inverted"]],
        on="region",
    )

    return {
        "inventory": inventory(regions),
        "fits": fits,
        "signals": signal_table(regions),
        "dispatch": disp,
        "criterion": crit,
        "penalty": penalty[
            [
                "region",
                "average_signal_pct",
                "marginal_signal_pct",
                "swing_points",
                "frac_days_worse",
                "mef_identified",
                "block_spread",
                "margin",
                "pays",
                "achieved_spread",
                "inverted",
            ]
        ],
    }


def summarize(tables: dict[str, pd.DataFrame]) -> dict:
    """The few numbers the README quotes, computed once."""
    pen = tables["penalty"]
    ok = pen[pen.mef_identified]
    fits = tables["fits"]
    sig = tables["signals"]

    return {
        "n_regions": len(pen),
        "n_identified": int(ok.shape[0]),
        # False at 13 regions. It was True at the 7 US regions alone, which is
        # why the region set is now the full set by default.
        "all_regions_worse_on_marginal": bool((pen.average_signal_pct > 0).all()),
        "n_worse_on_marginal": int((pen.average_signal_pct > 0).sum()),
        "n_inverted": int(pen.inverted.sum()),
        "n_below_loss_floor": int((~pen.pays).sum()),
        "counterexamples": list(pen.loc[pen.average_signal_pct < 0, "region"]),
        "marginal_signal_fails": list(pen.loc[~pen.pays, "region"]),
        "avg_signal_penalty_min": float(ok.average_signal_pct.min()),
        "avg_signal_penalty_max": float(ok.average_signal_pct.max()),
        "marginal_signal_best": float(ok.marginal_signal_pct.min()),
        "marginal_signal_worst": float(ok.marginal_signal_pct.max()),
        "corr_min": float(sig.hourly_corr.min()),
        "corr_max": float(sig.hourly_corr.max()),
        "biggest_control_lift": fits.loc[fits.control_lifts_r2.idxmax(), "region"],
        "biggest_control_lift_value": float(fits.control_lifts_r2.max()),
        "unidentified": list(pen.loc[~pen.mef_identified, "region"]),
    }
