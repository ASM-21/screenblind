"""Deterministic synthetic 8760 profiles.

Design note on honesty of the fixtures
--------------------------------------
The *shape* of the PV profile is physical: real solar geometry (declination,
equation of time, hour angle), Haurwitz clear-sky GHI, an Erbs beam/diffuse
split, isotropic transposition onto a fixed tilt, and a cell-temperature
derate. The *level* is then rescaled to a stated specific-yield benchmark
(kWh per kW-DC per year) so the annual energy is anchored to something a
reader can check against PVWatts rather than being an artifact of the
synthetic cloud model.

Load profiles are synthetic but temperature-responsive, so cooling-driven
coincidence between load and PV is preserved. Everything is seeded.

Swap these out for real data by passing measured 8760 arrays into the
billing engine directly; nothing downstream depends on this module.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass

import numpy as np
import pandas as pd

HOURS_PER_YEAR = 8760
SOLAR_CONSTANT = 1367.0

# Allentown, PA. Chosen as a representative eastern-PA location for solar
# geometry only; no utility-specific data is used.
DEFAULT_LAT = 40.60
DEFAULT_LON = -75.49
DEFAULT_TZ_MERIDIAN = -75.0  # EST

# PVWatts v8, Allentown PA, fixed tilt = latitude, azimuth 180, 14.08% losses
# lands in the low 1200s kWh/kW-yr. Stated here so the calibration is auditable.
PVWATTS_BENCHMARK_KWH_PER_KW_YR = 1250.0


@dataclass(frozen=True)
class SiteProfiles:
    """An 8760 hourly bundle for one customer at one site."""

    index: pd.DatetimeIndex
    load_kwh: np.ndarray
    pv_kwh_per_kw: np.ndarray
    temp_f: np.ndarray

    def pv_kwh(self, dc_kw: float) -> np.ndarray:
        return self.pv_kwh_per_kw * dc_kw

    def pv_kw_for_offset(self, offset: float) -> float:
        """DC kW whose annual output equals `offset` x annual load."""
        annual_yield = float(self.pv_kwh_per_kw.sum())
        return offset * float(self.load_kwh.sum()) / annual_yield


def hourly_index(year: int = 2023) -> pd.DatetimeIndex:
    if calendar.isleap(year):
        raise ValueError(
            f"{year} is a leap year (8784 hours); the engine assumes 8760. "
            "Pick a non-leap year or drop Feb 29 from measured data."
        )
    return pd.date_range(f"{year}-01-01", periods=HOURS_PER_YEAR, freq="h")


def _solar_position(
    index: pd.DatetimeIndex,
    lat: float = DEFAULT_LAT,
    lon: float = DEFAULT_LON,
    tz_meridian: float = DEFAULT_TZ_MERIDIAN,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (cos_zenith, declination_rad, hour_angle_rad) at hour midpoints."""
    n = index.dayofyear.to_numpy().astype(float)
    clock_hour = index.hour.to_numpy().astype(float) + 0.5  # hour-beginning stamps

    decl = np.radians(23.45) * np.sin(np.radians(360.0 * (284.0 + n) / 365.0))

    b = np.radians(360.0 * (n - 81.0) / 364.0)
    eot_min = 9.87 * np.sin(2 * b) - 7.53 * np.cos(b) - 1.5 * np.sin(b)
    solar_hour = clock_hour + (4.0 * (lon - tz_meridian) + eot_min) / 60.0
    omega = np.radians(15.0 * (solar_hour - 12.0))

    lat_r = np.radians(lat)
    cos_z = np.sin(lat_r) * np.sin(decl) + np.cos(lat_r) * np.cos(decl) * np.cos(omega)
    return np.clip(cos_z, 0.0, 1.0), decl, omega


def _clear_sky_ghi(cos_z: np.ndarray) -> np.ndarray:
    """Haurwitz clear-sky global horizontal irradiance, W/m2."""
    out = np.zeros_like(cos_z)
    day = cos_z > 0.01
    out[day] = 1098.0 * cos_z[day] * np.exp(-0.059 / cos_z[day])
    return out


def _erbs_diffuse_fraction(kt: np.ndarray) -> np.ndarray:
    """Erbs correlation: diffuse fraction of GHI from the clearness index."""
    kt = np.clip(kt, 0.0, 1.0)
    df = np.where(
        kt <= 0.22,
        1.0 - 0.09 * kt,
        np.where(
            kt <= 0.80,
            0.9511
            - 0.1604 * kt
            + 4.388 * kt**2
            - 16.638 * kt**3
            + 12.336 * kt**4,
            0.165,
        ),
    )
    return np.clip(df, 0.0, 1.0)


def ambient_temp_f(index: pd.DatetimeIndex, seed: int = 7) -> np.ndarray:
    """Allentown-ish dry-bulb: annual sinusoid + diurnal swing + AR(1) weather."""
    rng = np.random.default_rng(seed)
    n = index.dayofyear.to_numpy().astype(float)
    hour = index.hour.to_numpy().astype(float)

    annual = 51.5 - 22.5 * np.cos(2 * np.pi * (n - 20.0) / 365.0)
    diurnal = 9.0 * np.sin(2 * np.pi * (hour - 9.0) / 24.0)

    # Daily weather anomaly, persistent day to day.
    anom = np.zeros(366)
    for i in range(1, 366):
        anom[i] = 0.72 * anom[i - 1] + rng.normal(0.0, 3.0)
    return annual + diurnal + anom[n.astype(int)]


