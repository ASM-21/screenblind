"""Volt-var control, and the uplift it buys.

Track 2 reported that volt-var gives a 2.41x hosting-capacity uplift on its
voltage-limited suburban feeder and 0.99x on its thermally-limited urban one,
from one feeder each. The mechanism is not in doubt: absorbing reactive power
where voltage is high opposes voltage rise, so it should help when voltage
binds and do nothing when thermal binds. What one feeder per category cannot
establish is the *distribution* of uplift, or whether the split is as clean as
two data points suggest.

Implementation
--------------
IEEE 1547-2018 Category B volt-var, a piecewise-linear Q(V) characteristic:

    V <= V1        Q = +q_max      (inject vars, support low voltage)
    V1 < V < V2    linear ramp
    V2 <= V <= V3  Q = 0           (deadband)
    V3 < V < V4    linear ramp
    V >= V4        Q = -q_max      (absorb vars, oppose high voltage)

Q depends on V and V depends on Q, so this is solved by damped fixed-point
iteration rather than in one pass. Non-convergence is reported, never silently
treated as a solved case: a volt-var loop that fails to settle would otherwise
look like a feeder with no voltage problem.

The reactive capability is bounded by the inverter's apparent-power rating.
An inverter at full real output has less reactive headroom than one that is
oversized, which is why `s_rating_factor` is explicit here rather than assumed.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandapower as pp

from .feeder import (
    DEFAULT_THERMAL_LIMIT,
    DEFAULT_VM_LIMIT,
    FeederSpec,
    build_feeder,
    run,
)
from .hosting import HostingResult, fast_track_limit, reverse_power_limit


@dataclass(frozen=True)
class VoltVar:
    """IEEE 1547-2018 Category B default volt-var settings."""

    v1: float = 0.92
    v2: float = 0.98
    v3: float = 1.02
    v4: float = 1.08
    q_max_frac: float = 0.44  # of inverter apparent-power rating
    # Inverter apparent-power rating divided by DER nameplate real power.
    #
    # This default is NOT arbitrary. Delivering IEEE 1547's 44% reactive
    # requirement at full real output requires S/P >= 1/sqrt(1 - 0.44^2) =
    # 1.1136, because the apparent-power circle caps Q at sqrt(S^2 - P^2).
    # At S = P that cap is exactly ZERO and volt-var does literally nothing,
    # which is easy to miss and turns any reported uplift into an artifact of
    # an unstated oversizing assumption.
    s_rating_factor: float = 1.1136

    @staticmethod
    def min_oversizing_for(q_frac: float = 0.44) -> float:
        """Smallest S/P that can deliver `q_frac` of S at full real output."""
        return 1.0 / np.sqrt(1.0 - q_frac**2)

    def q_fraction(self, vm_pu: np.ndarray) -> np.ndarray:
        """Signed Q as a fraction of q_max. Positive injects, negative absorbs."""
        v = np.asarray(vm_pu, dtype=float)
        q = np.zeros_like(v)

        low = v <= self.v1
        q[low] = 1.0
        ramp_lo = (v > self.v1) & (v < self.v2)
        q[ramp_lo] = (self.v2 - v[ramp_lo]) / (self.v2 - self.v1)
        ramp_hi = (v > self.v3) & (v < self.v4)
        q[ramp_hi] = -(v[ramp_hi] - self.v3) / (self.v4 - self.v3)
        high = v >= self.v4
        q[high] = -1.0
        return q

    def q_limit_mvar(self, p_mw: float) -> float:
        """Reactive capability of an inverter carrying `p_mw` of real power."""
        s_rating = p_mw * self.s_rating_factor
        # Cannot exceed the nameplate reactive allowance, nor the apparent-power
        # circle: Q <= sqrt(S^2 - P^2) when the inverter is not oversized.
        circle = np.sqrt(max(s_rating**2 - p_mw**2, 0.0))
        return min(self.q_max_frac * s_rating, circle) if circle > 0 else 0.0


def solve_with_voltvar(
    spec: FeederSpec,
    der_mw: float,
    vv: VoltVar,
    load_scale: float,
    max_iter: int = 60,
    damping: float = 0.6,
    tol: float = 1e-4,
):
    """Fixed-point solve of the coupled volt-var / power-flow problem.

    Returns (net, converged). `converged` is False if the loop never settles,
    which callers must treat as a failed evaluation rather than a pass.
    """
    net, buses = build_feeder(spec, load_scale=load_scale)
    targets = list(range(1, spec.n_buses))
    share = der_mw / len(targets)
    q_cap = vv.q_limit_mvar(share)

    sgen_idx = [
        pp.create_sgen(net, buses[i], p_mw=share, q_mvar=0.0) for i in targets
    ]
    if q_cap <= 0.0:
        return (net, run(net))

    q_prev = np.zeros(len(targets))
    for _ in range(max_iter):
        if not run(net):
            return net, False
        vm = net.res_bus.vm_pu.to_numpy()[targets]
        q_target = vv.q_fraction(vm) * q_cap
        q_new = q_prev + damping * (q_target - q_prev)
        net.sgen.loc[sgen_idx, "q_mvar"] = q_new
        if np.max(np.abs(q_new - q_prev)) < tol:
            return net, run(net)
        q_prev = q_new

    return net, False  # never settled; do not pretend otherwise


def _feasible(
    spec: FeederSpec,
    der_mw: float,
    vv: VoltVar | None,
    load_scale: float,
    vm_limit: float,
    thermal_limit: float,
) -> tuple[bool, str]:
    if vv is None:
        from .hosting import _evaluate

        return _evaluate(spec, der_mw, load_scale, None, vm_limit, thermal_limit)

    net, ok = solve_with_voltvar(spec, der_mw, vv, load_scale)
    if not ok:
        return False, "nonconvergence"
    if net.res_bus.vm_pu.max() > vm_limit:
        return False, "voltage"
    if net.res_line.loading_percent.max() > thermal_limit:
        return False, "thermal"
    return True, "none"


def hosting_capacity_vv(
    spec: FeederSpec,
    vv: VoltVar | None = None,
    vm_limit: float = DEFAULT_VM_LIMIT,
    thermal_limit: float = DEFAULT_THERMAL_LIMIT,
    load_scale: float | None = None,
    tol_mw: float = 0.02,
) -> HostingResult:
    """Hosting capacity with volt-var enabled (or disabled when `vv` is None)."""
    if load_scale is None:
        load_scale = spec.min_daytime_load_frac
    hi = max(20.0 * spec.peak_load_mw, 5.0)

    from .hosting import first_violation

    def ok(p):
        return _feasible(spec, p, vv, load_scale, vm_limit, thermal_limit)

    ok_hi, binding_hi = ok(hi)
    if ok_hi:
        lo, top, binding = first_violation(ok, hi, hi, "none", tol_mw)
        return HostingResult(spec.summary(), lo, binding,
                             fast_track_limit(spec), reverse_power_limit(spec))

    lo, binding = 0.0, binding_hi
    while hi - lo > tol_mw:
        mid = 0.5 * (lo + hi)
        good, why = ok(mid)
        if good:
            lo = mid
        else:
            hi, binding = mid, why
    lo, hi, binding = first_violation(ok, lo, hi, binding, tol_mw)

    return HostingResult(
        spec.summary(), lo, binding, fast_track_limit(spec), reverse_power_limit(spec)
    )


def uplift(spec: FeederSpec, vv: VoltVar | None = None) -> dict:
    """Hosting capacity with and without volt-var, and the ratio between them."""
    vv = vv or VoltVar()
    base = hosting_capacity_vv(spec, vv=None)
    with_vv = hosting_capacity_vv(spec, vv=vv)
    row = spec.summary()
    row.update(
        hosting_base_mw=base.hosting_mw,
        hosting_vv_mw=with_vv.hosting_mw,
        binding_base=base.binding,
        binding_vv=with_vv.binding,
        uplift=(with_vv.hosting_mw / base.hosting_mw)
        if base.hosting_mw > 0
        else float("nan"),
        switched_binding=base.binding != with_vv.binding,
    )
    return row
