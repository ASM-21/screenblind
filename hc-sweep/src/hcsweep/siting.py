"""Where the generation sits: one project at the feeder end, against the full
Fast Track screen set.

SYNTHETIC. The feeders are the same synthetic population as claims 1-2,
replayed from their seed. No utility model or data is used. The regulatory
quantities below are transcribed from the FERC pro forma Small Generator
Interconnection Procedures (as posted after Order No. 2023-A; the Fast Track
eligibility table dates from Order No. 792, Docket RM13-2-000):

- Section 2.1 eligibility, certified inverter-based facilities. At a line
  voltage of at least 5 kV and below 15 kV: 2 MW regardless of location, 3 MW
  on a mainline within 2.5 electrical circuit miles of the substation. A
  mainline is "the three-phase backbone of a circuit", typically 4/0 AWG to
  795 kcmil, so the 336-477 ACSR trunk modeled here qualifies.
- Screen 2.2.1.2: aggregated generation "shall not exceed 15 % of the line
  section annual peak load as most recently measured at the substation."
- Screen 2.2.1.4: aggregated generation "shall not contribute more than 10 % to
  the distribution circuit's maximum fault current at the point on the high
  voltage (primary) level nearest the proposed point of change of ownership."

Claims 1-2 spread generation uniformly along the trunk, and the scope
conditions exclude single-point DER. A single project at the far end is the
case the uniform model is kindest to: on a radial trunk, voltage rise from an
injection grows with its electrical distance from the substation. Of the
screens above, only 2.2.1.4 and the eligibility distance tier depend on where
the project connects. This module asks whether they catch what 2.2.1.2,
which is location-blind, lets through.

Modeling choices, each stated so it can be attacked:

- Fault current is the bolted three-phase fault at the point of
  interconnection with a 1.0 pu prefault voltage, from the complex sum of
  source and line impedance. IEC 60909 maximum-case practice uses a voltage
  factor of 1.1, which raises fault current 10% and loosens the screen; 1.0
  gives the screen its strictest reading. At the end of a four-wire
  multigrounded trunk the single-line-to-ground fault is smaller than the
  three-phase one, so the three-phase fault is the maximum.
- An inverter's fault contribution is `k` times rated current. Sustained
  contribution is near 1.1-1.2; the rule of thumb in the literature is 2;
  sub-cycle peaks reach about 5 (Keller and Kroposki, NREL/TP-550-46698).
  Rated apparent power is taken equal to nameplate active power. An inverter
  oversized for volt-var (S/P about 1.11) tightens the screen by that factor.
"""

from __future__ import annotations

import math

import numpy as np

from .feeder import FeederSpec
from .hosting import FAST_TRACK_FRACTION, fast_track_limit, hosting_capacity

FAULT_SCREEN_FRACTION = 0.10  # screen 2.2.1.4
KM_PER_MILE = 1.609344
MAINLINE_MILES = 2.5

# Section 2.1, certified inverter-based facilities: (lower kV inclusive,
# upper kV exclusive, MW regardless of location, MW on a mainline within
# MAINLINE_MILES of the substation). Above 69 kV nothing is eligible.
ELIGIBILITY_TABLE: tuple[tuple[float, float, float, float], ...] = (
    (0.0, 5.0, 0.5, 0.5),
    (5.0, 15.0, 2.0, 3.0),
    (15.0, 30.0, 3.0, 4.0),
    (30.0, 69.0 + 1e-9, 4.0, 5.0),
)

# Inverter fault-current multiples tested. 2.0 is the literature's rule of
# thumb and the strictest plausible reading; 5.0 is a sub-cycle peak, kept as
# an extreme bound rather than a reading any utility applies.
FAULT_MULTIPLES: tuple[float, ...] = (1.1, 1.2, 1.5, 2.0, 5.0)

PLACEMENTS = ("uniform", "tail_quarter", "end")


def der_buses(spec: FeederSpec, placement: str) -> list[int] | None:
    """Bus indices that share the generation, or None for uniform."""
    if placement == "uniform":
        return None
    n_load = spec.n_buses - 1
    if placement == "end":
        return [spec.n_buses - 1]
    if placement == "tail_quarter":
        m = max(1, math.ceil(n_load / 4))
        return list(range(spec.n_buses - m, spec.n_buses))
    raise ValueError(f"unknown placement {placement!r}")


def bus_distance_km(spec: FeederSpec, bus: int) -> float:
    return bus * spec.length_km / (spec.n_buses - 1)


def source_impedance(spec: FeederSpec) -> complex:
    z = spec.source_impedance_ohm
    x = z / math.hypot(spec.rx_ratio, 1.0)
    return complex(spec.rx_ratio * x, x)


def fault_mva(spec: FeederSpec, distance_km: float, prefault_pu: float = 1.0) -> float:
    """Three-phase bolted fault MVA at a point `distance_km` down the trunk.

    S = prefault * V_LL^2 / |Z_source + Z_line|, which is sqrt(3) V_LL I_fault
    with I_fault = prefault * V_LL / (sqrt(3) |Z|).
    """
    z = source_impedance(spec) + complex(spec.r_ohm_per_km, spec.x_ohm_per_km) * distance_km
    return prefault_pu * spec.vn_kv**2 / abs(z)


def fault_screen_mw(spec: FeederSpec, distance_km: float, k: float,
                    prefault_pu: float = 1.0) -> float:
    """Largest inverter nameplate that passes screen 2.2.1.4 at this point."""
    return FAULT_SCREEN_FRACTION * fault_mva(spec, distance_km, prefault_pu) / k


