"""Tiered energy blocks and demand ratchets.

Both were parsed and flagged as `unsupported` by `rates.parse_urdb` from the
start, which was honest but limiting: tiered residential blocks and demand
ratchets are common in real URDB records, so any tariff using them priced only
its first tier and silently ignored the ratchet.

**Tiered energy.** A URDB energy period can carry several tiers, each with a
`max` in kWh that applies *within the billing month*. Consumption fills the
tiers in order. The subtlety that matters for DER work: tiers interact with
netting, because what fills a tier is the customer's *billed* energy, not their
gross consumption. Under monthly netting a solar customer's billed kWh is net
of exports, so PV can pull them down out of an expensive top tier. That is a
real and frequently-overlooked component of solar bill savings, and it is only
visible once tiers are priced properly.

**Demand ratchets.** A ratchet sets billed demand to the greater of this
month's measured peak and a percentage of the highest peak in a trailing
window, usually 11 months. It is what stops a seasonal customer from paying
demand charges only in the month they actually peak. For DER analysis it is
significant in the same way tiers are: it blunts the value of shaving any
single month, because a previous peak keeps setting the floor.

Both are opt-in. `RateSchedule` keeps its existing behaviour unless the
tariff actually declares them, so nothing that already worked changes.
"""

from __future__ import annotations

import numpy as np

from .rates import DemandTier, EnergyTier, RateSchedule

# URDB expresses ratchets as a percentage per month, e.g. 80 means "at least
# 80% of the trailing maximum".
DEFAULT_RATCHET_WINDOW_MONTHS = 11


def tiered_energy_charge(kwh: float, tiers: list[EnergyTier]) -> float:
    """Price `kwh` through an ordered tier stack for one billing month.

    A tier's `max_kwh` is its ceiling, not its width: URDB states cumulative
    thresholds, so tier n covers from tier n-1's max up to its own. Reading
    those as widths overcharges every customer past the first tier, which is
    the easy mistake here.
    """
    if not tiers:
        return 0.0
    if kwh <= 0:
        return 0.0

    total, used, lower = 0.0, 0.0, 0.0
    for tier in tiers:
        ceiling = tier.max_kwh
        width = float("inf") if ceiling is None else max(ceiling - lower, 0.0)
        take = min(kwh - used, width)
        if take <= 0:
            break
        total += take * tier.total
        used += take
        lower = ceiling if ceiling is not None else lower
        if used >= kwh - 1e-12:
            break

    # A tariff whose top tier declares a finite ceiling leaves consumption
    # above it unpriced. Charge the remainder at the last tier rather than
    # dropping it, and say so here rather than failing silently.
    if used < kwh:
        total += (kwh - used) * tiers[-1].total
    return total


def effective_marginal_rate(kwh: float, tiers: list[EnergyTier]) -> float:
    """The rate the next kWh would be billed at. What a DER offsets."""
    if not tiers:
        return 0.0
    lower = 0.0
    for tier in tiers:
        if tier.max_kwh is None or kwh < tier.max_kwh:
            return tier.total
        lower = tier.max_kwh
    return tiers[-1].total


def apply_ratchet(
    monthly_peaks: np.ndarray,
    ratchet_percent: float,
    window: int = DEFAULT_RATCHET_WINDOW_MONTHS,
) -> np.ndarray:
    """Billed demand after a trailing-window ratchet.

    `monthly_peaks` is 12 measured peaks in kW. Billed demand for month m is
    max(peak[m], ratchet_percent/100 * max(peaks over the trailing window)).

    The window looks *backwards only*. Using the whole year's maximum, which is
    the tempting one-liner, would apply a ratchet in January based on a peak
    that has not happened yet, and would overstate the ratchet's bite in the
    early months of any single-year simulation.
    """
    if ratchet_percent <= 0:
        return np.asarray(monthly_peaks, dtype=float)

    peaks = np.asarray(monthly_peaks, dtype=float)
    billed = peaks.copy()
    frac = ratchet_percent / 100.0
    for m in range(len(peaks)):
        lo = max(0, m - window)
        trailing = peaks[lo:m]
        if trailing.size:
            billed[m] = max(peaks[m], frac * trailing.max())
    return billed


def ratchet_uplift(
    monthly_peaks: np.ndarray, ratchet_percent: float, rate_per_kw: float
) -> dict:
    """What a ratchet adds to the annual demand bill, and where it binds."""
    billed = apply_ratchet(monthly_peaks, ratchet_percent)
    raw = np.asarray(monthly_peaks, dtype=float)
    return {
        "annual_without_ratchet": float(raw.sum() * rate_per_kw),
        "annual_with_ratchet": float(billed.sum() * rate_per_kw),
        "months_set_by_ratchet": int((billed > raw + 1e-9).sum()),
        "billed_demand_kw": billed,
    }


def parse_tiers_and_ratchet(record: dict, schedule: RateSchedule) -> RateSchedule:
    """Attach tier and ratchet support to an already-parsed schedule.

    Clears the corresponding `unsupported` notes, since they are now modeled.
    """
    ratchet = record.get("demandratchetpercentage") or []
    if ratchet:
        vals = [float(v) for v in ratchet]
        schedule.ratchet_percent = max(vals)
        schedule.unsupported = [
            u for u in schedule.unsupported if "ratchet" not in u
        ]
    if any(len(p) > 1 for p in schedule.energy_tiers):
        schedule.tiers_priced = True
        schedule.unsupported = [
            u for u in schedule.unsupported
            if not (u.startswith("energy period") and "tier" in u)
        ]
    return schedule