def pv_profile(
    index: pd.DatetimeIndex,
    lat: float = DEFAULT_LAT,
    tilt_deg: float | None = None,
    temp_f: np.ndarray | None = None,
    target_yield_kwh_per_kw: float = PVWATTS_BENCHMARK_KWH_PER_KW_YR,
    seed: int = 11,
) -> np.ndarray:
    """Hourly AC energy per kW-DC installed, calibrated to a specific yield."""
    tilt = np.radians(lat if tilt_deg is None else tilt_deg)
    cos_z, decl, omega = _solar_position(index, lat=lat)
    ghi_clear = _clear_sky_ghi(cos_z)

    # Persistent cloudiness, seasonally biased (PA winters are duller).
    rng = np.random.default_rng(seed)
    n = index.dayofyear.to_numpy().astype(float)
    walk = np.zeros(366)
    for i in range(1, 366):
        walk[i] = 0.6 * walk[i - 1] + rng.normal(0.0, 0.9)
    seasonal_kt = 0.72 + 0.10 * np.sin(2 * np.pi * (np.arange(366) - 100.0) / 365.0)
    daily_kt = np.clip(seasonal_kt + 0.08 * walk, 0.25, 0.95)
    kt = daily_kt[n.astype(int)] * (0.95 + 0.10 * rng.random(len(index)))
    kt = np.clip(kt, 0.05, 0.95)

    ghi = ghi_clear * kt
    dhi = ghi * _erbs_diffuse_fraction(kt)
    dni = np.zeros_like(ghi)
    day = cos_z > 0.01
    dni[day] = (ghi[day] - dhi[day]) / cos_z[day]

    lat_r = np.radians(lat)
    cos_inc = np.cos(lat_r - tilt) * np.cos(decl) * np.cos(omega) + np.sin(
        lat_r - tilt
    ) * np.sin(decl)
    cos_inc = np.clip(cos_inc, 0.0, 1.0)

    poa = (
        dni * cos_inc
        + dhi * (1.0 + np.cos(tilt)) / 2.0
        + ghi * 0.2 * (1.0 - np.cos(tilt)) / 2.0
    )
    poa = np.where(day, poa, 0.0)

    if temp_f is None:
        temp_f = ambient_temp_f(index)
    temp_c = (temp_f - 32.0) * 5.0 / 9.0
    cell_c = temp_c + poa / 800.0 * (45.0 - 20.0)
    dc = poa / 1000.0 * (1.0 + (-0.0035) * (cell_c - 25.0))
    ac = np.clip(dc, 0.0, None) * 0.86  # inverter + soiling + wiring + availability

    scale = target_yield_kwh_per_kw / ac.sum()
    return ac * scale


def residential_load(
    index: pd.DatetimeIndex,
    annual_kwh: float = 10_000.0,
    temp_f: np.ndarray | None = None,
    seed: int = 23,
) -> np.ndarray:
    """Single-family PA home: gas heat, central AC, evening-peaking."""
    rng = np.random.default_rng(seed)
    if temp_f is None:
        temp_f = ambient_temp_f(index)
    hour = index.hour.to_numpy().astype(float)
    weekend = (index.dayofweek.to_numpy() >= 5).astype(float)

    base = 0.30
    morning = 0.28 * np.exp(-0.5 * ((hour - 7.0) / 1.4) ** 2)
    evening = 0.55 * np.exp(-0.5 * ((hour - 19.5) / 2.2) ** 2)
    midday = 0.12 * np.exp(-0.5 * ((hour - 13.0) / 3.0) ** 2)
    shape = base + morning + evening + midday * (1.0 + 1.6 * weekend)

    cdh = np.clip(temp_f - 68.0, 0.0, None)
    hdh = np.clip(55.0 - temp_f, 0.0, None)
    # Cooling lags the outdoor temperature by roughly two hours of thermal mass.
    cool = 0.055 * np.convolve(cdh, np.array([0.2, 0.3, 0.3, 0.2]), mode="same")
    heat = 0.010 * hdh  # gas furnace: blower and pumps only

    load = (shape + cool + heat) * rng.lognormal(0.0, 0.10, len(index))
    return load * (annual_kwh / load.sum())


def small_commercial_load(
    index: pd.DatetimeIndex,
    annual_kwh: float = 120_000.0,
    temp_f: np.ndarray | None = None,
    seed: int = 31,
) -> np.ndarray:
    """Small commercial: weekday-occupied, cooling-driven summer peak."""
    rng = np.random.default_rng(seed)
    if temp_f is None:
        temp_f = ambient_temp_f(index)
    hour = index.hour.to_numpy().astype(float)
    weekday = (index.dayofweek.to_numpy() < 5).astype(float)

    occupied = ((hour >= 7.0) & (hour < 19.0)).astype(float) * weekday
    shape = 9.0 + 15.0 * occupied + 1.5 * (1.0 - occupied)

    cdh = np.clip(temp_f - 65.0, 0.0, None)
    cool = 0.30 * cdh * (0.45 + 0.55 * occupied)

    load = (shape + cool) * rng.lognormal(0.0, 0.06, len(index))
    return load * (annual_kwh / load.sum())


def build_site(
    sector: str = "residential",
    year: int = 2023,
    annual_kwh: float | None = None,
) -> SiteProfiles:
    index = hourly_index(year)
    temp = ambient_temp_f(index)
    pv = pv_profile(index, temp_f=temp)
    if sector == "residential":
        load = residential_load(index, annual_kwh or 10_000.0, temp_f=temp)
    elif sector == "commercial":
        load = small_commercial_load(index, annual_kwh or 120_000.0, temp_f=temp)
    else:  # pragma: no cover
        raise ValueError(f"unknown sector {sector!r}")
    return SiteProfiles(index=index, load_kwh=load, pv_kwh_per_kw=pv, temp_f=temp)