def eligibility_mw(spec: FeederSpec, distance_km: float, mainline: bool = True) -> float:
    """Section 2.1 size limit for a certified inverter-based facility."""
    for lo, hi, anywhere, near in ELIGIBILITY_TABLE:
        if lo <= spec.vn_kv < hi:
            close = mainline and distance_km <= MAINLINE_MILES * KM_PER_MILE
            return near if close else anywhere
    return 0.0


def fast_track_set_mw(spec: FeederSpec, distance_km: float, k: float) -> float:
    """What Fast Track admits for one project here: the tightest of the
    eligibility limit, the 15% screen and the fault-current screen."""
    return min(fast_track_limit(spec), eligibility_mw(spec, distance_km),
               fault_screen_mw(spec, distance_km, k))


def tail_section_share(spec: FeederSpec, cut: float) -> float:
    """Peak-load share of the line section beyond a sectionalizer at `cut`.

    Read per line section, screen 2.2.1.2 compares a project in the tail with
    the tail's own peak. Returns 1.0 when the cut leaves no load bus downstream
    (an empty section reverts to the feeder-level reading).
    """
    load = spec.load_profile()
    a = int(round(cut * len(load)))
    if a <= 0 or a >= len(load):
        return 1.0
    return float(load[a:].sum() / load.sum())


def evaluate_siting(spec: FeederSpec, placements=("tail_quarter", "end"),
                    tol_mw: float = 0.01) -> dict:
    """Hosting capacity under each placement and every allowance for an end
    project. Uniform hosting capacity is not recomputed here: the caller has
    it from claim 1's results, and a test checks the two agree."""
    out: dict = {"stiffness_ratio": spec.stiffness_ratio}
    for p in placements:
        r = hosting_capacity(spec, der_buses=der_buses(spec, p), tol_mw=tol_mw)
        out[f"hc_{p}_mw"] = r.hosting_mw
        out[f"binding_{p}"] = r.binding
    d = spec.length_km
    out["fast_track_mw"] = fast_track_limit(spec)
    out["eligibility_end_mw"] = eligibility_mw(spec, d)
    out["fault_mva_end"] = fault_mva(spec, d)
    for k in FAULT_MULTIPLES:
        out[f"fault_screen_end_k{k:g}_mw"] = fault_screen_mw(spec, d, k)
        out[f"ft_set_end_k{k:g}_mw"] = fast_track_set_mw(spec, d, k)
    for cut in (0.5, 2 / 3):
        out[f"tail_share_{cut:.2f}"] = tail_section_share(spec, cut)
    return out


def fault_to_screen_ratio(spec: FeederSpec, k: float) -> float:
    """How many times the 15% allowance the fault screen allows at the end.

    Equals (0.10 / (0.15 k)) * S_fault,end / peak. Above 1 the fault screen
    cannot bind before the 15% screen does.
    """
    return fault_screen_mw(spec, spec.length_km, k) / fast_track_limit(spec)


def siting_stats(df) -> dict:
    """Score a siting_sweep.csv frame. Fixed before the data existed
    (docs/PREREGISTRATION-SITING.md); every quoted number comes from here."""
    out: dict = {"n": int(len(df))}
    ft = df.fast_track_mw
    end = df.hc_end_mw / ft
    tail = df.hc_tail_quarter_mw / ft
    out["end_ratio_min"] = float(end.min())
    out["end_ratio_median"] = float(end.median())
    out["end_permissive"] = int((end < 1).sum())
    out["tail_ratio_min"] = float(tail.min())
    out["tail_ratio_median"] = float(tail.median())
    out["tail_permissive"] = int((tail < 1).sum())
    volt = df[df.binding_uniform == "voltage"]
    out["n_voltage"] = int(len(volt))
    shrink = volt.hc_end_mw / volt.hc_uniform_mw
    out["end_over_uniform_median"] = float(shrink.median())
    out["end_over_uniform_min"] = float(shrink.min())
    out["end_over_uniform_max"] = float(shrink.max())
    out["tail_over_uniform_median"] = float((volt.hc_tail_quarter_mw / volt.hc_uniform_mw).median())
    out["binding_end_voltage"] = int((df.binding_end == "voltage").sum())
    for k in FAULT_MULTIPLES:
        fs = df[f"fault_screen_end_k{k:g}_mw"] / ft
        out[f"fault_over_15_min_k{k:g}"] = float(fs.min())
        out[f"fault_binds_k{k:g}"] = int((fs < 1).sum())
        out[f"set_permissive_k{k:g}"] = int((df.hc_end_mw / df[f"ft_set_end_k{k:g}_mw"] < 1).sum())
    out["eligibility_binds"] = int((df.eligibility_end_mw < ft).sum())
    for cut in (0.5, 2 / 3):
        sec = df.hc_end_mw / (ft * df[f"tail_share_{cut:.2f}"])
        out[f"section_permissive_{cut:.2f}"] = int((sec < 1).sum())
        out[f"section_ratio_min_{cut:.2f}"] = float(sec.min())
    return out


__all__ = [
    "FAST_TRACK_FRACTION",
    "FAULT_MULTIPLES",
    "PLACEMENTS",
    "bus_distance_km",
    "der_buses",
    "eligibility_mw",
    "evaluate_siting",
    "fast_track_set_mw",
    "fault_mva",
    "fault_screen_mw",
    "fault_to_screen_ratio",
    "siting_stats",
    "tail_section_share",
]


if __name__ == "__main__":  # pragma: no cover - documentation aid
    s = FeederSpec()
    print({k: (round(v, 4) if isinstance(v, float) else v)
           for k, v in evaluate_siting(s).items()})
    print("uniform", hosting_capacity(s).hosting_mw, np.nan)
