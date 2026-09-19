"""When does carbon-aware dispatch pay for its own round-trip losses?

A battery that shifts load must draw more than it returns. Shifting `E` kWh at
round-trip efficiency `eta` adds `E * (1/eta - 1)` kWh of extra draw, and that
extra draw is itself carbon-bearing at roughly the mean signal level. So there
is a floor: the timing benefit has to beat the loss penalty before dispatch
does any good at all.

Derivation
----------
Let the signal have mean `mu`, and let the scheduler charge in `k` hours whose
mean signal is `lo` and discharge in `k` hours whose mean signal is `hi`.
Per unit of energy delivered:

    benefit  = hi - lo                     (load moved out of dear hours)
    penalty  = (1/eta - 1) * lo            (extra kWh drawn, in cheap hours)

Dispatch helps when `hi - lo > (1/eta - 1) * lo`. Normalizing by `mu` and
writing the block spread as `s = (hi - lo) / mu` and `l = lo / mu`:

    s > (1/eta - 1) * l

Since the charge hours sit below the mean, `l < 1`, so `(1/eta - 1)` is a
conservative floor: **a block spread below `1/eta - 1` cannot pay.** At
eta = 0.88 that floor is 13.6% of the mean signal.

Status of this result
---------------------
For the **marginal-signal** case this is an identity, not an empirical finding.
`marginal.marginal_series` broadcasts a single 24-hour profile across the year,
so a scheduler following it selects the same hours every day, and those hours
are exactly the top-k and bottom-k of the profile. `predicted_pct` below
therefore reproduces the simulated outcome to within rounding, and the test
that checks this is a **verification of the dispatch implementation**, not
evidence about grids.

For the **average-signal** case it is genuinely predictive: the scheduler picks
hours from a day-varying average signal and is scored on the marginal profile,
so the achieved spread has to be measured rather than read off a profile.
`achieved_spread` does that.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .dispatch import Flexible, _daily_blocks, dispatch_profile, signal_pair
from .ingest import RegionData
from .marginal import hourly_mef


def exact_pct(lo: float, hi: float, mu: float, eta: float) -> float:
    """Percent change in scored emissions, in closed form.

    Baseline is a flat load: E kWh spread over 24 h, costing E * mu.
    The scheduler draws E/eta in the charge hours (mean `lo`) and returns E in
    the discharge hours (mean `hi`), so the change is E * (lo/eta - hi) and

        pct = 100 * (lo/eta - hi) / mu

    There is no dependence on the block size k, because k cancels: more hours
    each move proportionally less energy.
    """
    return 100.0 * (lo / eta - hi) / mu


def loss_floor(flex: Flexible) -> float:
    """Minimum block spread, as a fraction of mean signal, that can pay."""
    return 1.0 / flex.round_trip - 1.0


def block_spread(profile: np.ndarray, k: int) -> float:
    """(mean of k highest hours - mean of k lowest hours) / mean."""
    order = np.sort(profile)
    return float((order[-k:].mean() - order[:k].mean()) / profile.mean())


def marginal_criterion(region: RegionData, flex: Flexible | None = None) -> dict:
    """Closed-form check for a scheduler following the marginal profile."""
    flex = flex or Flexible()
    mef = hourly_mef(region)
    k = flex.hours_per_block
    order = np.sort(mef)
    lo, hi, mu = order[:k].mean(), order[-k:].mean(), mef.mean()

    s = (hi - lo) / mu
    floor = loss_floor(flex)
    # Per delivered kWh: benefit (hi - lo), penalty (1/eta - 1) * lo.
    net_per_kwh = (hi - lo) - floor * lo
    predicted_pct = exact_pct(lo, hi, mu, flex.round_trip)

    return {
        "region": region.code,
        "block_spread": s,
        "loss_floor": floor,
        "margin": s - floor,
        "pays": bool(net_per_kwh > 0),
        "predicted_pct": predicted_pct,
    }


def achieved_spread(region: RegionData, flex: Flexible | None = None) -> dict:
    """What spread an average-signal scheduler actually realizes on the marginal profile.

    Not closed-form: the average signal varies day to day, so which hours get
    selected varies, and the marginal profile they land on has to be measured.
    A negative achieved spread means the scheduler is systematically moving load
    INTO high-marginal hours, which is the inversion.
    """
    flex = flex or Flexible()
    sigs = signal_pair(region)
    shift = dispatch_profile(region.index, sigs["average"], flex)
    marg = sigs["marginal"]

    charge = shift > 0
    discharge = shift < 0
    lo = float(marg[charge].mean())
    hi = float(marg[discharge].mean())
    mu = float(marg.mean())

    return {
        "region": region.code,
        "achieved_spread": (hi - lo) / mu,
        "loss_floor": loss_floor(flex),
        "achieved_margin": (hi - lo) / mu - loss_floor(flex),
        "achieved_pct": exact_pct(lo, hi, mu, flex.round_trip),
        "inverted": bool(hi < lo),
    }


def criterion_table(
    regions: dict[str, RegionData], flex: Flexible | None = None
) -> pd.DataFrame:
    flex = flex or Flexible()
    marg = pd.DataFrame([marginal_criterion(r, flex) for r in regions.values()])
    ach = pd.DataFrame([achieved_spread(r, flex) for r in regions.values()])
    return marg.merge(ach.drop(columns=["loss_floor"]), on="region")
