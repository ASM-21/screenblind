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
    """Bisect for the largest feasible DER injection.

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

    ok_hi, binding_hi = _evaluate(
        spec, hi, load_scale, der_buses, vm_limit, thermal_limit
    )
    if ok_hi:
        return HostingResult(spec.summary(), hi, "none",
                             fast_track_limit(spec), reverse_power_limit(spec))

    lo, binding = 0.0, binding_hi
    while hi - lo > tol_mw:
        mid = 0.5 * (lo + hi)
        ok, why = _evaluate(spec, mid, load_scale, der_buses, vm_limit, thermal_limit)
        if ok:
            lo = mid
        else:
            hi, binding = mid, why

    return HostingResult(
        spec.summary(), lo, binding, fast_track_limit(spec), reverse_power_limit(spec)
    )


def evaluate_spec(spec: FeederSpec, **kwargs) -> dict:
    return hosting_capacity(spec, **kwargs).as_dict()
