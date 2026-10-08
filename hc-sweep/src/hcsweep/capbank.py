"""Shunt capacitor banks, and whether one can break the screen audit.

Modeled, not measured: synthetic feeders and a stylized bank. See the scope
conditions in FINDINGS.md.

Capacitors raise voltage. A bank sized to support voltage at peak load is the
other common voltage-control device on a distribution feeder after the
mid-line regulator, and it is the one with an obvious path to a
counterexample: at midday the load is light, solar is pushing voltage up, and
a bank that is still switched in pushes it up further. If anything in this
repository's device set can make the 15% screen permissive, it is this.

Two control modes:

- **fixed**: always in service. Also stands in for a **time-clocked** bank,
  which is the common older configuration: it switches in for the daytime
  peak window and is therefore in service throughout the solar window.
- **voltage**: switches out when its local voltage exceeds ``v_off``, the
  usual modern control. It should rarely hurt, and the sweep checks that.

The validity gate matters as much as the device, the same lesson the regulator
lock point taught. A fixed bank that overvolts the feeder at minimum daytime
load *with no solar connected* is not a hosting-capacity result. It is a
misapplied capacitor that a utility would already have removed, resized, or
put on voltage control, and its hosting capacity of zero would be an artifact.
Those configurations are counted and reported separately and are never scored
as counterexamples.

Sign convention, verified against the solver: in pandapower a shunt with
negative ``q_mvar`` injects reactive power (a capacitor). On a 12 km test
feeder at 35% load, -1.0 Mvar raised bus 8 from 0.9995 to 1.0215 pu and +1.0
Mvar lowered it to 0.9783 pu.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandapower as pp

from .feeder import V_MAX_PU, V_MIN_PU, FeederSpec, build_feeder, run


@dataclass(frozen=True)
class CapBank:
    """A single shunt capacitor bank on the trunk."""

    # Two-thirds rule: for uniformly distributed load, a single bank placed
    # two-thirds of the way down the feeder minimises losses.
    position: float = 2.0 / 3.0
    # Bank size as a fraction of the feeder's peak reactive load.
    kvar_frac: float = 0.6
    mode: str = "fixed"  # or "voltage"
    v_off: float = 1.04  # voltage control: switch out above this

    def bus_index(self, n_buses: int) -> int:
        i = int(round(self.position * (n_buses - 1)))
        return int(np.clip(i, 1, n_buses - 1))

    def mvar(self, spec: FeederSpec) -> float:
        """Bank rating in Mvar, sized against peak reactive load."""
        tan_phi = np.tan(np.arccos(spec.load_pf))
        return self.kvar_frac * spec.peak_load_mw * tan_phi


def _build(spec: FeederSpec, bank: CapBank, load_scale: float):
    net, buses = build_feeder(spec, load_scale=load_scale)
    bus = buses[bank.bus_index(spec.n_buses)]
    shunt = pp.create_shunt(net, bus, q_mvar=-bank.mvar(spec), p_mw=0.0)
    return net, buses, bus, shunt


def _solve(net, bus, shunt, bank: CapBank) -> bool:
    """Solve, applying voltage control if the bank has it."""
    if not run(net):
        return False
    if bank.mode == "voltage" and net.res_bus.vm_pu.loc[bus] > bank.v_off:
        net.shunt.loc[shunt, "in_service"] = False
        return run(net)
    return True


def baseline_feasible_with_capbank(
    spec: FeederSpec, bank: CapBank, vm_min: float = V_MIN_PU,
    thermal_limit: float = 100.0,
) -> tuple[bool, str]:
    """Peak-load feasibility with the bank in service."""
    net, _, bus, shunt = _build(spec, bank, load_scale=1.0)
    if not _solve(net, bus, shunt, bank):
        return False, "power flow did not converge at peak load"
    if net.res_bus.vm_pu.min() < vm_min:
        return False, f"undervoltage at peak: {net.res_bus.vm_pu.min():.4f} pu"
    if net.res_line.loading_percent.max() > thermal_limit:
        return False, f"overload at peak: {net.res_line.loading_percent.max():.1f}%"
    return True, "ok"


def light_load_overvoltage_without_der(
    spec: FeederSpec, bank: CapBank, vm_max: float = V_MAX_PU
) -> bool:
    """Does the bank alone overvolt the feeder at minimum daytime load?

    True marks a misapplied bank. Such configurations are reported, never
    scored as counterexamples: their hosting capacity is zero before any solar
    is connected, which says nothing about solar.
    """
    net, _, bus, shunt = _build(spec, bank, load_scale=spec.min_daytime_load_frac)
    if not _solve(net, bus, shunt, bank):
        return True
    return bool(net.res_bus.vm_pu.max() > vm_max)


def evaluate_with_capbank(
    spec: FeederSpec, bank: CapBank, der_mw: float, load_scale: float,
    vm_limit: float = V_MAX_PU, thermal_limit: float = 100.0,
) -> tuple[bool, str]:
    net, buses, bus, shunt = _build(spec, bank, load_scale)
    share = der_mw / (spec.n_buses - 1)
    for i in range(1, spec.n_buses):
        pp.create_sgen(net, buses[i], p_mw=share, q_mvar=0.0)
    if not _solve(net, bus, shunt, bank):
        return False, "nonconvergence"
    if net.res_bus.vm_pu.max() > vm_limit:
        return False, "voltage"
    if net.res_line.loading_percent.max() > thermal_limit:
        return False, "thermal"
    return True, "none"


def hosting_capacity_capbank(
    spec: FeederSpec, bank: CapBank | None = None,
    load_scale: float | None = None, tol_mw: float = 0.02,
) -> dict:
    """Hosting capacity with a capacitor bank, in the requested mode."""
    from .hosting import fast_track_limit

    bank = bank or CapBank()
    if load_scale is None:
        load_scale = spec.min_daytime_load_frac

    ft = fast_track_limit(spec)
    row = dict(spec.summary())
    row.update(cap_mode=bank.mode, cap_mvar=bank.mvar(spec),
               cap_position=bank.position, fast_track_mw=ft)

    if light_load_overvoltage_without_der(spec, bank):
        row.update(hosting_mw=float("nan"), ratio=float("nan"),
                   binding="misapplied-bank", misapplied=True)
        return row

    from .hosting import first_violation

    def ok(p):
        return evaluate_with_capbank(spec, bank, p, load_scale)

    hi = max(20.0 * spec.peak_load_mw, 5.0)
    ok_hi, binding = ok(hi)
    if ok_hi:
        lo = hi
    else:
        lo = 0.0
        while hi - lo > tol_mw:
            mid = 0.5 * (lo + hi)
            good, why = ok(mid)
            if good:
                lo = mid
            else:
                hi, binding = mid, why
    lo, hi, binding = first_violation(ok, lo, hi, binding, tol_mw)
    row.update(hosting_mw=lo, ratio=lo / ft if ft > 0 else float("nan"),
               binding=binding if lo < hi else "none", misapplied=False)
    return row
