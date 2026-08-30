"""Sample a population of feeders and test the trend against it.

The claim under test, taken from track 2's three archetypes:

    the Fast Track 15% screen becomes more conservative (larger
    hosting-capacity-to-screen ratio) as the feeder gets stiffer

Three archetypes can display a trend but cannot falsify one, because with three
points every monotone ordering has a story. This module draws feeders from
independent parameter ranges, discards the ones that are not physically valid
at baseline, and reports the relationship across whatever survives.

Sampling is deliberately *independent per parameter* rather than along an
archetype axis. Real archetypes correlate their parameters: urban feeders are
short AND strongly sourced AND heavily loaded. Sampling independently breaks
those correlations on purpose, which is what makes it possible to see which
parameter is actually doing the work, and produces combinations no archetype
covers.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .feeder import FeederSpec, baseline_feasible
from .hosting import hosting_capacity

# Ranges span realistic US distribution practice at 12.47 kV. Each is drawn
# independently; the rejection step then removes combinations that cannot work.
RANGES: dict[str, tuple[float, float]] = {
    "length_km": (2.0, 22.0),
    "sc_mva": (50.0, 600.0),
    "peak_load_mw": (1.5, 14.0),
    "r_ohm_per_km": (0.11, 0.34),
    "x_ohm_per_km": (0.28, 0.45),
    "max_i_ka": (0.20, 0.65),
    "min_daytime_load_frac": (0.20, 0.55),
    "ltc_setpoint_pu": (1.015, 1.05),
    "taper": (0.0, 1.5),
}
N_BUSES = (6, 16)


@dataclass
class SweepOutcome:
    frame: pd.DataFrame
    n_drawn: int
    n_rejected: int

    @property
    def reject_rate(self) -> float:
        return self.n_rejected / self.n_drawn if self.n_drawn else float("nan")


def sample_spec(
    rng: np.random.Generator, explicit_source_impedance: bool = False
) -> FeederSpec:
    kw = {k: float(rng.uniform(*v)) for k, v in RANGES.items()}
    kw["n_buses"] = int(rng.integers(*N_BUSES))
    kw["explicit_source_impedance"] = explicit_source_impedance
    return FeederSpec(**kw)


def sweep(
    n: int = 300,
    seed: int = 17,
    progress_every: int = 0,
    explicit_source_impedance: bool = False,
) -> SweepOutcome:
    """Draw `n` feeders, keep the valid ones, and solve each."""
    rng = np.random.default_rng(seed)
    rows, rejected, drawn = [], 0, 0

    while len(rows) < n:
        drawn += 1
        spec = sample_spec(rng, explicit_source_impedance)
        ok, why = baseline_feasible(spec)
        if not ok:
            rejected += 1
            continue
        res = hosting_capacity(spec)
        row = res.as_dict()
        row["reject_reason"] = why
        rows.append(row)
        if progress_every and len(rows) % progress_every == 0:
            print(f"  {len(rows)}/{n} kept ({rejected} rejected)", flush=True)

    return SweepOutcome(pd.DataFrame(rows), drawn, rejected)


def trend_stats(df: pd.DataFrame) -> dict:
    """Correlations of the screen-conservatism ratio against candidate drivers.

    Stiffness is reported as `end_z_ohm` (lower = stiffer), so a *negative*
    correlation between end impedance and ratio is what the original claim
    predicts.
    """
    usable = df[np.isfinite(df["ratio"])]
    out = {"n": int(len(usable))}
    for col in (
        "end_z_ohm",
        "stiffness_ratio",
        "sc_mva",
        "length_km",
        "peak_load_mw",
        "line_z_ohm",
        "source_z_ohm",
    ):
        out[f"corr_{col}"] = float(np.corrcoef(usable[col], usable["ratio"])[0, 1])
    out["ratio_min"] = float(usable["ratio"].min())
    out["ratio_max"] = float(usable["ratio"].max())
    out["ratio_median"] = float(usable["ratio"].median())
    out["frac_binding_voltage"] = float((usable["binding"] == "voltage").mean())
    out["frac_binding_thermal"] = float((usable["binding"] == "thermal").mean())
    out["frac_screen_conservative"] = float((usable["ratio"] > 1.0).mean())
    out["frac_screen_permissive"] = float((usable["ratio"] < 1.0).mean())
    return out


def by_binding(df: pd.DataFrame) -> pd.DataFrame:
    """The trend, split by which limit actually binds.

    This is the split the archetypes could not show: with three feeders there
    were not enough of either kind to compare within a binding constraint.
    """
    usable = df[np.isfinite(df["ratio"])]
    rows = []
    for binding, grp in usable.groupby("binding"):
        if len(grp) < 5:
            continue
        rows.append(
            {
                "binding": binding,
                "n": len(grp),
                "ratio_median": grp["ratio"].median(),
                "corr_end_z": np.corrcoef(grp["end_z_ohm"], grp["ratio"])[0, 1],
                "corr_peak_load": np.corrcoef(grp["peak_load_mw"], grp["ratio"])[0, 1],
                "corr_sc_mva": np.corrcoef(grp["sc_mva"], grp["ratio"])[0, 1],
            }
        )
    return pd.DataFrame(rows)
