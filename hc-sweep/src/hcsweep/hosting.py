"""Hosting capacity: what the physics allows, versus what the screen allows.

Two quantities, deliberately kept separate:

- `hosting_capacity` solves for the largest DER injection the feeder can take
  before a voltage or thermal limit binds. This is the physical answer.
- `fast_track_limit` is the 15%-of-peak-load screen from the FERC Small
  Generator Interconnection Procedures, as adopted in most state Fast Track
  processes. This is the administrative answer.

The ratio between them is the screen's conservatism, and it is the quantity
track 2 reported for three archetypes. Here it is computed for arbitrary specs
so the trend can be tested rather than asserted.

**Reverse power flow is reported but excluded from the headline number**, the
same call track 2 made and for the same reason: on a radial feeder the
substation reverse-power criterion collapses hosting capacity to the minimum
daytime load, which is a property of the load profile rather than of the
feeder's electrical capability, and bundling it hides the voltage and thermal
behaviour the screen is actually being compared against.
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

# Fast Track screen: DER nameplate must not exceed this fraction of the
# feeder's annual peak load.
FAST_TRACK_FRACTION = 0.15


@dataclass
class HostingResult:
    spec_summary: dict
    hosting_mw: float
    binding: str  # "voltage", "thermal", or "none"
    fast_track_mw: float
    reverse_power_mw: float

    @property
    def ratio(self) -> float:
        """How many times more DER the physics allows than the screen does."""
        if self.fast_track_mw <= 0:
            return float("nan")
        return self.hosting_mw / self.fast_track_mw

    def as_dict(self) -> dict:
        d = dict(self.spec_summary)
        d.update(
            hosting_mw=self.hosting_mw,
            binding=self.binding,
            fast_track_mw=self.fast_track_mw,
            reverse_power_mw=self.reverse_power_mw,
            ratio=self.ratio,
        )
        return d


# Bisection finds *a* boundary between a feasible and an infeasible size. When
# voltage is not monotonic in size (a high-X/R line under concentrated
# injection, or a switching device), that boundary can sit above an earlier
# violation, and bisection then reports a size the feeder cannot pass through
# on its way up. A real project passes through every output from zero to
# nameplate in a day, so hosting capacity is the first violation. Every search
# in this package therefore scans the path below its bisected answer and, if a
# smaller size fails, bisects inside the first failing step instead.
# tools/audit_bisection.py found the case this exists for.
PATH_SCAN_STEPS = 24


def first_violation(ok, lo: float, hi: float, binding: str, tol: float,
                    steps: int = PATH_SCAN_STEPS) -> tuple[float, float, str]:
    """Move a bisected answer down to the first violation on the path to it.

    `ok(p)` returns (feasible, reason). `lo` is the bisected answer, known
    feasible; sizes in (0, lo) are scanned on an even grid. Returns the
    (lo, hi, binding) of the first violation found, or the inputs unchanged.
    """
    if not lo > 0:
        return lo, hi, binding
    prev = 0.0
    for p in np.linspace(lo / steps, lo, steps)[:-1]:
        good, why = ok(float(p))
        if not good:
            a, b, bind = prev, float(p), why
            while b - a > tol:
                mid = 0.5 * (a + b)
                g, w = ok(mid)
                if g:
                    a = mid
                else:
                    b, bind = mid, w
            return a, b, bind
        prev = float(p)
    return lo, hi, binding


def fast_track_limit(spec: FeederSpec) -> float:
    return FAST_TRACK_FRACTION * spec.peak_load_mw


def reverse_power_limit(spec: FeederSpec) -> float:
    """Aggregate DER at which the substation sees net export."""
    return spec.min_daytime_load_frac * spec.peak_load_mw


def _evaluate(
    spec: FeederSpec,
    der_mw: float,
    load_scale: float,
    der_buses: list[int] | None,
    vm_limit: float,
    thermal_limit: float,
) -> tuple[bool, str]:
    """Place `der_mw` and report whether any limit is violated."""
    net, buses = build_feeder(spec, load_scale=load_scale)
    targets = der_buses if der_buses is not None else list(range(1, spec.n_buses))
    share = der_mw / len(targets)
    for i in targets:
        pp.create_sgen(net, buses[i], p_mw=share, q_mvar=0.0)

    if not run(net):
        return False, "nonconvergence"
    if net.res_bus.vm_pu.max() > vm_limit:
        return False, "voltage"
    if net.res_line.loading_percent.max() > thermal_limit:
        return False, "thermal"
    return True, "none"


def hosting_capacity(
    spec: FeederSpec,
    der_buses: list[int] | None = None,
    vm_limit: float = DEFAULT_VM_LIMIT,
    thermal_limit: float = DEFAULT_THERMAL_LIMIT,
    load_scale: float | None = None,
    tol_mw: float = 0.01,
    max_mw: float | None = None,
) -> HostingResult:
    """The largest DER injection reachable without a violation: bisection,
    then a scan of the path below it for an earlier one (`first_violation`).

    Evaluated at minimum daytime load by default, which is the binding
    condition for overvoltage: DER output peaks when load is lowest.
    """
    if load_scale is None:
        load_scale = spec.min_daytime_load_frac
    hi = max_mw if max_mw is not None else max(20.0 * spec.peak_load_mw, 5.0)

    ok_lo, _ = _evaluate(spec, 0.0, load_scale, der_buses, vm_limit, thermal_limit)
    if not ok_lo:
        return HostingResult(spec.summary(), 0.0, "infeasible-at-zero",
                             fast_track_limit(spec), reverse_power_limit(spec))

    def ok(p):
        return _evaluate(spec, p, load_scale, der_buses, vm_limit, thermal_limit)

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


def evaluate_spec(spec: FeederSpec, **kwargs) -> dict:
    return hosting_capacity(spec, **kwargs).as_dict()
