"""Parameterized radial distribution feeders.

Track 2 built three hand-picked archetypes (rural, suburban, urban) and read a
monotonic trend off them: the Fast Track 15% screen gets more conservative as
the feeder gets stiffer. Three points cannot falsify a trend. This module
replaces the archetypes with a continuous parameter space so the trend can be
tested against a population instead of asserted from a line through three dots.

Stiffness is made explicit rather than bundled into a label. A feeder's
electrical stiffness at a bus is dominated by the Thevenin impedance seen from
that bus, which here has two independent contributions:

- **source strength**, the substation short-circuit MVA, and
- **line impedance to the bus**, which is length x per-km impedance.

The archetype labels conflated these. "Urban" meant simultaneously a strong
source, short lines, and heavy load. Separating them is the point: it lets the
sweep ask which one actually drives the screen gap, and it exposes parameter
combinations no archetype covers (a weak source with short lines, say, or a
strong source feeding a long rural run).
"""

from __future__ import annotations

import copy
import functools
from dataclasses import dataclass, field

import numpy as np
import pandapower as pp

# ANSI C84.1 Range A service voltage limits, per unit.
V_MIN_PU = 0.95
V_MAX_PU = 1.05

# IEEE 1547 / Rule 21 style default: DER must not push steady-state voltage
# above this at any bus.
DEFAULT_VM_LIMIT = V_MAX_PU
DEFAULT_THERMAL_LIMIT = 100.0  # percent of line ampacity


@dataclass(frozen=True)
class FeederSpec:
    """A radial feeder described by continuous parameters, not a label."""

    n_buses: int = 12
    length_km: float = 8.0  # total trunk length
    vn_kv: float = 12.47
    sc_mva: float = 200.0  # substation short-circuit strength
    rx_ratio: float = 0.35  # source R/X
    # 336-477 ACSR mains. Laterals are higher but do not set feeder-end voltage.
    r_ohm_per_km: float = 0.19
    x_ohm_per_km: float = 0.38
    max_i_ka: float = 0.40  # conductor ampacity
    peak_load_mw: float = 6.0  # total feeder peak
    load_pf: float = 0.95
    min_daytime_load_frac: float = 0.35  # of peak, used for reverse-power checks
    taper: float = 0.0  # 0 = uniform load, 1 = strongly head-weighted
    ltc_setpoint_pu: float = 1.025  # substation regulator setpoint
    # If True, the source impedance implied by sc_mva is modeled as an explicit
    # branch ahead of the substation bus, so a weak source actually moves
    # feeder voltage. If False, the substation bus is an ideal regulated bus
    # and source strength has no effect on the power flow at all.
    #
    # This is not a cosmetic switch. pandapower's ext_grid is a slack bus at
    # fixed vm_pu, and `s_sc_max_mva` is consumed only by short-circuit
    # calculations, never by runpp. A model that sets sc_mva and expects it to
    # influence hosting capacity is silently varying nothing.
    explicit_source_impedance: bool = False

    def __post_init__(self):
        if self.n_buses < 2:
            raise ValueError("feeder needs at least two buses")
        if self.peak_load_mw <= 0 or self.sc_mva <= 0:
            raise ValueError("peak load and short-circuit MVA must be positive")

    def load_profile(self) -> np.ndarray:
        """Per-bus peak load in MW across the n_buses - 1 load buses."""
        n = self.n_buses - 1
        if n <= 0:
            raise ValueError("feeder needs at least one load bus")
        weights = np.exp(-self.taper * np.arange(n) / max(n - 1, 1))
        return self.peak_load_mw * weights / weights.sum()

    @property
    def source_impedance_ohm(self) -> float:
        """Thevenin magnitude at the substation bus."""
        return self.vn_kv**2 / self.sc_mva

    @property
    def line_impedance_ohm(self) -> float:
        """Magnitude of the full-trunk series impedance."""
        z_per_km = np.hypot(self.r_ohm_per_km, self.x_ohm_per_km)
        return z_per_km * self.length_km

    @property
    def end_impedance_ohm(self) -> float:
        """Total Thevenin magnitude seen at the feeder end. The stiffness metric.

        Smaller is stiffer. This is the quantity the archetype labels were
        standing in for, and separating it from load lets the sweep test
        whether stiffness, or something else, drives the screen gap.
        """
        return self.source_impedance_ohm + self.line_impedance_ohm

    @property
    def stiffness_ratio(self) -> float:
        """Feeder-end short-circuit MVA divided by peak load. Dimensionless."""
        return (self.vn_kv**2 / self.end_impedance_ohm) / self.peak_load_mw

    def summary(self) -> dict:
        return {
            "n_buses": self.n_buses,
            "length_km": self.length_km,
            "sc_mva": self.sc_mva,
            "peak_load_mw": self.peak_load_mw,
            "source_z_ohm": self.source_impedance_ohm,
            "line_z_ohm": self.line_impedance_ohm,
            "end_z_ohm": self.end_impedance_ohm,
            "stiffness_ratio": self.stiffness_ratio,
        }


