"""Mid-line step-voltage regulators, and what they do to the screen audit.

Why this matters to the headline result. The population sweep rejected 58% of
drawn feeders as infeasible at peak, most of them for undervoltage on long
runs. But a real long feeder does not sit there undervolted: it gets a mid-line
regulator, which is precisely the device that makes such a feeder buildable.
Rejecting those feeders therefore biased the sample toward short ones, and the
whole point of this repo is that sample selection is where claims go wrong.

A regulator is modeled as a 32-step autotransformer, +/-10% in 0.625% steps,
which is standard US practice. Two control modes are offered, and the
difference between them is the interesting part:

- **bidirectional**: the regulator measures voltage on its load side and taps
  to hold a setpoint regardless of power-flow direction. Under DER-driven
  reverse flow it taps *down*, which buys overvoltage headroom.
- **locked**: the regulator controls normally up to the moment DER reverses
  power flow through it, then freezes its tap. This models a unidirectional
  regulator, i.e. one without reverse-power detection, which is common on older
  feeders.

  The lock point matters and is easy to get wrong. Freezing at the *peak-load*
  tap would be far more punitive and would not be a regulator at all: a
  unidirectional device still regulates perfectly well under forward flow, so
  by midday it has already tapped down as load fell. The honest lock point is
  the tap it holds at minimum daytime load with no DER, which is the last
  condition before DER starts reversing flow. An earlier version of this module
  froze at the peak tap and produced 31 of 60 feeders below the screen; that
  number was an artifact of the assumption, not a finding.

The two modes bracket real behaviour, and they move hosting capacity in
opposite directions, so reporting only one would be a choice worth hiding.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandapower as pp

from .feeder import FeederSpec, V_MAX_PU, V_MIN_PU

# ANSI/IEEE C57.15 step-voltage regulator: 32 steps over +/-10%.
STEP_PERCENT = 0.625
TAP_MIN, TAP_MAX = -16, 16


@dataclass(frozen=True)
class Regulator:
    """A mid-line step-voltage regulator."""

    position: float = 0.5      # fraction along the trunk, 0 = source end
    setpoint_pu: float = 1.025  # load-side voltage target
    bandwidth_pu: float = 0.0125  # total band, +/- half either side
    mode: str = "bidirectional"   # or "locked"
    max_iter: int = 24

    def bus_index(self, n_buses: int) -> int:
        """Which trunk bus the regulator sits immediately downstream of."""
        i = int(round(self.position * (n_buses - 1)))
        return int(np.clip(i, 1, n_buses - 2))


def build_feeder_with_regulator(
    spec: FeederSpec, reg: Regulator, load_scale: float = 1.0
):
    """Radial feeder with a regulator spliced into the trunk.

    The regulator is inserted as an ideal-ratio transformer between the
    upstream trunk bus and a new load-side bus, so everything downstream sees
    the regulated voltage.
    """
    from .feeder import build_feeder

    net, buses = build_feeder(spec, load_scale=load_scale)
    split = reg.bus_index(spec.n_buses)

    # Re-home every line and load downstream of the split onto a new bus fed
    # through the regulator, so the regulator is genuinely in series.
    reg_bus = pp.create_bus(net, vn_kv=spec.vn_kv, name="reg_lv")
    pp.create_transformer_from_parameters(
        net,
        hv_bus=buses[split],
        lv_bus=reg_bus,
        # A regulator is a low-impedance series device, but pandapower's
        # Newton solver diverges on off-nominal taps once the series impedance
        # gets near zero. vk = 2% at this rating lands at ~0.10 ohm, which is
        # realistic for a regulator bank and converges at every tap position.
        sn_mva=max(30.0, 5.0 * spec.peak_load_mw),
        vn_hv_kv=spec.vn_kv,
        vn_lv_kv=spec.vn_kv,
        vkr_percent=0.25,
        vk_percent=2.0,
        pfe_kw=0.0,
        i0_percent=0.0,
        tap_side="hv",
        tap_neutral=0,
        tap_min=TAP_MIN,
        tap_max=TAP_MAX,
        tap_step_percent=STEP_PERCENT,
        tap_pos=0,
        # pandapower 3.x requires an explicit tap-changer type. Left unset it
        # defaults to NaN and every tap position is silently ignored, which
        # looks exactly like a regulator that does nothing.
        tap_changer_type="Ratio",
    )

    moved = net.line.index[net.line.from_bus == buses[split]]
    net.line.loc[moved, "from_bus"] = reg_bus

    return net, buses, reg_bus


def _tap_ratio(tap_pos: int) -> float:
    """Load-side voltage multiplier for a tap position.

    Sign convention, verified against the solver rather than assumed: the tap
    is on the HV side, so *raising* tap_pos raises the HV turns ratio and
    therefore *lowers* load-side voltage. Measured on a 12 km feeder, tap -16
    gives 1.060 pu at the regulator bus and tap +16 gives 0.864 pu. Getting
    this backwards produces a controller that walks its taps the wrong way and
    rails every time, which looks like a physics result and is not one.
    """
    return 1.0 - tap_pos * STEP_PERCENT / 100.0


def solve_with_regulator(
    net, reg_bus: int, reg: Regulator, fixed_tap: int | None = None
) -> tuple[bool, int]:
    """Run power flow, stepping the tap until the load-side bus is in band.

    Returns (converged, final_tap). With `fixed_tap` the tap is held there and
    no control is applied, which is how the locked mode is evaluated.
    """
    from .feeder import run

    trafo = net.trafo.index[0]
    half = reg.bandwidth_pu / 2.0

    if fixed_tap is not None:
        net.trafo.loc[trafo, "tap_pos"] = int(fixed_tap)
        return run(net), int(fixed_tap)

    tap = int(net.trafo.loc[trafo, "tap_pos"])
    net.trafo.loc[trafo, "tap_pos"] = tap
    if not run(net):
        return False, tap
    last_good = tap

    for _ in range(reg.max_iter):
        v = float(net.res_bus.vm_pu.loc[reg_bus])
        err = v - reg.setpoint_pu
        if abs(err) <= half:
            return True, tap
        # One step per iteration, the way a real controller walks its taps.
        # Raising the tap lowers load-side voltage (see _tap_ratio), so an
        # over-voltage error calls for a tap increase.
        step = 1 if err > 0 else -1
        new_tap = int(np.clip(tap + step, TAP_MIN, TAP_MAX))
        if new_tap == tap:
            return True, tap  # railed; nothing more the device can do

        net.trafo.loc[trafo, "tap_pos"] = new_tap
        if not run(net):
            # Not a solver failure to route around: past this tap the boosted
            # feeder has no operating point (the nose of the PV curve). A real
            # regulator cannot reach a solution that does not exist either, so
            # fall back to the last reachable tap and stop.
            net.trafo.loc[trafo, "tap_pos"] = last_good
            return run(net), last_good
        tap = last_good = new_tap

    return True, tap


def peak_load_tap(spec: FeederSpec, reg: Regulator) -> int | None:
    """Tap the regulator settles on at peak load. Reported, not used for locking."""
    net, _, reg_bus = build_feeder_with_regulator(spec, reg, load_scale=1.0)
    ok, tap = solve_with_regulator(net, reg_bus, reg)
    return tap if ok else None


def pre_der_tap(spec: FeederSpec, reg: Regulator) -> int | None:
    """Tap held at minimum daytime load with no DER: the lock point.

    This is the last operating condition before DER starts to reverse flow
    through the regulator, so it is where a unidirectional device stops
    responding. Locking anywhere earlier (at peak, say) would credit the
    regulator with less control than it actually has.
    """
    net, _, reg_bus = build_feeder_with_regulator(
        spec, reg, load_scale=spec.min_daytime_load_frac
    )
    ok, tap = solve_with_regulator(net, reg_bus, reg)
    return tap if ok else None


def baseline_feasible_with_regulator(
    spec: FeederSpec,
    reg: Regulator,
    vm_min: float = V_MIN_PU,
    thermal_limit: float = 100.0,
) -> tuple[bool, str]:
    """Peak-load feasibility with the regulator doing its job.

    This is the check that decides whether a long feeder belongs in the sample.
    Many specs rejected by the no-regulator gate pass here, which is the point.
    """
    net, _, reg_bus = build_feeder_with_regulator(spec, reg, load_scale=1.0)
    ok, _ = solve_with_regulator(net, reg_bus, reg)
    if not ok:
        return False, "power flow did not converge at peak load"
    if net.res_bus.vm_pu.min() < vm_min:
        return False, f"undervoltage at peak: {net.res_bus.vm_pu.min():.4f} pu"
    if net.res_line.loading_percent.max() > thermal_limit:
        return False, f"overload at peak: {net.res_line.loading_percent.max():.1f}%"
    return True, "ok"


def evaluate_with_regulator(
    spec: FeederSpec,
    reg: Regulator,
    der_mw: float,
    load_scale: float,
    locked_tap: int | None,
    vm_limit: float = V_MAX_PU,
    thermal_limit: float = 100.0,
) -> tuple[bool, str]:
    """Place DER on a regulated feeder and test the limits."""
    net, buses, reg_bus = build_feeder_with_regulator(spec, reg, load_scale)
    targets = list(range(1, spec.n_buses))
    share = der_mw / len(targets)
    for i in targets:
        bus = buses[i]
        # Loads downstream of the split stayed on their original buses; only
        # the line connection moved, so DER placement is unchanged.
        pp.create_sgen(net, bus, p_mw=share, q_mvar=0.0)

    ok, _ = solve_with_regulator(net, reg_bus, reg, fixed_tap=locked_tap)
    if not ok:
        return False, "nonconvergence"
    if net.res_bus.vm_pu.max() > vm_limit:
        return False, "voltage"
    if net.res_line.loading_percent.max() > thermal_limit:
        return False, "thermal"
    return True, "none"


def hosting_capacity_regulated(
    spec: FeederSpec,
    reg: Regulator | None = None,
    load_scale: float | None = None,
    tol_mw: float = 0.02,
) -> dict:
    """Hosting capacity with a mid-line regulator, in the requested mode."""
    from .hosting import fast_track_limit, reverse_power_limit

    reg = reg or Regulator()
    if load_scale is None:
        load_scale = spec.min_daytime_load_frac

    locked_tap = pre_der_tap(spec, reg) if reg.mode == "locked" else None
    if reg.mode == "locked" and locked_tap is None:
        return {"hosting_mw": float("nan"), "binding": "pre-der-solve-failed"}

    from .hosting import first_violation

    def ok(p):
        return evaluate_with_regulator(spec, reg, p, load_scale, locked_tap)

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

    ft = fast_track_limit(spec)
    row = dict(spec.summary())
    row.update(
        hosting_mw=lo,
        binding=binding if lo < hi else "none",
        fast_track_mw=ft,
        reverse_power_mw=reverse_power_limit(spec),
        ratio=lo / ft if ft > 0 else float("nan"),
        reg_mode=reg.mode,
        reg_position=reg.position,
        locked_tap=locked_tap if locked_tap is not None else -99,
    )
    return row
