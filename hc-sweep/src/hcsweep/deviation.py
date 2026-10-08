"""Voltage-deviation criteria: how far voltage moves when generation changes,
before any regulating device responds.

SYNTHETIC. The feeders are this repo's synthetic population, replayed from
their seeds; no utility model or data is used. Thresholds are transcribed from
public sources named below.

Why this exists. Claims 1-8 count two violations, steady-state overvoltage and
thermal loading. Rylander, Broderick, Reno et al., *Alternatives to the 15%
Rule* (Sandia, EPRI and NREL, 2015; OSTI 1226787), counted nine, including
primary voltage deviation and regulator voltage deviation, and found that
every one of its 16 utility feeders that fell below the 15% screen had a line
regulator. Claim 5 found no regulator counterexample under its two
violations. This module adds the deviation criteria so the two results can be
compared on the same footing (docs/PREREGISTRATION-DEVIATION.md).

Thresholds, from the New York Joint Utilities' DRIVE-based hosting capacity
(*Hosting Capacity User Reference Materials*, Stage 3.0, draft, 26 Feb 2020):

- primary voltage deviation: 3% change at any primary node between no
  generation and full generation;
- regulator voltage deviation: 50% of the regulator's bandwidth.

Both are evaluated with every regulating device held where it sat before the
generation: the substation bus at its setpoint, and the mid-line regulator at
its pre-generation tap (the lock point claim 5 already uses). The deviation is
then the step a sudden change in output causes before any tap can move, which
is what the criterion is for: a step larger than half the band makes the
regulator operate every time a cloud passes.

Hosting capacity under a deviation limit is found by stepping up from zero
and refining the first step that crosses, so it is the first violation by
construction and cannot skip one the way bisection can (tools/audit_bisection.py).
A size whose power flow does not converge counts as a violation.
"""

from __future__ import annotations

import math

import numpy as np
import pandapower as pp

from .feeder import FeederSpec, build_feeder, run
from .regulator import Regulator, build_feeder_with_regulator, pre_der_tap
from .siting import der_buses

PRIMARY_DEVIATION = 0.03
REGULATOR_DEVIATION_FRACTION = 0.5
STEPS = 48
REFINE_TOL_MW = 0.005


def deviation_path(spec: FeederSpec, reg: Regulator | None = None,
                   placement: str = "uniform"):
    """f(P) -> (largest |dV| at any primary bus, |dV| at the regulator's
    controlled bus or nan), at minimum daytime load, devices held at their
    pre-generation positions. Returns None if the pre-generation state does not
    solve."""
    ls = spec.min_daytime_load_frac
    if reg is None:
        net, buses = build_feeder(spec, load_scale=ls)
        reg_bus = None
    else:
        tap = pre_der_tap(spec, reg)
        if tap is None:
            return None
        net, buses, reg_bus = build_feeder_with_regulator(spec, reg, ls)
        net.trafo.loc[net.trafo.index[0], "tap_pos"] = int(tap)
    idx = der_buses(spec, placement)
    targets = idx if idx is not None else list(range(1, spec.n_buses))
    gens = [pp.create_sgen(net, buses[i], p_mw=0.0, q_mvar=0.0) for i in targets]
    if not run(net):
        return None
    v0 = net.res_bus.vm_pu.copy()

    def f(p_mw: float) -> tuple[float, float]:
        net.sgen.loc[gens, "p_mw"] = p_mw / len(targets)
        if not run(net):
            return float("inf"), float("inf")
        dv = (net.res_bus.vm_pu - v0).abs()
        reg_dv = float(dv.at[reg_bus]) if reg_bus is not None else float("nan")
        return float(dv.max()), reg_dv

    return f


