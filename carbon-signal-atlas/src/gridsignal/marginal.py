"""Estimate marginal emissions factors from hourly generation and emissions.

Method (the same one track 6 landed on for PJM, and the same fix found
independently in oss-lca-toolkit track 7):

    d(emissions) = MEF * d(generation) + b * d(renewable) + e

regressed on first differences of consecutive hours. The **renewable-ramp
control is the whole point.** Without it, hours where wind or solar ramps hard
get attributed to the demand term, and the fitted MEF is biased toward the
average intensity rather than toward the plant actually on the margin. The
control absorbs that variation into its own coefficient, which comes out
strongly negative because renewable output displaces thermal generation.

Two deliberate choices:

- **First differences, not levels.** Levels regressions of emissions on
  generation recover the average intensity by construction, because both sides
  scale with system size. The marginal question is about changes.
- **Hour-of-day MEFs come from the same fitted model applied per hour-block,
  not from a separate per-hour average.** A per-hour average of intensity is
  the average signal again under a different name.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .ingest import RegionData


@dataclass(frozen=True)
class MarginalFit:
    """Result of one marginal-emissions regression."""

    region: str
    mef: float  # kg CO2 / MWh on the margin
    renewable_coef: float  # kg CO2 / MWh of renewable ramp
    r2: float
    r2_no_control: float
    mef_no_control: float
    n_obs: int

    def as_dict(self) -> dict:
        return {
            "region": self.region,
            "mef_kg_per_mwh": self.mef,
            "renewable_coef": self.renewable_coef,
            "r2": self.r2,
            "r2_no_control": self.r2_no_control,
            "mef_no_control": self.mef_no_control,
            "control_lifts_r2": self.r2 - self.r2_no_control,
            "n_obs": self.n_obs,
        }


def _ols(x: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, float]:
    """Least squares with intercept. Returns (coefs, R2); coefs[0] is intercept."""
    design = np.column_stack([np.ones(len(y)), x])
    coefs, *_ = np.linalg.lstsq(design, y, rcond=None)
    resid = y - design @ coefs
    ss_res = float(resid @ resid)
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    return coefs, r2


def fit_marginal(region: RegionData) -> MarginalFit:
    """Pooled MEF for one region, with and without the renewable control."""
    d_emis = np.diff(region.emissions)
    d_gen = np.diff(region.generation)
    d_ren = np.diff(region.renewable)

    with_control, r2 = _ols(np.column_stack([d_gen, d_ren]), d_emis)
    without, r2_nc = _ols(d_gen.reshape(-1, 1), d_emis)

    return MarginalFit(
        region=region.code,
        mef=float(with_control[1]),
        renewable_coef=float(with_control[2]),
        r2=r2,
        r2_no_control=r2_nc,
        mef_no_control=float(without[1]),
        n_obs=len(d_emis),
    )


def hourly_mef(region: RegionData, min_obs: int = 200) -> np.ndarray:
    """MEF by hour of day (length 24), fitted per hour block.

    Falls back to the pooled MEF for any hour with too few usable observations.
    """
    pooled = fit_marginal(region).mef
    d_emis = np.diff(region.emissions)
    d_gen = np.diff(region.generation)
    d_ren = np.diff(region.renewable)
    hours = region.index.hour.to_numpy()[1:]  # hour of the later observation

    out = np.full(24, pooled)
    for h in range(24):
        sel = hours == h
        if sel.sum() < min_obs:
            continue
        coefs, _ = _ols(np.column_stack([d_gen[sel], d_ren[sel]]), d_emis[sel])
        out[h] = float(coefs[1])
    return out


def hourly_average_intensity(region: RegionData) -> np.ndarray:
    """Mean published (average) carbon intensity by hour of day, length 24."""
    s = pd.Series(region.intensity, index=region.index)
    return s.groupby(s.index.hour).mean().to_numpy()


def marginal_series(region: RegionData) -> np.ndarray:
    """Hourly marginal signal: the hour-of-day MEF broadcast over the year.

    This is a profile, not an hour-specific estimate. It captures the shape of
    the marginal signal, which is what a scheduler responds to. It cannot
    capture day-specific marginal conditions, and the README says so.
    """
    return hourly_mef(region)[region.index.hour.to_numpy()]


def signal_stats(region: RegionData) -> dict:
    """How the average and marginal signals differ in shape and strength."""
    avg_h = hourly_average_intensity(region)
    mef_h = hourly_mef(region)
    fit = fit_marginal(region)

    corr = float(np.corrcoef(avg_h, mef_h)[0, 1])
    return {
        "region": region.code,
        "avg_mean": float(avg_h.mean()),
        "marginal_mean": float(mef_h.mean()),
        "pooled_mef": fit.mef,
        "avg_swing_pct": 100.0 * (avg_h.max() - avg_h.min()) / abs(avg_h.mean()),
        "marginal_swing_pct": 100.0 * (mef_h.max() - mef_h.min()) / abs(mef_h.mean()),
        "hourly_corr": corr,
        "avg_peak_hour": int(np.argmax(avg_h)),
        "marginal_peak_hour": int(np.argmax(mef_h)),
        "avg_min_hour": int(np.argmin(avg_h)),
        "marginal_min_hour": int(np.argmin(mef_h)),
    }


def fit_table(regions: dict[str, RegionData]) -> pd.DataFrame:
    return pd.DataFrame([fit_marginal(r).as_dict() for r in regions.values()])


def signal_table(regions: dict[str, RegionData]) -> pd.DataFrame:
    return pd.DataFrame([signal_stats(r) for r in regions.values()])
