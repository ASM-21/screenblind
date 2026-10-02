"""Annual bill engine over 8760 profiles.

Two modeling decisions drive most of the results and are pinned by regression
tests in `tests/test_billing.py`:

1. **Demand charges are always computed on interval net import**, never on the
   energy-netted quantity. Netting is an accounting rule applied to kWh over a
   billing period; billed demand is a physical measurement of the maximum kW
   drawn through the meter. Applying monthly netting to demand collapses billed
   demand toward zero for any customer with meaningful PV, which is wrong and
   flatters solar economics badly.

2. **Surplus credits are banked in kWh per time-of-use period**, not as a
   single pooled dollar balance. A kWh exported in an on-peak hour offsets an
   on-peak kWh later; pooling the bank in dollars lets on-peak exports subsidize
   off-peak consumption and overstates the value of TOU export.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

import numpy as np
import pandas as pd

from .rates import RateSchedule


class Regime(str, Enum):
    """Export compensation rules, ordered from least to most generous."""

    NET_BILLING = "net_billing"
    """Interval netting. Exports bought at `export_rate`, no bank."""

    MONTHLY_EXPIRE = "monthly_expire"
    """Monthly kWh netting per TOU period; surplus expires worthless."""

    ANNUAL_TRUEUP_PTC = "annual_trueup_ptc"
    """PA Chapter 75 shape: monthly netting, kWh bank carried at full retail,
    residual trued up annually at the price to compare."""

    ANNUAL_TRUEUP_RETAIL = "annual_trueup_retail"
    """Same, but the residual is trued up at the full bundled retail rate.
    An upper bound, not a real PA tariff."""


@dataclass
class BillResult:
    regime: Regime
    fixed: float = 0.0
    energy: float = 0.0
    demand_flat: float = 0.0
    demand_tou: float = 0.0
    export_credit: float = 0.0
    trueup_credit: float = 0.0
    minimum_adder: float = 0.0
    import_kwh: float = 0.0
    export_kwh: float = 0.0
    load_kwh: float = 0.0
    pv_kwh: float = 0.0
    banked_kwh_remaining: float = 0.0
    billed_demand_kw: list[float] = field(default_factory=list)

    @property
    def total(self) -> float:
        return (
            self.fixed
            + self.energy
            + self.demand_flat
            + self.demand_tou
            - self.export_credit
            - self.trueup_credit
            + self.minimum_adder
        )

    @property
    def self_consumption_frac(self) -> float:
        if self.pv_kwh <= 0:
            return float("nan")
        return (self.pv_kwh - self.export_kwh) / self.pv_kwh

    def as_dict(self) -> dict:
        d = {
            "regime": self.regime.value,
            "total": self.total,
            "fixed": self.fixed,
            "energy": self.energy,
            "demand_flat": self.demand_flat,
            "demand_tou": self.demand_tou,
            "export_credit": self.export_credit,
            "trueup_credit": self.trueup_credit,
            "minimum_adder": self.minimum_adder,
            "import_kwh": self.import_kwh,
            "export_kwh": self.export_kwh,
            "load_kwh": self.load_kwh,
            "pv_kwh": self.pv_kwh,
            "self_consumption_frac": self.self_consumption_frac,
            "peak_billed_demand_kw": max(self.billed_demand_kw, default=0.0),
        }
        return d


@dataclass(frozen=True)
class TimeKeys:
    month: np.ndarray  # 0-11
    hour: np.ndarray  # 0-23
    weekend: np.ndarray  # bool


def time_keys(index: pd.DatetimeIndex) -> TimeKeys:
    return TimeKeys(
        month=index.month.to_numpy() - 1,
        hour=index.hour.to_numpy(),
        weekend=index.dayofweek.to_numpy() >= 5,
    )


def _period_index(rate: RateSchedule, keys: TimeKeys, kind: str) -> np.ndarray:
    """Per-hour TOU period index for energy or TOU demand."""
    if kind == "energy":
        wd, we = rate.energy_weekday, rate.energy_weekend
    else:
        wd, we = rate.demand_weekday, rate.demand_weekend
    if not wd:
        return np.zeros(len(keys.hour), dtype=int)
    wd_a = np.array(wd)
    we_a = np.array(we) if we else wd_a
    out = np.where(
        keys.weekend,
        we_a[keys.month, keys.hour],
        wd_a[keys.month, keys.hour],
    )
    return out.astype(int)


def _hourly_rate(rate: RateSchedule, keys: TimeKeys) -> np.ndarray:
    wd, we = rate.energy_rate_matrix()
    return np.where(keys.weekend, we[keys.month, keys.hour], wd[keys.month, keys.hour])


def annual_bill(
    index: pd.DatetimeIndex,
    load_kwh: np.ndarray,
    pv_kwh: np.ndarray | None,
    rate: RateSchedule,
    regime: Regime = Regime.ANNUAL_TRUEUP_PTC,
    export_rate: float = 0.045,
    battery_kwh: np.ndarray | None = None,
) -> BillResult:
    """Compute a 12-month bill.

    `battery_kwh` is a signed series: positive charges (adds to net draw),
    negative discharges. It shifts meter flows without changing site load.
    """
    pv = np.zeros_like(load_kwh) if pv_kwh is None else pv_kwh
    batt = np.zeros_like(load_kwh) if battery_kwh is None else battery_kwh
    keys = time_keys(index)

    net = load_kwh + batt - pv
    imp = np.clip(net, 0.0, None)
    exp = np.clip(-net, 0.0, None)

    hourly_rate = _hourly_rate(rate, keys)
    periods = _period_index(rate, keys, "energy")
    n_periods = max(int(periods.max()) + 1, 1)

    res = BillResult(
        regime=regime,
        import_kwh=float(imp.sum()),
        export_kwh=float(exp.sum()),
        load_kwh=float(load_kwh.sum()),
        pv_kwh=float(pv.sum()),
    )

    # Decision 1: billed demand is measured on interval net import, always.
    res.demand_flat, res.demand_tou, res.billed_demand_kw = _demand_charges(
        rate, keys, imp
    )

    # Tiered energy blocks. Priced only when the schedule opts in (tiers were
    # parsed and wired by tiers.parse_tiers_and_ratchet) and the tariff has a
    # single period. Tiers combined with time-of-use need monthly thresholds
    # shared across periods; that case keeps first-tier pricing and stays
    # flagged as unsupported rather than being approximated.
    tiered = (
        getattr(rate, "tiers_priced", False)
        and n_periods == 1
        and len(rate.energy_tiers[0]) > 1
    )
    if tiered:
        from .tiers import tiered_energy_charge

    bank = np.zeros(n_periods)  # kWh, per TOU period
    for m in range(12):
        in_month = keys.month == m
        month_energy = 0.0
        month_export_credit = 0.0
        month_billed_kwh = 0.0  # what fills the tier stack this month

        for p in range(n_periods):
            sel = in_month & (periods == p)
            if not sel.any():
                continue
            p_rate = float(hourly_rate[sel][0])
            imp_p = float(imp[sel].sum())
            exp_p = float(exp[sel].sum())

            if regime is Regime.NET_BILLING:
                month_energy += imp_p * p_rate
                month_billed_kwh += imp_p
                month_export_credit += exp_p * export_rate
                continue

            # Decision 2: kWh bank, kept per TOU period.
            net_p = imp_p - exp_p
            if net_p >= 0:
                drawn = min(bank[p], net_p)
                bank[p] -= drawn
                month_energy += (net_p - drawn) * p_rate
                month_billed_kwh += net_p - drawn
            else:
                surplus = -net_p
                if regime is Regime.MONTHLY_EXPIRE:
                    pass  # credits die at the end of the billing month
                else:
                    bank[p] += surplus

        if tiered:
            # What fills the tiers is BILLED energy, after netting and bank
            # draws, not gross consumption. That is how solar pulls a
            # customer down out of the expensive top block.
            month_energy = tiered_energy_charge(month_billed_kwh, rate.energy_tiers[0])

        charges = rate.fixed_monthly + month_energy + _month_demand(
            rate, keys, imp, m
        )
        # Only applied when the tariff actually states a minimum. A default of
        # 0.0 must not silently floor every monthly bill at zero: that would
        # make the net-billing bill nonlinear in the export price and quietly
        # confiscate credits in high-export months.
        billed = charges - month_export_credit
        if rate.min_monthly > 0 and billed < rate.min_monthly:
            res.minimum_adder += rate.min_monthly - billed

        res.fixed += rate.fixed_monthly
        res.energy += month_energy
        res.export_credit += month_export_credit

    res.banked_kwh_remaining = float(bank.sum())
    if regime is Regime.ANNUAL_TRUEUP_PTC:
        res.trueup_credit = res.banked_kwh_remaining * rate.effective_price_to_compare()
    elif regime is Regime.ANNUAL_TRUEUP_RETAIL:
        res.trueup_credit = res.banked_kwh_remaining * rate.blended_energy_rate()

    return res


def _month_demand(rate: RateSchedule, keys: TimeKeys, imp: np.ndarray, m: int) -> float:
    flat, tou, _ = _demand_charges(rate, keys, imp, months=(m,))
    return flat + tou


def _demand_charges(
    rate: RateSchedule,
    keys: TimeKeys,
    imp: np.ndarray,
    months: tuple[int, ...] | None = None,
) -> tuple[float, float, list[float]]:
    """Flat (non-coincident) and TOU demand charges from interval net import."""
    if not rate.has_demand_charges():
        return 0.0, 0.0, []

    months = tuple(range(12)) if months is None else months
    flat_total = 0.0
    tou_total = 0.0
    peaks: list[float] = []

    tou_periods = _period_index(rate, keys, "demand") if rate.demand_tiers else None

    for m in months:
        sel = keys.month == m
        peak = float(imp[sel].max()) if sel.any() else 0.0
        peaks.append(peak)
        flat_total += peak * rate.flat_demand_rate(m)

        if tou_periods is not None:
            for p in range(int(tou_periods.max()) + 1):
                psel = sel & (tou_periods == p)
                if not psel.any():
                    continue
                p_peak = float(imp[psel].max())
                tou_total += p_peak * rate.demand_tiers[p][0].total

    return flat_total, tou_total, peaks
