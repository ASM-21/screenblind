"""Light-load voltage headroom at a point of interconnection, and the closed
form it implies for one project's hosting capacity.

SYNTHETIC. Operates on the same synthetic FeederSpec population as the rest of
the package; no utility model or data is used.

EXPLORATORY, NOT PRE-REGISTERED. Claim 8's predictions (P4-P8) were fixed in
docs/PREREGISTRATION-SITING.md before the end-siting data existed. This module
was written after that data existed, to explain the one counterexample the
directed search found. Its results are reported as exploratory and are not
used to score any registered prediction.

The physics is textbook. Injecting real power P (MW) at unity power factor at
a point whose series resistance back to the regulated bus is R (ohm) raises
voltage there by about

    dV_pu = P R / V_kV^2

where V_kV is the nominal line-to-line voltage. A project of nameplate P is
therefore voltage-feasible at that point while P R / V^2 stays under the
headroom the point has at light load with no generation:

    HC_estimate = headroom_pu * V_kV^2 / R

Two quantities follow that a screen could check without a power flow:

- `screen_rise_pu`: the rise a project at the full 15% allowance causes at the
  point of interconnection, 0.15 * P_peak * R / V^2.
- `poi_headroom_pu`: 1.05 pu minus the voltage at that point at minimum
  daytime load with no generation.

The 15% screen is permissive for that project exactly when the first exceeds
the second. Claim 6 measured headroom feeder-wide (the highest bus voltage on
the feeder); this is headroom at one bus, the one the project connects to.
"""

from __future__ import annotations

import math

from .feeder import V_MAX_PU, FeederSpec, build_feeder, run
from .hosting import FAST_TRACK_FRACTION


def poi_headroom_pu(spec: FeederSpec, bus: int | None = None) -> float:
    """1.05 pu minus the voltage at `bus` (default: the feeder end) at minimum
    daytime load with no generation connected."""
    net, buses = build_feeder(spec, load_scale=spec.min_daytime_load_frac)
    if not run(net):
        return float("nan")
    b = buses[spec.n_buses - 1 if bus is None else bus]
    return V_MAX_PU - float(net.res_bus.vm_pu.at[b])


def poi_resistance_ohm(spec: FeederSpec, bus: int | None = None) -> float:
    """Series resistance from the regulated (slack) bus to `bus`.

    With `explicit_source_impedance` the slack sits behind the source branch,
    so the source resistance is in the path; otherwise it is not.
    """
    b = spec.n_buses - 1 if bus is None else bus
    r = spec.r_ohm_per_km * b * spec.length_km / (spec.n_buses - 1)
    if spec.explicit_source_impedance:
        x = spec.source_impedance_ohm / math.hypot(spec.rx_ratio, 1.0)
        r += spec.rx_ratio * x
    return r


def screen_rise_pu(spec: FeederSpec, bus: int | None = None) -> float:
    """Voltage rise at `bus` from one project at the full 15% allowance."""
    return FAST_TRACK_FRACTION * spec.peak_load_mw * poi_resistance_ohm(spec, bus) / spec.vn_kv**2


def hosting_estimate_mw(spec: FeederSpec, bus: int | None = None,
                        headroom: float | None = None) -> float:
    """Closed-form voltage-limited hosting capacity for one project at `bus`."""
    h = poi_headroom_pu(spec, bus) if headroom is None else headroom
    return h * spec.vn_kv**2 / poi_resistance_ohm(spec, bus)


def _source_rx(spec: FeederSpec) -> tuple[float, float]:
    if not spec.explicit_source_impedance:
        return 0.0, 0.0
    x = spec.source_impedance_ohm / math.hypot(spec.rx_ratio, 1.0)
    return spec.rx_ratio * x, x


def headroom_analytic_pu(spec: FeederSpec) -> float:
    """`poi_headroom_pu` at the feeder end, without a power flow.

    Headroom at the end is the substation's own margin below 1.05 pu plus the
    light-load voltage drop to the end. Each load's drop at the end is its
    P R + Q X through the impedance it shares with the path to the end, which
    on a radial trunk is all of its own path:

        headroom = (1.05 - V_set) + m sum_i (P_i (R_s + r x_i) + Q_i (X_s + x x_i)) / V^2

    with m the minimum-daytime-load fraction and x_i the distance to load i.
    """
    rs, xs = _source_rx(spec)
    load = spec.load_profile() * spec.min_daytime_load_frac
    tan_phi = math.tan(math.acos(spec.load_pf))
    n = spec.n_buses - 1
    dist = [(i + 1) * spec.length_km / n for i in range(n)]
    drop = sum(p * ((rs + spec.r_ohm_per_km * d) + tan_phi * (xs + spec.x_ohm_per_km * d))
               for p, d in zip(load, dist))
    return (V_MAX_PU - spec.ltc_setpoint_pu) + drop / spec.vn_kv**2


def end_ratio_analytic(spec: FeederSpec) -> float:
    """End-sited hosting capacity over the 15% allowance, without a power flow.

    With no source impedance and the substation at 1.05 pu, R cancels:

        ratio = (m / 0.15) * c * (1 + tan(phi) X/R)

    where c is the load-weighted position of the load along the trunk (0 at
    the substation, 1 at the end). Length and conductor size drop out; only
    minimum load, where the load sits and the line's X/R remain.
    """
    est = headroom_analytic_pu(spec) * spec.vn_kv**2 / poi_resistance_ohm(spec)
    return est / (FAST_TRACK_FRACTION * spec.peak_load_mw)


def load_center(spec: FeederSpec) -> float:
    """Load-weighted position along the trunk, 0 at the substation, 1 at the end."""
    w = spec.load_profile() / spec.peak_load_mw
    n = spec.n_buses - 1
    return float(sum(wi * (i + 1) / n for i, wi in enumerate(w)))


__all__ = ["end_ratio_analytic", "headroom_analytic_pu", "hosting_estimate_mw", "load_center",
           "poi_headroom_pu", "poi_resistance_ohm", "screen_rise_pu"]
