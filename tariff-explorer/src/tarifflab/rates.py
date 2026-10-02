"""Rate schedule schema and an OpenEI URDB parser.

The parser consumes the real URDB record shape (`energyratestructure`,
`energyweekdayschedule`, `flatdemandmonths`, ...), so the fixtures in
`fixtures/` and a live API pull go through exactly the same code path. The
fixtures are synthetic in their numbers, not in their format.

Anything the engine cannot price is recorded on `RateSchedule.unsupported`
rather than silently dropped, so a bill computed from a partially-understood
tariff announces itself.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from pydantic import BaseModel, Field

MONTHS = 12
HOURS = 24


class EnergyTier(BaseModel):
    rate: float  # $/kWh
    adj: float = 0.0  # $/kWh adjustment, added to rate
    max_kwh: float | None = None  # tier ceiling within the billing month

    @property
    def total(self) -> float:
        return self.rate + self.adj


class DemandTier(BaseModel):
    rate: float  # $/kW-month
    adj: float = 0.0
    max_kw: float | None = None

    @property
    def total(self) -> float:
        return self.rate + self.adj


class RateSchedule(BaseModel):
    """A billing-determinant view of a tariff."""

    label: str
    utility: str = ""
    name: str = ""
    sector: str = "Residential"

    fixed_monthly: float = 0.0  # $/month
    min_monthly: float = 0.0  # $/month floor on the total bill

    # period index -> tiers
    energy_tiers: list[list[EnergyTier]] = Field(default_factory=list)
    # 12x24 period-index matrices
    energy_weekday: list[list[int]] = Field(default_factory=list)
    energy_weekend: list[list[int]] = Field(default_factory=list)

    # Time-of-use demand, same schedule shape as energy.
    demand_tiers: list[list[DemandTier]] = Field(default_factory=list)
    demand_weekday: list[list[int]] = Field(default_factory=list)
    demand_weekend: list[list[int]] = Field(default_factory=list)

    # Non-coincident ("flat") demand: one structure index per month.
    flat_demand_tiers: list[list[DemandTier]] = Field(default_factory=list)
    flat_demand_months: list[int] = Field(default_factory=list)

    # PA Chapter 75 annual true-up is at the price to compare (generation +
    # transmission), not the bundled retail rate. Not a URDB field; supplied
    # separately and carried here so the true-up is explicit, never inferred.
    price_to_compare: float | None = None

    # Tiered energy blocks and demand ratchets. Both default to inactive, so a
    # tariff that does not declare them behaves exactly as before.
    ratchet_percent: float = 0.0
    ratchet_window_months: int = 11
    tiers_priced: bool = False

    unsupported: list[str] = Field(default_factory=list)

    # ---- derived lookups -------------------------------------------------

    def energy_rate_matrix(self) -> tuple[np.ndarray, np.ndarray]:
        """(weekday, weekend) 12x24 arrays of first-tier $/kWh."""
        return (
            self._rate_matrix(self.energy_weekday, self.energy_tiers),
            self._rate_matrix(self.energy_weekend, self.energy_tiers),
        )

    def demand_rate_matrix(self) -> tuple[np.ndarray, np.ndarray]:
        return (
            self._rate_matrix(self.demand_weekday, self.demand_tiers),
            self._rate_matrix(self.demand_weekend, self.demand_tiers),
        )

    @staticmethod
    def _rate_matrix(schedule: list[list[int]], tiers: list[list]) -> np.ndarray:
        if not schedule or not tiers:
            return np.zeros((MONTHS, HOURS))
        out = np.zeros((MONTHS, HOURS))
        for m in range(MONTHS):
            for h in range(HOURS):
                out[m, h] = tiers[schedule[m][h]][0].total
        return out

    def flat_demand_rate(self, month_index: int) -> float:
        """$/kW-month non-coincident demand charge for a 0-based month."""
        if not self.flat_demand_tiers or not self.flat_demand_months:
            return 0.0
        return self.flat_demand_tiers[self.flat_demand_months[month_index]][0].total

    def has_demand_charges(self) -> bool:
        return bool(self.demand_tiers) or bool(self.flat_demand_tiers)

    def blended_energy_rate(self) -> float:
        """Simple mean of the weekday first-tier energy rates, $/kWh."""
        wd, we = self.energy_rate_matrix()
        return float(np.mean([wd.mean(), we.mean()]))

    def effective_price_to_compare(self) -> float:
        """Annual true-up price. Defaults to a stated share of the blended rate."""
        if self.price_to_compare is not None:
            return self.price_to_compare
        # Eastern-PA residential generation + transmission has recently run
        # near half
        # of the all-in bundled rate. Stated, not derived; override in configs.
        return 0.50 * self.blended_energy_rate()


# ---- URDB ingest ---------------------------------------------------------


def _expand_schedule(raw: list, what: str, unsupported: list[str]) -> list[list[int]]:
    if not raw:
        return []
    if len(raw) != MONTHS or any(len(row) != HOURS for row in raw):
        unsupported.append(f"{what}: expected a 12x24 schedule")
        return []
    return [[int(v) for v in row] for row in raw]


def _energy_tiers(raw: list, unsupported: list[str]) -> list[list[EnergyTier]]:
    out: list[list[EnergyTier]] = []
    for i, period in enumerate(raw or []):
        tiers = [
            EnergyTier(
                rate=float(t.get("rate", 0.0)),
                adj=float(t.get("adj", 0.0) or 0.0),
                max_kwh=t.get("max"),
            )
            for t in period
        ]
        if len(tiers) > 1:
            unsupported.append(
                f"energy period {i}: {len(tiers)} tiers, only tier 1 is priced"
            )
        out.append(tiers)
    return out


def _demand_tiers(raw: list, what: str, unsupported: list[str]) -> list[list[DemandTier]]:
    out: list[list[DemandTier]] = []
    for i, period in enumerate(raw or []):
        tiers = [
            DemandTier(
                rate=float(t.get("rate", 0.0)),
                adj=float(t.get("adj", 0.0) or 0.0),
                max_kw=t.get("max"),
            )
            for t in period
        ]
        if len(tiers) > 1:
            unsupported.append(
                f"{what} period {i}: {len(tiers)} tiers, only tier 1 is priced"
            )
        out.append(tiers)
    return out


def parse_urdb(record: dict, price_to_compare: float | None = None) -> RateSchedule:
    """Convert one OpenEI URDB record into a RateSchedule."""
    unsupported: list[str] = []

    fixed = float(record.get("fixedchargefirstmeter", 0.0) or 0.0)
    units = (record.get("fixedchargeunits") or "$/month").lower()
    if units.startswith("$/day"):
        fixed *= 30.4
    elif not units.startswith("$/month"):
        unsupported.append(f"fixed charge units {units!r} treated as $/month")

    min_charge = float(record.get("mincharge", 0.0) or 0.0)
    min_units = (record.get("minchargeunits") or "$/month").lower()
    if min_charge and not min_units.startswith("$/month"):
        unsupported.append(f"minimum charge units {min_units!r} not applied")
        min_charge = 0.0

    for key in ("energyratestructure",):
        if not record.get(key):
            unsupported.append(f"missing {key}; energy will price at $0")

    flat_months = [int(m) for m in (record.get("flatdemandmonths") or [])]
    if flat_months and len(flat_months) != MONTHS:
        unsupported.append("flatdemandmonths is not length 12; ignored")
        flat_months = []

    for key in ("demandratchetpercentage", "coincidentratestructure"):
        if record.get(key):
            unsupported.append(f"{key} present but not modeled")

    return RateSchedule(
        label=str(record.get("label", "unlabeled")),
        utility=str(record.get("utility", "")),
        name=str(record.get("name", "")),
        sector=str(record.get("sector", "Residential")),
        fixed_monthly=fixed,
        min_monthly=min_charge,
        energy_tiers=_energy_tiers(record.get("energyratestructure"), unsupported),
        energy_weekday=_expand_schedule(
            record.get("energyweekdayschedule"), "energyweekdayschedule", unsupported
        ),
        energy_weekend=_expand_schedule(
            record.get("energyweekendschedule"), "energyweekendschedule", unsupported
        ),
        demand_tiers=_demand_tiers(
            record.get("demandratestructure"), "demand", unsupported
        ),
        demand_weekday=_expand_schedule(
            record.get("demandweekdayschedule"), "demandweekdayschedule", unsupported
        ),
        demand_weekend=_expand_schedule(
            record.get("demandweekendschedule"), "demandweekendschedule", unsupported
        ),
        flat_demand_tiers=_demand_tiers(
            record.get("flatdemandstructure"), "flat demand", unsupported
        ),
        flat_demand_months=flat_months,
        price_to_compare=price_to_compare,
        unsupported=unsupported,
    )


def load_rate(path: str | Path, price_to_compare: float | None = None) -> RateSchedule:
    """Load a URDB-shaped JSON file (fixture or a saved API response)."""
    record = json.loads(Path(path).read_text())
    if "items" in record:  # a raw API envelope
        record = record["items"][0]
    schedule = parse_urdb(record, price_to_compare=price_to_compare)
    # Wire tiered energy and demand ratchets when the tariff declares them.
    # A no-op for tariffs that declare neither, so existing fixtures are
    # priced exactly as before. Imported here to avoid a circular import.
    from .tiers import parse_tiers_and_ratchet

    if len(schedule.energy_tiers) == 1:
        schedule = parse_tiers_and_ratchet(record, schedule)
    return schedule
