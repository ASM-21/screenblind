"""Scenario sweeps built on the bill engine."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .billing import BillResult, Regime, annual_bill
from .profiles import SiteProfiles, build_site
from .rates import RateSchedule, load_rate
from .storage import Battery, dispatch_peak_shave, dispatch_self_consumption

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"

DEFAULT_EXPORT_RATE = 0.045  # PJM-ish avoided energy cost, $/kWh
DEFAULT_RES_PTC = 0.095  # PA residential price to compare, $/kWh
DEFAULT_COM_PTC = 0.075


def load_case(
    sector: str = "residential",
    rate_file: str = "rate_res_flat.json",
    price_to_compare: float | None = None,
) -> tuple[SiteProfiles, RateSchedule]:
    site = build_site(sector)
    ptc = price_to_compare
    if ptc is None:
        ptc = DEFAULT_RES_PTC if sector == "residential" else DEFAULT_COM_PTC
    rate = load_rate(FIXTURES / rate_file, price_to_compare=ptc)
    return site, rate


def regime_sweep(
    site: SiteProfiles,
    rate: RateSchedule,
    offsets: tuple[float, ...] = (0.0, 0.25, 0.5, 0.75, 1.0, 1.25),
    regimes: tuple[Regime, ...] = tuple(Regime),
    export_rate: float = DEFAULT_EXPORT_RATE,
) -> pd.DataFrame:
    """Annual bill by (PV offset, compensation regime)."""
    baseline = annual_bill(site.index, site.load_kwh, None, rate).total
    rows = []
    for offset in offsets:
        kw = site.pv_kw_for_offset(offset)
        pv = site.pv_kwh(kw)
        for regime in regimes:
            b = annual_bill(
                site.index, site.load_kwh, pv, rate, regime=regime, export_rate=export_rate
            )
            row = b.as_dict()
            row.update(
                offset=offset,
                pv_kw=kw,
                baseline_total=baseline,
                savings=baseline - b.total,
                savings_pct=100.0 * (baseline - b.total) / baseline,
            )
            rows.append(row)
    return pd.DataFrame(rows)


def breakeven_export_rate(
    site: SiteProfiles,
    rate: RateSchedule,
    offset: float,
    reference: Regime = Regime.ANNUAL_TRUEUP_PTC,
) -> float:
    """Export price under interval net billing that matches `reference`.

    The net-billing bill is linear in the export price, so this is exact
    rather than a search: solve fixed + energy + demand - export_kwh * x
    for the x that reproduces the reference bill.
    """
    pv = site.pv_kwh(site.pv_kw_for_offset(offset))
    target = annual_bill(site.index, site.load_kwh, pv, rate, regime=reference).total
    nb = annual_bill(
        site.index, site.load_kwh, pv, rate, regime=Regime.NET_BILLING, export_rate=0.0
    )
    if nb.export_kwh <= 0:
        return float("nan")
    return (nb.total - target) / nb.export_kwh


def demand_decomposition(
    site: SiteProfiles,
    rate: RateSchedule,
    offsets: tuple[float, ...] = (0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5),
    regime: Regime = Regime.ANNUAL_TRUEUP_PTC,
) -> pd.DataFrame:
    """How much of each charge component PV actually removes."""
    base = annual_bill(site.index, site.load_kwh, None, rate)
    rows = []
    for offset in offsets:
        kw = site.pv_kw_for_offset(offset)
        pv = site.pv_kwh(kw)
        b = annual_bill(site.index, site.load_kwh, pv, rate, regime=regime)
        rows.append(
            {
                "offset": offset,
                "pv_kw": kw,
                "energy_cut_pct": _cut(base.energy, b.energy),
                "demand_cut_pct": _cut(
                    base.demand_flat + base.demand_tou, b.demand_flat + b.demand_tou
                ),
                "bill_cut_pct": _cut(base.total, b.total),
                "energy": b.energy,
                "demand": b.demand_flat + b.demand_tou,
                "fixed": b.fixed,
                "trueup_credit": b.trueup_credit,
                "total": b.total,
            }
        )
    return pd.DataFrame(rows)


def storage_sweep(
    site: SiteProfiles,
    rate: RateSchedule,
    offset: float = 1.0,
    sizes: tuple[tuple[float, float], ...] = (
        (0.0, 0.0),
        (10.0, 40.0),
        (20.0, 80.0),
        (30.0, 120.0),
        (50.0, 200.0),
    ),
    mode: str = "peak_shave",
    regime: Regime = Regime.ANNUAL_TRUEUP_PTC,
) -> pd.DataFrame:
    pv = site.pv_kwh(site.pv_kw_for_offset(offset))
    base = annual_bill(site.index, site.load_kwh, None, rate)
    rows = []
    for power, energy in sizes:
        if power <= 0:
            batt_series = None
        else:
            battery = Battery(power_kw=power, energy_kwh=energy)
            batt_series = (
                dispatch_peak_shave(site.index, site.load_kwh, pv, battery)
                if mode == "peak_shave"
                else dispatch_self_consumption(site.load_kwh, pv, battery)
            )
        b = annual_bill(
            site.index,
            site.load_kwh,
            pv,
            rate,
            regime=regime,
            battery_kwh=batt_series,
        )
        rows.append(
            {
                "power_kw": power,
                "energy_kwh": energy,
                "mode": mode,
                "total": b.total,
                "energy": b.energy,
                "demand": b.demand_flat + b.demand_tou,
                "demand_cut_pct": _cut(
                    base.demand_flat + base.demand_tou, b.demand_flat + b.demand_tou
                ),
                "bill_cut_pct": _cut(base.total, b.total),
                "peak_billed_demand_kw": max(b.billed_demand_kw, default=0.0),
            }
        )
    return pd.DataFrame(rows)


def utility_revenue_view(
    site: SiteProfiles,
    rate: RateSchedule,
    offset: float,
    regimes: tuple[Regime, ...] = tuple(Regime),
    export_rate: float = DEFAULT_EXPORT_RATE,
) -> pd.DataFrame:
    """Revenue the utility collects, and $/kWh of delivered service.

    This is a revenue view, not a cost-shift estimate. Turning it into a cost
    shift requires an embedded cost-of-service study allocating fixed network
    costs across customers, which is not in public data. See README.
    """
    baseline = annual_bill(site.index, site.load_kwh, None, rate)
    pv = site.pv_kwh(site.pv_kw_for_offset(offset))
    rows = []
    for regime in regimes:
        b = annual_bill(
            site.index, site.load_kwh, pv, rate, regime=regime, export_rate=export_rate
        )
        rows.append(
            {
                "regime": regime.value,
                "utility_revenue": b.total,
                "revenue_loss": baseline.total - b.total,
                "revenue_loss_pct": 100.0 * (baseline.total - b.total) / baseline.total,
                "delivered_kwh": b.import_kwh,
                "revenue_per_delivered_kwh": (
                    b.total / b.import_kwh if b.import_kwh else float("nan")
                ),
                "baseline_revenue_per_kwh": baseline.total / baseline.import_kwh,
            }
        )
    return pd.DataFrame(rows)


def _cut(before: float, after: float) -> float:
    if before <= 0:
        return float("nan")
    return 100.0 * (1.0 - after / before)


def headline_table() -> dict[str, pd.DataFrame]:
    """Everything the README quotes, in one call."""
    res_site, res_flat = load_case("residential", "rate_res_flat.json")
    _, res_tou = load_case("residential", "rate_res_tou.json")
    com_site, com_rate = load_case("commercial", "rate_gs_demand.json")

    return {
        "residential_flat_regimes": regime_sweep(res_site, res_flat),
        "residential_tou_regimes": regime_sweep(res_site, res_tou),
        "breakeven": pd.DataFrame(
            [
                {
                    "rate": name,
                    "offset": off,
                    "breakeven_export_rate": breakeven_export_rate(res_site, r, off),
                    "blended_retail": r.blended_energy_rate(),
                    "price_to_compare": r.effective_price_to_compare(),
                }
                for name, r in [("flat", res_flat), ("tou", res_tou)]
                for off in (0.25, 0.5, 0.75, 1.0, 1.25)
            ]
        ),
        "commercial_decomposition": demand_decomposition(com_site, com_rate),
        "commercial_storage": storage_sweep(com_site, com_rate),
        "commercial_revenue": utility_revenue_view(com_site, com_rate, 1.0),
    }
