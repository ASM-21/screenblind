"""Re-run the atlas under dispatch choices a careful reviewer could have made.

The headline results (the average signal backfires in 11 of 13 regions; the
damage tracks the hourly correlation of the two signals, r = -0.91) were
produced with a block dispatcher that picks each day's cheapest and dearest
hours with no regard to order, and that cycles every day whether or not the
cycle can pay for its own losses. Both are simplifications. This module reruns
the full analysis with each relaxed and reports what survives, whatever the
answer turns out to be.

Variants:

- ``baseline``: the dispatcher every headline number was produced with.
- ``chronological``: the battery starts each day empty, so charging must
  precede discharging.
- ``skip_unprofitable``: the scheduler idles on days where its own signal says
  the cycle cannot cover round-trip losses.
- ``both``: chronological and idling together, the most realistic of the four.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .dispatch import Flexible, atlas
from .ingest import RegionData, load_all
from .marginal import signal_table
from .report import MIN_R2, identified

VARIANTS: dict[str, Flexible] = {
    "baseline": Flexible(),
    "chronological": Flexible(chronological=True),
    "skip_unprofitable": Flexible(skip_unprofitable=True),
    "both": Flexible(chronological=True, skip_unprofitable=True),
}


@dataclass(frozen=True)
class VariantResult:
    variant: str
    n_regions: int
    n_worse: int  # regions where the average signal raises marginal emissions
    worse: tuple[str, ...]
    corr_shape: float  # penalty vs hourly avg-marginal correlation, identified regions
    corr_clean: float  # penalty vs zero-carbon share, identified regions
    penalty_median: float

    def as_dict(self) -> dict:
        return {
            "variant": self.variant,
            "n_regions": self.n_regions,
            "n_worse": self.n_worse,
            "worse": ",".join(self.worse),
            "corr_shape": self.corr_shape,
            "corr_clean": self.corr_clean,
            "penalty_median": self.penalty_median,
        }


def _penalties(regions: dict[str, RegionData], flex: Flexible) -> pd.Series:
    """Marginal-emissions change from scheduling on the average signal, %."""
    d = atlas(regions, flex=flex)
    sel = d[(d.optimized_on == "average") & (d.scored_on == "marginal")]
    return sel.set_index("region")["pct_change"]


def run_variant(
    name: str, regions: dict[str, RegionData], signals: pd.DataFrame,
    clean: pd.Series, ok: set[str],
) -> VariantResult:
    pen = _penalties(regions, VARIANTS[name])
    idn = [r for r in pen.index if r in ok]
    shape = signals.loc[idn, "hourly_corr"]
    return VariantResult(
        variant=name,
        n_regions=len(pen),
        n_worse=int((pen > 0).sum()),
        worse=tuple(sorted(pen.index[pen > 0])),
        corr_shape=float(np.corrcoef(shape, pen.loc[idn])[0, 1]),
        corr_clean=float(np.corrcoef(clean.loc[idn], pen.loc[idn])[0, 1]),
        penalty_median=float(pen.loc[idn].median()),
    )


def robustness_table(regions: dict[str, RegionData] | None = None) -> pd.DataFrame:
    regions = regions or load_all()
    signals = signal_table(regions).set_index("region")
    clean = pd.Series({c: r.clean_share() for c, r in regions.items()})
    fits = identified(regions)
    ok = set(fits.loc[fits["r2"] >= MIN_R2, "region"])
    rows = [run_variant(v, regions, signals, clean, ok).as_dict() for v in VARIANTS]
    return pd.DataFrame(rows)


def per_region(regions: dict[str, RegionData] | None = None) -> pd.DataFrame:
    """Penalty for every region under every variant, for inspection."""
    regions = regions or load_all()
    return pd.DataFrame(
        {v: _penalties(regions, flex) for v, flex in VARIANTS.items()}
    )
