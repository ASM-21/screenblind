"""Flexible-load dispatch against an hourly signal, scored on a yardstick.

The central move, and the reason this module separates two things that look
like one: a scheduler **optimizes against a signal** it believes, and is then
**scored on a yardstick** that reflects what actually happened. Track 6 found
for PJM that optimizing against the published average signal scores as a cut on
the average yardstick and an increase on the marginal one. Keeping the two
arguments separate is what makes that measurable instead of assumed.

Dispatch is a daily greedy shift, not an LP. For a signal-following battery the
greedy pairing of the cheapest charge hours against the most expensive
discharge hours is optimal for a single daily cycle with no power binding
across the pairing, and it makes the counterfactual transparent: load moves
from high-signal hours to low-signal hours, nothing else changes.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .ingest import RegionData


@dataclass(frozen=True)
class Flexible:
    """A daily-cycling flexible load, e.g. a home battery plus an EV."""

    daily_kwh: float = 20.0  # energy shifted per day
    hours_per_block: int = 4  # hours to charge (and to discharge) each day
    round_trip: float = 0.88
    # Two modeling choices a careful reviewer could have made instead. Both
    # default off so the headline results are reproduced unchanged; the
    # robustness module (robustness.py) re-runs the atlas with each switched on.
    chronological: bool = False
    """Battery starts each day empty: it may only discharge energy it has
    already charged that day, so every charge hour must precede every
    discharge hour. The default block dispatcher ignores order."""
    skip_unprofitable: bool = False
    """Idle on any day where the scheduler's own signal says the cycle cannot
    pay for its round-trip losses, instead of cycling regardless."""

    @property
    def kwh_per_hour(self) -> float:
        return self.daily_kwh / self.hours_per_block


@dataclass
class DispatchResult:
    region: str
    signal_name: str
    yardstick_name: str
    baseline_kg: float
    dispatched_kg: float
    n_days: int
    days_worse: int

    @property
    def delta_kg(self) -> float:
        return self.dispatched_kg - self.baseline_kg

    @property
    def pct_change(self) -> float:
        return 100.0 * self.delta_kg / self.baseline_kg

    def as_dict(self) -> dict:
        return {
            "region": self.region,
            "optimized_on": self.signal_name,
            "scored_on": self.yardstick_name,
            "pct_change": self.pct_change,
            "delta_kg": self.delta_kg,
            "days_worse": self.days_worse,
            "n_days": self.n_days,
            "frac_days_worse": self.days_worse / self.n_days if self.n_days else np.nan,
        }


def _daily_blocks(index: pd.DatetimeIndex) -> list[np.ndarray]:
    """Positional indices for each complete calendar day."""
    days = index.normalize()
    out = []
    for _, idx in pd.Series(np.arange(len(index)), index=days).groupby(level=0):
        pos = idx.to_numpy()
        if len(pos) == 24:
            out.append(pos)
    return out


def dispatch_profile(
    index: pd.DatetimeIndex, signal: np.ndarray, flex: Flexible
) -> np.ndarray:
    """Signed hourly load shift in kWh: positive charges, negative discharges.

    Each day, charge in the `hours_per_block` lowest-signal hours and discharge
    in the `hours_per_block` highest-signal hours. Round-trip losses mean the
    battery must draw more than it returns, so the charge leg is scaled up.
    """
    out = np.zeros(len(index), dtype=float)
    charge_kwh = flex.kwh_per_hour / flex.round_trip
    k = flex.hours_per_block
    for pos in _daily_blocks(index):
        day_signal = signal[pos]
        if flex.chronological:
            cheap_local, dear_local = _chronological_blocks(
                day_signal, k, flex.round_trip
            )
        else:
            order = np.argsort(day_signal)
            cheap_local, dear_local = order[:k], order[-k:]

        if flex.skip_unprofitable:
            # The scheduler's own view of the cycle: energy returned in dear
            # hours against energy drawn in cheap hours, losses included.
            gain = day_signal[dear_local].sum() - day_signal[cheap_local].sum() / flex.round_trip
            if gain <= 0:
                continue

        out[pos[cheap_local]] += charge_kwh
        out[pos[dear_local]] -= flex.kwh_per_hour
    return out


def _chronological_blocks(
    day_signal: np.ndarray, k: int, round_trip: float
) -> tuple[np.ndarray, np.ndarray]:
    """Best charge/discharge hours subject to charging before discharging.

    Tries every split hour t, charging in the k lowest-signal hours before t
    and discharging in the k highest after it, and keeps the split that the
    scheduler's own signal rates best. Exhaustive over 24 splits, so optimal
    for a single daily cycle of k-hour blocks.
    """
    n = len(day_signal)
    best, best_val = None, -np.inf
    for t in range(k, n - k + 1):
        before = np.argsort(day_signal[:t])[:k]
        after = t + np.argsort(day_signal[t:])[-k:]
        val = day_signal[after].sum() - day_signal[before].sum() / round_trip
        if val > best_val:
            best_val, best = val, (before, after)
    return best


def evaluate(
    region: RegionData,
    signal: np.ndarray,
    yardstick: np.ndarray,
    flex: Flexible,
    signal_name: str,
    yardstick_name: str,
) -> DispatchResult:
    """Dispatch against `signal`, then score the result on `yardstick`.

    Baseline is a flat load: the same daily energy spread evenly across 24
    hours. Comparing against flat rather than against zero isolates the value
    of *timing*, which is the thing under test.
    """
    shift = dispatch_profile(region.index, signal, flex)
    flat = np.full(len(region.index), flex.daily_kwh / 24.0)
    # A dispatched battery still delivers the same service, so its net energy
    # is the flat profile plus the shift (which nets to round-trip losses).
    dispatched = flat + shift

    # yardstick is gCO2/kWh; kWh x gCO2/kWh = g, /1000 = kg.
    base_hourly = flat * yardstick / 1000.0
    disp_hourly = dispatched * yardstick / 1000.0

    blocks = _daily_blocks(region.index)
    worse = sum(
        1 for pos in blocks if disp_hourly[pos].sum() > base_hourly[pos].sum() + 1e-12
    )

    return DispatchResult(
        region=region.code,
        signal_name=signal_name,
        yardstick_name=yardstick_name,
        baseline_kg=float(base_hourly.sum()),
        dispatched_kg=float(disp_hourly.sum()),
        n_days=len(blocks),
        days_worse=worse,
    )


def signal_pair(region: RegionData) -> dict[str, np.ndarray]:
    """The two candidate signals, both as hourly gCO2/kWh series."""
    from .marginal import marginal_series

    return {"average": region.intensity, "marginal": marginal_series(region)}


def cross_evaluate(
    region: RegionData, flex: Flexible | None = None
) -> pd.DataFrame:
    """Every (signal optimized on) x (yardstick scored on) combination."""
    flex = flex or Flexible()
    signals = signal_pair(region)
    rows = []
    for s_name, s in signals.items():
        for y_name, y in signals.items():
            rows.append(
                evaluate(region, s, y, flex, s_name, y_name).as_dict()
            )
    return pd.DataFrame(rows)


def atlas(regions: dict[str, RegionData], flex: Flexible | None = None) -> pd.DataFrame:
    return pd.concat(
        [cross_evaluate(r, flex=flex) for r in regions.values()], ignore_index=True
    )
