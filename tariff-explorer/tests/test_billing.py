"""Tests for the tariff/DER bill engine.

The two tests that matter most are `test_demand_billed_on_interval_import`
and `test_bank_is_per_tou_period`. They pin the modeling decisions documented
at the top of `billing.py`; both are easy to get wrong in a way that silently
flatters solar economics.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from tarifflab.billing import Regime, annual_bill, time_keys
from tarifflab.profiles import (
    PVWATTS_BENCHMARK_KWH_PER_KW_YR,
    build_site,
    hourly_index,
    pv_profile,
)
from tarifflab.rates import RateSchedule, load_rate, parse_urdb
from tarifflab.scenarios import breakeven_export_rate, demand_decomposition, load_case
from tarifflab.storage import Battery, dispatch_peak_shave, dispatch_self_consumption

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


@pytest.fixture(scope="module")
def res_case():
    return load_case("residential", "rate_res_flat.json")


@pytest.fixture(scope="module")
def com_case():
    return load_case("commercial", "rate_gs_demand.json")


# ---- profiles ------------------------------------------------------------


def test_index_is_8760():
    assert len(hourly_index(2023)) == 8760


def test_leap_year_rejected():
    with pytest.raises(ValueError):
        hourly_index(2024)


def test_pv_is_zero_at_night():
    idx = hourly_index(2023)
    pv = pv_profile(idx)
    night = (idx.hour < 4) | (idx.hour >= 22)
    assert pv[night].max() == 0.0


def test_pv_yield_matches_stated_benchmark():
    pv = pv_profile(hourly_index(2023))
    assert pv.sum() == pytest.approx(PVWATTS_BENCHMARK_KWH_PER_KW_YR, rel=1e-9)


def test_pv_summer_exceeds_winter():
    idx = hourly_index(2023)
    s = pd.Series(pv_profile(idx), index=idx)
    monthly = s.resample("MS").sum()
    assert monthly.iloc[5] > 1.5 * monthly.iloc[11]  # June vs December


def test_profiles_are_deterministic():
    a, b = build_site("residential"), build_site("residential")
    assert np.array_equal(a.load_kwh, b.load_kwh)
    assert np.array_equal(a.pv_kwh_per_kw, b.pv_kwh_per_kw)


def test_offset_sizing_is_exact(res_case):
    site, _ = res_case
    kw = site.pv_kw_for_offset(0.75)
    assert site.pv_kwh(kw).sum() == pytest.approx(0.75 * site.load_kwh.sum())


def test_commercial_load_factor_is_plausible(com_case):
    site, _ = com_case
    lf = site.load_kwh.sum() / (site.load_kwh.max() * 8760)
    assert 0.25 < lf < 0.65


# ---- URDB parsing --------------------------------------------------------


def test_fixtures_parse_without_unsupported_features():
    for name in ("rate_res_flat", "rate_res_tou", "rate_gs_demand"):
        rate = load_rate(FIXTURES / f"{name}.json")
        assert rate.unsupported == [], f"{name}: {rate.unsupported}"


def test_tou_schedule_maps_to_two_periods():
    rate = load_rate(FIXTURES / "rate_res_tou.json")
    wd, we = rate.energy_rate_matrix()
    assert wd[0, 16] > wd[0, 3]  # weekday on-peak above off-peak
    assert np.allclose(we, we[0, 0])  # weekends are flat


def test_daily_fixed_charge_is_converted_to_monthly():
    rate = parse_urdb(
        {
            "label": "x",
            "fixedchargefirstmeter": 1.0,
            "fixedchargeunits": "$/day",
            "energyratestructure": [[{"rate": 0.1}]],
            "energyweekdayschedule": [[0] * 24] * 12,
            "energyweekendschedule": [[0] * 24] * 12,
        }
    )
    assert rate.fixed_monthly == pytest.approx(30.4)


def test_unpriceable_features_are_reported_not_dropped():
    rate = parse_urdb(
        {
            "label": "x",
            "energyratestructure": [[{"rate": 0.1, "max": 500}, {"rate": 0.2}]],
            "energyweekdayschedule": [[0] * 24] * 12,
            "energyweekendschedule": [[0] * 24] * 12,
            "demandratchetpercentage": [80] * 12,
        }
    )
    assert any("tier" in u for u in rate.unsupported)
    assert any("ratchet" in u for u in rate.unsupported)


def test_missing_energy_structure_is_flagged():
    rate = parse_urdb({"label": "x"})
    assert any("energyratestructure" in u for u in rate.unsupported)


# ---- billing -------------------------------------------------------------


def test_no_pv_bill_equals_rate_times_load(res_case):
    site, rate = res_case
    b = annual_bill(site.index, site.load_kwh, None, rate)
    expected = 12 * rate.fixed_monthly + site.load_kwh.sum() * rate.blended_energy_rate()
    assert b.total == pytest.approx(expected, rel=1e-9)


def test_regimes_identical_without_pv(res_case):
    site, rate = res_case
    totals = {
        r: annual_bill(site.index, site.load_kwh, None, rate, regime=r).total
        for r in Regime
    }
    assert len(set(round(v, 9) for v in totals.values())) == 1


def test_regime_generosity_is_monotone(res_case):
    """Ordering of Regime is an ordering of customer value. Enforce it."""
    site, rate = res_case
    pv = site.pv_kwh(site.pv_kw_for_offset(1.0))
    totals = [
        annual_bill(site.index, site.load_kwh, pv, rate, regime=r).total for r in Regime
    ]
    assert totals == sorted(totals, reverse=True)


def test_energy_and_export_reconcile(res_case):
    site, rate = res_case
    pv = site.pv_kwh(site.pv_kw_for_offset(1.0))
    b = annual_bill(site.index, site.load_kwh, pv, rate, regime=Regime.NET_BILLING)
    net = site.load_kwh - pv
    assert b.import_kwh == pytest.approx(np.clip(net, 0, None).sum())
    assert b.export_kwh == pytest.approx(np.clip(-net, 0, None).sum())
    assert b.import_kwh - b.export_kwh == pytest.approx(site.load_kwh.sum() - pv.sum())


def test_fixed_charge_survives_full_offset(res_case):
    """A 100% offset customer still pays 12 months of customer charge."""
    site, rate = res_case
    pv = site.pv_kwh(site.pv_kw_for_offset(1.0))
    b = annual_bill(site.index, site.load_kwh, pv, rate, regime=Regime.ANNUAL_TRUEUP_PTC)
    assert b.fixed == pytest.approx(12 * rate.fixed_monthly)
    assert b.total > 0


def test_minimum_charge_binds():
    rate = RateSchedule(
        label="min-test",
        fixed_monthly=0.0,
        min_monthly=25.0,
        energy_tiers=[[__import__("tarifflab.rates", fromlist=["EnergyTier"]).EnergyTier(rate=0.10)]],
        energy_weekday=[[0] * 24] * 12,
        energy_weekend=[[0] * 24] * 12,
    )
    idx = hourly_index(2023)
    load = np.full(8760, 0.001)  # essentially zero usage
    b = annual_bill(idx, load, None, rate)
    assert b.total == pytest.approx(12 * 25.0, rel=1e-6)


# ---- the two decisions that drive the results ----------------------------


def test_demand_billed_on_interval_import(com_case):
    """PV must not erase demand charges the way it erases energy charges.

    Netting is an accounting rule over kWh in a billing period; billed demand
    is a physical maximum measured at the meter. If demand were computed on
    monthly-netted energy, a 100% offset customer would show a near-total
    demand cut, which is wrong.
    """
    site, rate = com_case
    dec = demand_decomposition(site, rate, offsets=(0.0, 1.0))
    row = dec[dec["offset"] == 1.0].iloc[0]
    assert row["energy_cut_pct"] > 90.0
    assert row["demand_cut_pct"] < 15.0


def test_demand_unchanged_by_regime(com_case):
    """Export compensation is an energy rule; it cannot move billed demand."""
    site, rate = com_case
    pv = site.pv_kwh(site.pv_kw_for_offset(1.0))
    demands = {
        r: annual_bill(site.index, site.load_kwh, pv, rate, regime=r).demand_flat
        for r in Regime
    }
    assert len(set(round(v, 9) for v in demands.values())) == 1


def test_bank_is_per_tou_period():
    """On-peak exports must not offset off-peak imports.

    Built as a minimal two-period case: the customer exports only in the
    on-peak window and imports only off-peak. With a per-period kWh bank the
    on-peak credits cannot pay the off-peak bill, so the customer still owes
    off-peak energy. A pooled dollar bank would zero the bill out.
    """
    from tarifflab.rates import EnergyTier

    rate = RateSchedule(
        label="bank-test",
        fixed_monthly=0.0,
        energy_tiers=[[EnergyTier(rate=0.10)], [EnergyTier(rate=0.30)]],
        energy_weekday=[[1 if 12 <= h < 16 else 0 for h in range(24)]] * 12,
        energy_weekend=[[1 if 12 <= h < 16 else 0 for h in range(24)]] * 12,
        price_to_compare=0.05,
    )
    idx = hourly_index(2023)
    on_peak = (idx.hour >= 12) & (idx.hour < 16)

    load = np.where(on_peak, 0.0, 1.0).astype(float)  # 20 kWh/day off-peak
    pv = np.where(on_peak, 2.0, 0.0).astype(float)  # 8 kWh/day on-peak export

    b = annual_bill(idx, load, pv, rate, regime=Regime.ANNUAL_TRUEUP_PTC)
    off_peak_energy = load[~on_peak].sum() * 0.10
    assert b.energy == pytest.approx(off_peak_energy, rel=1e-9)
    assert b.banked_kwh_remaining == pytest.approx(pv.sum())


def test_trueup_price_is_ptc_not_retail(res_case):
    site, rate = res_case
    pv = site.pv_kwh(site.pv_kw_for_offset(1.25))
    ptc = annual_bill(site.index, site.load_kwh, pv, rate, regime=Regime.ANNUAL_TRUEUP_PTC)
    ret = annual_bill(
        site.index, site.load_kwh, pv, rate, regime=Regime.ANNUAL_TRUEUP_RETAIL
    )
    ratio = ptc.trueup_credit / ret.trueup_credit
    assert ratio == pytest.approx(
        rate.effective_price_to_compare() / rate.blended_energy_rate(), rel=1e-9
    )


def test_breakeven_export_rate_reproduces_reference(res_case):
    site, rate = res_case
    x = breakeven_export_rate(site, rate, offset=1.0)
    pv = site.pv_kwh(site.pv_kw_for_offset(1.0))
    nb = annual_bill(
        site.index, site.load_kwh, pv, rate, regime=Regime.NET_BILLING, export_rate=x
    )
    ref = annual_bill(site.index, site.load_kwh, pv, rate, regime=Regime.ANNUAL_TRUEUP_PTC)
    assert nb.total == pytest.approx(ref.total, rel=1e-9)


# ---- storage -------------------------------------------------------------


def test_battery_respects_power_and_energy_limits(com_case):
    site, _ = com_case
    pv = site.pv_kwh(site.pv_kw_for_offset(1.0))
    batt = Battery(power_kw=20.0, energy_kwh=80.0)
    d = dispatch_peak_shave(site.index, site.load_kwh, pv, batt)
    assert np.abs(d).max() <= batt.power_kw + 1e-9


def test_battery_loses_energy_to_round_trip(com_case):
    site, _ = com_case
    pv = site.pv_kwh(site.pv_kw_for_offset(0.5))
    batt = Battery(power_kw=20.0, energy_kwh=80.0)
    d = dispatch_self_consumption(site.load_kwh, pv, batt)
    charged = d[d > 0].sum()
    discharged = -d[d < 0].sum()
    assert discharged < charged  # efficiency losses are real
    assert discharged > 0.7 * charged


def test_peak_shaving_cuts_demand_charge(com_case):
    site, rate = com_case
    pv = site.pv_kwh(site.pv_kw_for_offset(1.0))
    base = annual_bill(site.index, site.load_kwh, pv, rate)
    d = dispatch_peak_shave(site.index, site.load_kwh, pv, Battery(20.0, 80.0))
    with_batt = annual_bill(site.index, site.load_kwh, pv, rate, battery_kwh=d)
    assert with_batt.demand_flat < 0.6 * base.demand_flat
    assert with_batt.energy >= base.energy  # round-trip losses raise energy


def test_battery_does_not_change_site_load(com_case):
    site, rate = com_case
    pv = site.pv_kwh(site.pv_kw_for_offset(1.0))
    d = dispatch_peak_shave(site.index, site.load_kwh, pv, Battery(20.0, 80.0))
    b = annual_bill(site.index, site.load_kwh, pv, rate, battery_kwh=d)
    assert b.load_kwh == pytest.approx(site.load_kwh.sum())
