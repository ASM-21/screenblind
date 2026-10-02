"""How much does an inclining-block tier change solar's bill value?

Modeled, not measured: synthetic 8760 profiles and a synthetic two-block
tariff in URDB format (fixtures/rate_res_tiered.json). See the scope
conditions in FINDINGS.md.

Under an inclining-block tariff, each extra kWh a customer buys is priced at
the top block's rate. Solar removes billed kWh from the top of the stack first,
so the first kWh of solar is worth the top-block rate, not the average rate.
That is the effect measured here.

The comparison that isolates it: for the same customer, build a flat rate that
collects exactly the same annual energy revenue from the customer *without*
solar. Both tariffs then charge that customer identically before solar, so any
difference in what solar saves is attributable to the tier structure alone.

The effect has to depend on two things, which is why the measurement sweeps
both:

- **Array size.** Once solar has pulled billed energy below the block
  threshold, further solar offsets baseline-block kWh, which are *cheaper* than
  the flat equivalent. The premium should rise, peak, then shrink or invert.
- **Compensation regime.** What fills the tiers is billed energy after netting.
  Under interval net billing only imports are tiered and exports earn avoided
  cost; under annual netting the year's surplus offsets top-block consumption
  in other months.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .billing import Regime, annual_bill
from .profiles import SiteProfiles
from .rates import EnergyTier, RateSchedule
from .tiers import tiered_energy_charge


def flat_equivalent(site: SiteProfiles, tiered: RateSchedule) -> RateSchedule:
    """A flat-rate schedule revenue-neutral with `tiered` for the no-solar customer.

    Matched on the annual energy charge, with the same fixed charge, minimum
    and price to compare, so only the shape of the energy price differs.
    """
    base = annual_bill(site.index, site.load_kwh, None, tiered)
    flat_rate = base.energy / float(site.load_kwh.sum())
    return tiered.model_copy(
        update={
            "label": tiered.label + "-flat-equivalent",
            "energy_tiers": [[EnergyTier(rate=flat_rate)]],
            "tiers_priced": False,
            "price_to_compare": tiered.effective_price_to_compare(),
        }
    )


def premium_table(
    site: SiteProfiles,
    tiered: RateSchedule,
    offsets: tuple[float, ...] = (0.1, 0.25, 0.4, 0.5, 0.6, 0.75, 1.0, 1.25),
    regimes: tuple[Regime, ...] = (
        Regime.NET_BILLING,
        Regime.MONTHLY_EXPIRE,
        Regime.ANNUAL_TRUEUP_PTC,
    ),
    export_rate: float = 0.045,
) -> pd.DataFrame:
    """Solar savings under the tiered tariff versus its flat equivalent."""
    flat = flat_equivalent(site, tiered)
    base_t = annual_bill(site.index, site.load_kwh, None, tiered).total
    base_f = annual_bill(site.index, site.load_kwh, None, flat).total
    rows = []
    for regime in regimes:
        for offset in offsets:
            pv = site.pv_kwh(site.pv_kw_for_offset(offset))
            t = annual_bill(site.index, site.load_kwh, pv, tiered,
                            regime=regime, export_rate=export_rate).total
            f = annual_bill(site.index, site.load_kwh, pv, flat,
                            regime=regime, export_rate=export_rate).total
            save_t, save_f = base_t - t, base_f - f
            rows.append({
                "regime": regime.value,
                "offset": offset,
                "pv_kwh": float(pv.sum()),
                "savings_tiered": save_t,
                "savings_flat": save_f,
                "premium": save_t - save_f,
                "premium_pct": 100.0 * (save_t - save_f) / save_f if save_f else np.nan,
                "value_per_pv_kwh_tiered": save_t / float(pv.sum()),
                "value_per_pv_kwh_flat": save_f / float(pv.sum()),
            })
    return pd.DataFrame(rows)


def rates_summary(site: SiteProfiles, tiered: RateSchedule) -> dict:
    """The three prices a reader needs to interpret the table."""
    tiers = tiered.energy_tiers[0]
    return {
        "baseline_block_rate": tiers[0].total,
        "top_block_rate": tiers[-1].total,
        "threshold_kwh": tiers[0].max_kwh,
        "flat_equivalent_rate": flat_equivalent(site, tiered).energy_tiers[0][0].total,
    }


def months_in_top_block(site: SiteProfiles, tiered: RateSchedule, offset: float,
                        regime: Regime) -> int:
    """How many months still bill some energy in the top block at this offset."""
    threshold = tiered.energy_tiers[0][0].max_kwh
    pv = site.pv_kwh(site.pv_kw_for_offset(offset))
    net = site.load_kwh - pv
    imp = np.clip(net, 0, None)
    months = site.index.month.to_numpy()
    if regime is Regime.NET_BILLING:
        billed = pd.Series(imp).groupby(months).sum()
    else:
        billed = pd.Series(net).groupby(months).sum().clip(lower=0)
    return int((billed > threshold).sum())


__all__ = [
    "flat_equivalent",
    "premium_table",
    "rates_summary",
    "months_in_top_block",
    "tiered_energy_charge",
]
