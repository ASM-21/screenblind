"""Controlled experiments that the three archetypes could not run.

The population sweep shows the screen-conservatism ratio correlating with both
stiffness (-0.43 against end impedance) and peak load (-0.42). Those cannot
both be read as physical findings, because **peak load is in the ratio's
denominator by construction**: Fast Track allows 15% of peak load, so

    ratio = hosting_capacity / (0.15 * peak_load)

and any feeder whose hosting capacity does not scale proportionally with its
own peak load will show a load correlation with no physics behind it.

The archetypes could not separate these, because they varied stiffness and load
together: "urban" meant stiff *and* heavily loaded. Independent sampling
weakens that correlation but does not remove the mechanical one. So this module
holds one parameter fixed and sweeps the other, which is the only way to
attribute the effect.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .feeder import FeederSpec, baseline_feasible
from .hosting import hosting_capacity

BASE = dict(
    n_buses=11,
    length_km=8.0,
    sc_mva=250.0,
    peak_load_mw=6.0,
    r_ohm_per_km=0.19,
    x_ohm_per_km=0.38,
    max_i_ka=0.45,
    min_daytime_load_frac=0.35,
    ltc_setpoint_pu=1.03,
)


def _row(spec: FeederSpec, varied: str, value: float) -> dict | None:
    ok, why = baseline_feasible(spec)
    if not ok:
        return None
    res = hosting_capacity(spec)
    row = res.as_dict()
    row.update(varied=varied, value=value)
    return row


def sweep_one(varied: str, values, **overrides) -> pd.DataFrame:
    """Vary a single parameter, hold everything else at BASE."""
    rows = []
    for v in values:
        kw = {**BASE, **overrides, varied: float(v)}
        row = _row(FeederSpec(**kw), varied, float(v))
        if row is not None:
            rows.append(row)
    return pd.DataFrame(rows)


def stiffness_at_fixed_load(
    peak_load_mw: float = 6.0, n: int = 14
) -> pd.DataFrame:
    """Sweep source strength with peak load pinned.

    With load fixed, the Fast Track limit is a constant, so any movement in the
    ratio is movement in hosting capacity alone. This is the clean test of the
    original claim.
    """
    return sweep_one(
        "sc_mva", np.linspace(60.0, 600.0, n), peak_load_mw=peak_load_mw
    )


def length_at_fixed_load(peak_load_mw: float = 6.0, n: int = 14) -> pd.DataFrame:
    """Sweep trunk length with peak load pinned. The other half of stiffness."""
    return sweep_one(
        "length_km", np.linspace(2.0, 20.0, n), peak_load_mw=peak_load_mw
    )


def load_at_fixed_stiffness(n: int = 14) -> pd.DataFrame:
    """Sweep peak load with the electrical feeder held constant.

    If the ratio moves here, it is the denominator moving, not the feeder. This
    isolates the mechanical component of the load correlation.
    """
    return sweep_one("peak_load_mw", np.linspace(1.5, 13.0, n))


def decompose(df: pd.DataFrame) -> dict:
    """Slope and correlation of ratio against the varied parameter."""
    if len(df) < 3:
        return {"n": len(df)}
    x, y = df["value"].to_numpy(), df["ratio"].to_numpy()
    hc = df["hosting_mw"].to_numpy()
    return {
        "varied": df["varied"].iloc[0],
        "n": len(df),
        "corr_ratio": float(np.corrcoef(x, y)[0, 1]),
        "corr_hosting_mw": float(np.corrcoef(x, hc)[0, 1]),
        "ratio_lo": float(y[0]),
        "ratio_hi": float(y[-1]),
        "fold_change": float(y[-1] / y[0]) if y[0] > 0 else float("nan"),
        "hosting_fold_change": float(hc[-1] / hc[0]) if hc[0] > 0 else float("nan"),
        "bindings": ",".join(sorted(set(df["binding"]))),
    }


def partial_correlation(df: pd.DataFrame, x: str, y: str, control: str) -> float:
    """Correlation of x and y after linearly removing `control` from both.

    Used on the population sweep to ask whether stiffness still predicts the
    ratio once peak load, which is mechanically in the denominator, is
    partialled out.
    """
    usable = df[np.isfinite(df[y])]
    a, b, c = (usable[x].to_numpy(), usable[y].to_numpy(), usable[control].to_numpy())

    def resid(v):
        design = np.column_stack([np.ones(len(c)), c])
        coefs, *_ = np.linalg.lstsq(design, v, rcond=None)
        return v - design @ coefs

    return float(np.corrcoef(resid(a), resid(b))[0, 1])
