"""Behind-the-meter battery dispatch.

Both dispatchers return a signed hourly series in kWh at the meter: positive
charges, negative discharges. Round-trip efficiency is split evenly between
charge and discharge, so a 0.88 round trip is 0.938 each way.

These are heuristics, not optimizations. They answer "what does a rule-based
homeowner or facility battery do to the bill", which is the relevant question
for rate design; a perfect-foresight LP would overstate achievable savings.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Battery:
    power_kw: float
    energy_kwh: float
    round_trip: float = 0.88
    reserve_frac: float = 0.10  # unusable bottom of the pack

    @property
    def one_way(self) -> float:
        return float(np.sqrt(self.round_trip))

    @property
    def usable_kwh(self) -> float:
        return self.energy_kwh * (1.0 - self.reserve_frac)


def dispatch_self_consumption(
    load_kwh: np.ndarray, pv_kwh: np.ndarray, battery: Battery
) -> np.ndarray:
    """Greedy: soak up PV surplus, release it against later net import."""
    net = load_kwh - pv_kwh
    soc = 0.0
    out = np.zeros_like(net)

    for i, n in enumerate(net):
        if n < 0:  # surplus available
            room = (battery.usable_kwh - soc) / battery.one_way
            charge = min(-n, battery.power_kw, room)
            soc += charge * battery.one_way
            out[i] = charge
        elif n > 0 and soc > 0:
            avail = soc * battery.one_way
            discharge = min(n, battery.power_kw, avail)
            soc -= discharge / battery.one_way
            out[i] = -discharge
    return out


def dispatch_peak_shave(
    index: pd.DatetimeIndex,
    load_kwh: np.ndarray,
    pv_kwh: np.ndarray,
    battery: Battery,
    allow_grid_charging: bool = True,
) -> np.ndarray:
    """Hold each month's net import below the lowest feasible threshold.

    The threshold is found by bisection per month: the battery discharges
    whenever import would exceed it, and recharges from surplus PV first and
    (optionally) from the grid in the lowest-import hours of the day.
    """
    months = index.month.to_numpy()
    out = np.zeros_like(load_kwh)

    for m in np.unique(months):
        sel = months == m
        net = load_kwh[sel] - pv_kwh[sel]
        lo, hi = 0.0, float(np.clip(net, 0.0, None).max())
        best = np.zeros_like(net)
        for _ in range(24):
            mid = 0.5 * (lo + hi)
            trial, ok = _shave_trial(net, battery, mid, allow_grid_charging)
            if ok:
                best = trial
                hi = mid
            else:
                lo = mid
        out[sel] = best
    return out


def _shave_trial(
    net: np.ndarray, battery: Battery, threshold: float, allow_grid_charging: bool
) -> tuple[np.ndarray, bool]:
    # Each month is solved independently because billed demand is monthly.
    # Starting SOC is set to half the usable pack rather than full, so the
    # first days of a month do not get a free 100%-charged battery.
    soc = 0.5 * battery.usable_kwh
    out = np.zeros_like(net)

    for i, n in enumerate(net):
        if n > threshold:
            need = n - threshold
            avail = soc * battery.one_way
            discharge = min(need, battery.power_kw, avail)
            soc -= discharge / battery.one_way
            out[i] = -discharge
            if discharge < need - 1e-9:
                return out, False
        else:
            room = (battery.usable_kwh - soc) / battery.one_way
            if room <= 1e-9:
                continue
            headroom = threshold - max(n, 0.0)
            surplus = max(-n, 0.0)
            charge = min(surplus, battery.power_kw, room)
            if allow_grid_charging and charge < battery.power_kw:
                charge = min(
                    max(charge, 0.0) + max(headroom, 0.0), battery.power_kw, room
                )
            if charge > 0:
                soc += charge * battery.one_way
                out[i] = charge
    return out, True