def first_crossing(g, threshold: float, p_max: float, steps: int = STEPS,
                   tol: float = REFINE_TOL_MW) -> float:
    """Largest P in [0, p_max] below the first size where g exceeds
    `threshold`, or p_max if g never does on the grid."""
    lo = 0.0
    for p in np.linspace(p_max / steps, p_max, steps):
        if not g(p) <= threshold:      # also catches inf and nan
            hi = float(p)
            while hi - lo > tol:
                mid = 0.5 * (lo + hi)
                if g(mid) <= threshold:
                    lo = mid
                else:
                    hi = mid
            return lo
        lo = float(p)
    return float(p_max)


def deviation_hosting(spec: FeederSpec, p_max: float, reg: Regulator | None = None,
                      placement: str = "uniform") -> dict:
    """Hosting capacity under each deviation criterion, searched up to `p_max`
    (the overvoltage and thermal hosting capacity: beyond it the deviation
    limit cannot be what binds)."""
    f = deviation_path(spec, reg, placement)
    if f is None:
        return {"primary_dev_mw": float("nan"), "regulator_dev_mw": float("nan")}
    out = {"primary_dev_mw": first_crossing(lambda p: f(p)[0], PRIMARY_DEVIATION, p_max)}
    if reg is not None:
        band = REGULATOR_DEVIATION_FRACTION * reg.bandwidth_pu
        out["regulator_dev_mw"] = first_crossing(lambda p: f(p)[1], band, p_max)
    else:
        out["regulator_dev_mw"] = float("nan")
    return out


def deviation_stats(df) -> dict:
    """Score deviation_sweep.csv. Fixed before the data existed
    (docs/PREREGISTRATION-DEVIATION.md); every quoted number comes from here.

    Expects, per regulated feeder: fast_track_mw, bi_hosting_mw,
    regulator_dev_mw, reg_primary_dev_mw, and for the same feeder without a
    regulator (where it is feasible without one): plain_hosting_mw,
    plain_primary_dev_mw. And, per claim 1 feeder: c1_fast_track_mw,
    c1_hosting_mw, c1_primary_dev_mw.
    """
    out: dict = {}
    reg = df[df["sample"] == "regulated"]
    ft = reg.fast_track_mw
    with_regdev = np.minimum(reg.bi_hosting_mw, reg.regulator_dev_mw) / ft
    with_all = np.minimum(with_regdev, reg.reg_primary_dev_mw / ft)
    out["reg_n"] = int(len(reg))
    out["reg_regdev_permissive"] = int((with_regdev < 1).sum())
    out["reg_regdev_permissive_frac"] = float((with_regdev < 1).mean())
    out["reg_regdev_ratio_median"] = float(with_regdev.median())
    out["reg_regdev_ratio_min"] = float(with_regdev.min())
    out["reg_all_permissive"] = int((with_all < 1).sum())
    out["reg_regdev_binds"] = int((reg.regulator_dev_mw < reg.bi_hosting_mw).sum())
    plain = reg[reg.feasible_without_regulator.astype(bool)]
    plain_ratio = np.minimum(plain.plain_hosting_mw, plain.plain_primary_dev_mw) / plain.fast_track_mw
    out["plain_n"] = int(len(plain))
    out["plain_primary_permissive"] = int((plain_ratio < 1).sum())
    out["plain_primary_ratio_min"] = float(plain_ratio.min())
    c1 = df[df["sample"] == "claim1"]
    c1_ratio = np.minimum(c1.c1_hosting_mw, c1.c1_primary_dev_mw) / c1.c1_fast_track_mw
    out["c1_n"] = int(len(c1))
    out["c1_primary_permissive"] = int((c1_ratio < 1).sum())
    out["c1_primary_ratio_min"] = float(c1_ratio.min())
    out["c1_primary_binds"] = int((c1.c1_primary_dev_mw < c1.c1_hosting_mw).sum())
    return out


__all__ = ["PRIMARY_DEVIATION", "REGULATOR_DEVIATION_FRACTION", "deviation_hosting",
           "deviation_path", "deviation_stats", "first_crossing"]


if __name__ == "__main__":  # pragma: no cover - documentation aid
    s = FeederSpec()
    print(deviation_hosting(s, 5.0), deviation_hosting(s, 5.0, Regulator()), math.nan)
