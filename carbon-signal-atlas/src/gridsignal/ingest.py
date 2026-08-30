"""Load CarbonCast per-balancing-authority hourly data.

Source: https://github.com/carbonfirst/CarbonCast (Apache-2.0), the same
repository track 6 used for PJM. Each `<BA>_direct_emissions.csv` carries an
hourly UTC timestamp, a direct-emissions carbon intensity in gCO2/kWh, and
generation by fuel in MW. Coverage is 2020-01-01 through 2021-12-31,
17,544 hours, for every region here.

Two ingest traps, both pinned with tests:

1. **The fuel columns differ by region.** BPAT has no coal, FPL has no wind or
   hydro, NYISO has no coal or solar. Code that assumes a fixed column list
   silently reads zeros or raises. Fuels are discovered from the header.

2. **Total generation is the sum of the fuel columns, not a stored field.**
   There is no demand column in these files, so hourly generation is the only
   available load proxy. Because a balancing authority also imports and
   exports, this proxy is net of interchange and is NOT the same as demand.
   Every result that depends on it is a within-BA-generation result.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

# Zero-carbon at the point of generation. Everything else burns something.
CLEAN_FUELS = ("nuclear", "hydro", "solar", "wind", "geothermal")
# Weather-driven and effectively must-run: the renewable-ramp control.
VARIABLE_RENEWABLES = ("solar", "wind")

# Short descriptions used in figures and the README. Stated, not derived.
REGION_NOTES = {
    "CISO": "California ISO, solar-dominated",
    "ERCO": "ERCOT, wind-dominated",
    "BPAT": "Bonneville, hydro-dominated",
    "PJM": "PJM, coal/gas/nuclear",
    "FPL": "Florida Power & Light, gas-dominated",
    "ISNE": "ISO New England, gas-dominated",
    "NYISO": "New York ISO, gas/hydro/nuclear",
    "DE": "Germany, high-renewable thermal backup",
    "ES": "Spain, hydro/nuclear/wind",
    "PL": "Poland, coal-dominated",
    "NL": "Netherlands, gas-dominated",
    "SE": "Sweden, hydro/nuclear",
    "AUS_QLD": "Queensland, coal-dominated",
}

US_REGIONS = ("CISO", "ERCO", "BPAT", "PJM", "FPL", "ISNE", "NYISO")
NON_US_REGIONS = ("DE", "ES", "PL", "NL", "SE", "AUS_QLD")
# The default. Restricting to US_REGIONS is what made the earlier version of
# this analysis report a universal inversion that does not hold: adding these
# six grids produced two counterexamples (SE, ES).
ALL_REGIONS = US_REGIONS + NON_US_REGIONS


@dataclass(frozen=True)
class RegionData:
    """One balancing authority's hourly series."""

    code: str
    index: pd.DatetimeIndex
    intensity: np.ndarray  # gCO2/kWh, average (published) signal
    generation: np.ndarray  # MW total across all fuels
    renewable: np.ndarray  # MW solar + wind
    clean: np.ndarray  # MW all zero-carbon fuels
    fuels: dict[str, np.ndarray]  # MW by fuel name

    @property
    def n_hours(self) -> int:
        return len(self.index)

    @property
    def emissions(self) -> np.ndarray:
        """Hourly emissions in kg CO2 (gCO2/kWh x MWh = g x 1000 = kg)."""
        return self.intensity * self.generation

    def renewable_share(self) -> float:
        return float(self.renewable.sum() / self.generation.sum())

    def clean_share(self) -> float:
        return float(self.clean.sum() / self.generation.sum())

    def summary(self) -> dict:
        return {
            "region": self.code,
            "note": REGION_NOTES.get(self.code, ""),
            "hours": self.n_hours,
            "mean_intensity": float(self.intensity.mean()),
            "renewable_share": self.renewable_share(),
            "clean_share": self.clean_share(),
            "fuels": ",".join(sorted(self.fuels)),
        }


def _fuel_columns(df: pd.DataFrame) -> list[str]:
    skip = {"UTC time", "Local time", "carbon_intensity"}
    return [c for c in df.columns if c not in skip and not c.startswith("Unnamed")]


def load_region(code: str, data_dir: Path | None = None) -> RegionData:
    path = (data_dir or DATA_DIR) / f"{code}_direct_emissions.csv"
    if not path.exists():
        raise FileNotFoundError(
            f"no data for {code!r} at {path}. Fetch it from the CarbonCast "
            "repo: data/<BA>/<BA>_direct_emissions.csv"
        )
    df = pd.read_csv(path)
    if "carbon_intensity" not in df.columns:
        raise ValueError(f"{code}: file has no carbon_intensity column")

    index = pd.DatetimeIndex(pd.to_datetime(df["UTC time"]))
    fuel_names = _fuel_columns(df)
    if not fuel_names:
        raise ValueError(f"{code}: no fuel columns found")

    fuels = {f: df[f].to_numpy(dtype=float) for f in fuel_names}
    generation = np.sum(list(fuels.values()), axis=0)
    renewable = np.sum(
        [fuels[f] for f in VARIABLE_RENEWABLES if f in fuels] or [np.zeros(len(df))],
        axis=0,
    )
    clean = np.sum(
        [fuels[f] for f in CLEAN_FUELS if f in fuels] or [np.zeros(len(df))], axis=0
    )

    return RegionData(
        code=code,
        index=index,
        intensity=df["carbon_intensity"].to_numpy(dtype=float),
        generation=generation,
        renewable=renewable,
        clean=clean,
        fuels=fuels,
    )


def load_all(
    codes: tuple[str, ...] = ALL_REGIONS, data_dir: Path | None = None
) -> dict[str, RegionData]:
    return {c: load_region(c, data_dir=data_dir) for c in codes}


def inventory(regions: dict[str, RegionData]) -> pd.DataFrame:
    return pd.DataFrame([r.summary() for r in regions.values()])
