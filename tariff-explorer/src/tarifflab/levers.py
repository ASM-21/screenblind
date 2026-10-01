"""Which matters more for a solar customer's bill: the netting period or the
export price?

FINDINGS.md claim 3 asserted that the netting period is the larger lever. Until
this module existed, nothing computed it: the claim was prose. This isolates the
two levers so the ranking is measured rather than asserted.

Isolating them is the whole difficulty, because the two are entangled in every
real tariff. Under annual netting most exported kWh never receive the export
price at all: they offset consumption later in the year, which is worth the
retail rate. So "a better export price" and "a longer netting window" can both
lower a bill, and the regimes that real regulators choose move both at once.

The decomposition holds one fixed while moving the other:

- **Export-price lever.** Netting stays at the hour (net billing). The export
  price moves from the avoided-cost floor up to a ceiling.
- **Netting-period lever.** The export price stays at the floor. The netting
  window moves from the hour to the year, with any surplus left at the annual
  true-up paid at that same floor price.

Both levers therefore start from the identical bill, and the only difference
between their endpoints is which lever moved.

The ranking cannot be answered in the abstract, and that is the finding. At an
export price equal to retail the price lever recovers the whole gap by
definition, so the comparison only means something against an export price a
regulator would actually set. The ceilings tested are taken from the regulatory
record in LITERATURE.md rather than invented: California's Net Billing Tariff
(CPUC D.22-12-056), reported to average about $0.08/kWh, and Nevada's NMR-2025,
which credits excess at 75% of retail.

Modeling note, stated here because it is a substitution: the tariffs are the
repository's synthetic URDB-format fixtures, not filed rates. The *ranking* is
the transferable result; the dollar figures are not.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .billing import Regime, annual_bill
from .profiles import SiteProfiles
from .rates import RateSchedule

# Avoided energy cost used throughout the repository, $/kWh.
EXPORT_FLOOR = 0.045

# California Net Billing Tariff, average export credit as reported in the
# regulatory record summarized in LITERATURE.md (CPUC D.22-12-056).
CA_NBT_EXPORT = 0.08

# Nevada NMR-2025 credits excess at 75% of the retail rate.
NV_RETAIL_FRACTION = 0.75


@dataclass(frozen=True)
class LeverResult:
    offset: float
    baseline_bill: float           # hourly netting, export at the floor
    netting_lever: float           # $ saved by lengthening netting to a year
    price_lever_ca: float          # $ saved by raising export price to CA level
    price_lever_nv: float          # $ saved by raising export price to 75% retail
    price_lever_breakeven: float   # export price matching the netting lever

    @property
    def netting_dominates_ca(self) -> bool:
        return self.netting_lever > self.price_lever_ca

    @property
    def netting_dominates_nv(self) -> bool:
        return self.netting_lever > self.price_lever_nv

    def as_dict(self) -> dict:
        return {
            "offset": self.offset,
            "baseline_bill": self.baseline_bill,
            "netting_lever": self.netting_lever,
            "price_lever_ca": self.price_lever_ca,
            "price_lever_nv": self.price_lever_nv,
            "price_lever_breakeven": self.price_lever_breakeven,
            "netting_over_ca": self.netting_lever / self.price_lever_ca
            if self.price_lever_ca > 0
            else float("inf"),
            "netting_over_nv": self.netting_lever / self.price_lever_nv
            if self.price_lever_nv > 0
            else float("inf"),
            "netting_dominates_ca": self.netting_dominates_ca,
            "netting_dominates_nv": self.netting_dominates_nv,
        }


def _net_billing(site, pv, rate, price) -> float:
    return annual_bill(
        site.index, site.load_kwh, pv, rate, regime=Regime.NET_BILLING,
        export_rate=price,
    ).total


def _annual_netting_at(site, pv, rate, price) -> float:
    """Annual netting, with the year-end surplus paid at `price`.

    Implemented by setting the true-up price, which is exactly the residual
    valuation under ANNUAL_TRUEUP_PTC. The netting itself is unchanged.
    """
    priced = rate.model_copy(update={"price_to_compare": price})
    return annual_bill(
        site.index, site.load_kwh, pv, priced, regime=Regime.ANNUAL_TRUEUP_PTC,
    ).total


def decompose(
    site: SiteProfiles,
    rate: RateSchedule,
    offset: float = 1.0,
    floor: float = EXPORT_FLOOR,
) -> LeverResult:
    pv = site.pv_kwh(site.pv_kw_for_offset(offset))
    retail = rate.blended_energy_rate()

    baseline = _net_billing(site, pv, rate, floor)
    netting = baseline - _annual_netting_at(site, pv, rate, floor)
    price_ca = baseline - _net_billing(site, pv, rate, CA_NBT_EXPORT)
    price_nv = baseline - _net_billing(site, pv, rate, NV_RETAIL_FRACTION * retail)

    # Net billing is linear in export price (see breakeven_export_rate), so the
    # price that buys the same saving as the netting lever is closed form.
    exported = annual_bill(
        site.index, site.load_kwh, pv, rate, regime=Regime.NET_BILLING,
        export_rate=0.0,
    ).export_kwh
    breakeven = floor + netting / exported if exported > 0 else float("nan")

    return LeverResult(
        offset=offset,
        baseline_bill=baseline,
        netting_lever=netting,
        price_lever_ca=price_ca,
        price_lever_nv=price_nv,
        price_lever_breakeven=breakeven,
    )


def lever_table(
    site: SiteProfiles,
    rate: RateSchedule,
    offsets: tuple[float, ...] = (0.25, 0.5, 0.75, 1.0, 1.25),
) -> pd.DataFrame:
    return pd.DataFrame([decompose(site, rate, o).as_dict() for o in offsets])