def build_feeder(spec: FeederSpec, load_scale: float = 1.0):
    """Construct a pandapower radial feeder from a spec.

    Memoized: building a network costs about ten times copying one, and
    hosting-capacity searches build the same feeder dozens of times. Each call
    returns a deep copy of a network that is never itself solved or mutated, so
    callers may modify what they get freely, exactly as before.
    """
    net, buses = _build_feeder_cached(spec, float(load_scale))
    return copy.deepcopy(net), list(buses)


@functools.lru_cache(maxsize=256)
def _build_feeder_cached(spec: FeederSpec, load_scale: float):
    return _build_feeder_uncached(spec, load_scale)


def _build_feeder_uncached(spec: FeederSpec, load_scale: float = 1.0):
    """Construct a pandapower radial feeder from a spec.

    `load_scale` scales every load, so the same topology can be evaluated at
    peak (1.0) or at minimum daytime load, which is the binding condition for
    reverse power flow.
    """
    net = pp.create_empty_network()
    buses = [
        pp.create_bus(net, vn_kv=spec.vn_kv, name=f"b{i}") for i in range(spec.n_buses)
    ]

    if spec.explicit_source_impedance:
        src = pp.create_bus(net, vn_kv=spec.vn_kv, name="source")
        pp.create_ext_grid(net, src, vm_pu=spec.ltc_setpoint_pu)
        z = spec.source_impedance_ohm
        x = z / np.hypot(spec.rx_ratio, 1.0)
        pp.create_line_from_parameters(
            net,
            src,
            buses[0],
            length_km=1.0,
            r_ohm_per_km=x * spec.rx_ratio,
            x_ohm_per_km=x,
            c_nf_per_km=0.0,
            max_i_ka=10.0,
        )
    else:
        pp.create_ext_grid(
            net,
            buses[0],
            vm_pu=spec.ltc_setpoint_pu,
            s_sc_max_mva=spec.sc_mva,
            rx_max=spec.rx_ratio,
        )

    seg_km = spec.length_km / (spec.n_buses - 1)
    for i in range(spec.n_buses - 1):
        pp.create_line_from_parameters(
            net,
            buses[i],
            buses[i + 1],
            length_km=seg_km,
            r_ohm_per_km=spec.r_ohm_per_km,
            x_ohm_per_km=spec.x_ohm_per_km,
            c_nf_per_km=0.0,
            max_i_ka=spec.max_i_ka,
        )

    tan_phi = np.tan(np.arccos(spec.load_pf))
    for i, p_mw in enumerate(spec.load_profile(), start=1):
        p = p_mw * load_scale
        pp.create_load(net, buses[i], p_mw=p, q_mvar=p * tan_phi)

    return net, buses


def run(net) -> bool:
    """Solve power flow. Returns False if it does not converge."""
    try:
        pp.runpp(net, numba=False)
        return bool(net.converged)
    except Exception:
        return False


def baseline_feasible(
    spec: FeederSpec,
    vm_min: float = V_MIN_PU,
    thermal_limit: float = DEFAULT_THERMAL_LIMIT,
) -> tuple[bool, str]:
    """Is the feeder within limits at peak load with no DER?

    The sweep must only score feeders that are physically sensible to begin
    with. A spec that already violates ANSI Range A at peak is not a
    conservative test case, it is an invalid one, and letting such specs into
    the sample would put meaningless hosting-capacity numbers in the results.
    """
    net, _ = build_feeder(spec, load_scale=1.0)
    if not run(net):
        return False, "power flow did not converge at peak load"
    if net.res_bus.vm_pu.min() < vm_min:
        return False, f"undervoltage at peak: {net.res_bus.vm_pu.min():.4f} pu"
    if net.res_line.loading_percent.max() > thermal_limit:
        return False, f"overload at peak: {net.res_line.loading_percent.max():.1f}%"
    return True, "ok"
