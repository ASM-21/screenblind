"""Audit every bisected hosting capacity in this repo for a skipped violation.

    python tools/audit_bisection.py --target sweep       # claims 1-3   (300 results)
    python tools/audit_bisection.py --target siting      # claim 8      (600)
    python tools/audit_bisection.py --target hunt        # claims 2, 8  (search minima)
    python tools/audit_bisection.py --target capbank     # claims 6-7   (450)
    python tools/audit_bisection.py --target voltvar     # claim 5      (196)
    python tools/audit_bisection.py --target regulator   # claim 5      (120)

SYNTHETIC. Replays the stored feeders from their seeds; no utility data.

Why this exists. Every hosting capacity here is found by bisection, which
assumes feasibility is monotonic in injection size: once a size violates a
limit, every larger size does too. That holds for thermal loading but not for
voltage. On a line with high X/R, concentrated injection raises voltage at
first and then, as the line's reactive consumption I^2 X grows, pulls it back
down; a capacitor bank that trips on its own bus voltage, or a regulator that
steps its taps, makes the voltage path saw-toothed. If voltage crosses 1.05 pu
at a moderate size and falls back under at a larger one, bisection can land on
the larger size and report it. That overstates hosting capacity, the unsafe
direction for a study of whether a screen is conservative. A real project
passes through every output from zero to nameplate in a day, so the first
violation is what counts.

For each stored result with hosting capacity H the audit:
  1. evaluates 24 evenly spaced sizes in (0, H], asking the module's own
     pass/fail evaluator for its verdict and recording the highest bus voltage
     from the module's own solve routine;
  2. requires the two to agree at every grid point (a disagreement means the
     audit is not measuring what the bisection measured, and is reported);
  3. refines around the highest grid voltage with a bounded golden-section
     search, to catch a violation narrower than the grid spacing;
  4. flags the result if any evaluated size fails, fails to converge, or
     exceeds the voltage limit.
Thermal loading needs no scan: it is convex in injection, so its maximum on
[0, H] is at an endpoint, and both endpoints were checked by the bisection.

Networks are built once per configuration and deep-copied per evaluation
(build_feeder costs ~10x a copy); every evaluation still solves from a flat
start on a fresh copy, as the bisection did.

Output: audit_<target>.csv, one row per result. Runs are resumable: rows
already in the file are skipped, and progress is saved every 10 results.
"""

from __future__ import annotations

import argparse
import copy
import functools
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
import pandapower as pp
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import hcsweep.capbank as capbank  # noqa: E402
import hcsweep.feeder as feeder  # noqa: E402
import hcsweep.hosting as hosting  # noqa: E402
import hcsweep.regulator as regulator  # noqa: E402
import hcsweep.voltvar as voltvar  # noqa: E402
from hcsweep.feeder import DEFAULT_THERMAL_LIMIT, DEFAULT_VM_LIMIT, FeederSpec  # noqa: E402
from hcsweep.siting import der_buses  # noqa: E402
from hcsweep.sweep import sample_spec  # noqa: E402

GRID = 24
GOLDEN_ITERS = 14
VM_TOL = 1e-9

_build_original = feeder.build_feeder


@functools.lru_cache(maxsize=64)
def _build_cached(spec: FeederSpec, load_scale: float):
    return _build_original(spec, load_scale=load_scale)


def _build_copy(spec: FeederSpec, load_scale: float = 1.0):
    net, buses = _build_cached(spec, float(load_scale))
    return copy.deepcopy(net), list(buses)


# Every module resolves build_feeder through one of these names.
for _mod in (feeder, hosting, capbank, voltvar):
    _mod.build_feeder = _build_copy


@dataclass
class Path_:
    """One injection path: a voltage function and the module's own verdict."""

    vmax: Callable[[float], float]          # highest bus voltage, nan if unsolved
    verdict: Callable[[float], bool]        # the module's pass/fail at that size


def _max_vm(net) -> float:
    return float(net.res_bus.vm_pu.max())


# --- Paths, one per evaluator in the package ---------------------------------

def path_plain(spec: FeederSpec, placement: str) -> Path_:
    """hosting._evaluate: claims 1-3 (uniform) and claim 8 (tail, end)."""
    idx = der_buses(spec, placement)
    ls = spec.min_daytime_load_frac

    def vmax(p):
        net, buses = feeder.build_feeder(spec, load_scale=ls)
        targets = idx if idx is not None else list(range(1, spec.n_buses))
        for i in targets:
            pp.create_sgen(net, buses[i], p_mw=p / len(targets), q_mvar=0.0)
        return _max_vm(net) if feeder.run(net) else float("nan")

    def verdict(p):
        return hosting._evaluate(spec, p, ls, idx, DEFAULT_VM_LIMIT, DEFAULT_THERMAL_LIMIT)[0]

    return Path_(vmax, verdict)


def path_capbank(spec: FeederSpec, bank: capbank.CapBank) -> Path_:
    """capbank.evaluate_with_capbank: claims 6-7."""
    ls = spec.min_daytime_load_frac

    def vmax(p):
        net, buses, bus, shunt = capbank._build(spec, bank, ls)
        for i in range(1, spec.n_buses):
            pp.create_sgen(net, buses[i], p_mw=p / (spec.n_buses - 1), q_mvar=0.0)
        return _max_vm(net) if capbank._solve(net, bus, shunt, bank) else float("nan")

    def verdict(p):
        return capbank.evaluate_with_capbank(spec, bank, p, ls)[0]

    return Path_(vmax, verdict)


def path_voltvar(spec: FeederSpec, vv: voltvar.VoltVar) -> Path_:
    """voltvar._feasible with volt-var on: claim 5."""
    ls = spec.min_daytime_load_frac

    def vmax(p):
        net, ok = voltvar.solve_with_voltvar(spec, p, vv, ls)
        return _max_vm(net) if ok else float("nan")

    def verdict(p):
        return voltvar._feasible(spec, p, vv, ls, DEFAULT_VM_LIMIT, DEFAULT_THERMAL_LIMIT)[0]

    return Path_(vmax, verdict)


def path_regulator(spec: FeederSpec, reg: regulator.Regulator, locked_tap) -> Path_:
    """regulator.evaluate_with_regulator: claim 5."""
    ls = spec.min_daytime_load_frac

    def vmax(p):
        net, buses, reg_bus = regulator.build_feeder_with_regulator(spec, reg, ls)
        for i in range(1, spec.n_buses):
            pp.create_sgen(net, buses[i], p_mw=p / (spec.n_buses - 1), q_mvar=0.0)
        ok, _ = regulator.solve_with_regulator(net, reg_bus, reg, fixed_tap=locked_tap)
        return _max_vm(net) if ok else float("nan")

    def verdict(p):
        return regulator.evaluate_with_regulator(spec, reg, p, ls, locked_tap)[0]

    return Path_(vmax, verdict)


# --- The audit ---------------------------------------------------------------

def audit_path(path: Path_, h: float) -> dict:
    blank = {"vmax_path": float("nan"), "argmax_mw": float("nan"), "first_fail_mw": float("nan"),
             "nonconvergence": False, "replica_mismatch": False, "skipped_violation": False}
    if not (h > 0) or not np.isfinite(h):
        return blank
    xs = np.linspace(h / GRID, h, GRID)
    ys, fails, mismatch = [], [], False
    for x in xs:
        v = path.vmax(x)
        ok = path.verdict(x)
        ys.append(v)
        if not ok:
            fails.append(x)
        replica_ok = np.isfinite(v) and v <= DEFAULT_VM_LIMIT + VM_TOL
        # The verdict also checks thermal, which the replica does not; a
        # verdict failure the replica explains by voltage, or vice versa, is fine.
        if ok and not replica_ok:
            mismatch = True
    ys = np.array(ys)
    nonconv = bool(np.isnan(ys).any())
    best_y = float(np.nanmax(ys)) if np.isfinite(ys).any() else float("nan")
    best_x = float(xs[int(np.nanargmax(ys))]) if np.isfinite(ys).any() else float("nan")

    if np.isfinite(best_y) and not nonconv:
        k = int(np.nanargmax(ys))
        a = xs[k - 1] if k > 0 else 0.0
        b = xs[k + 1] if k < GRID - 1 else h
        g = (math.sqrt(5) - 1) / 2
        c, d = b - g * (b - a), a + g * (b - a)
        fc, fd = path.vmax(c), path.vmax(d)
        for _ in range(GOLDEN_ITERS):
            if not (np.isfinite(fc) and np.isfinite(fd)):
                nonconv = True
                break
            for x, y in ((c, fc), (d, fd)):
                if y > best_y:
                    best_x, best_y = x, y
            if fc > fd:
                b, d, fd = d, c, fc
                c = b - g * (b - a)
                fc = path.vmax(c)
            else:
                a, c, fc = c, d, fd
                d = a + g * (b - a)
                fd = path.vmax(d)

    over = np.isfinite(best_y) and best_y > DEFAULT_VM_LIMIT + VM_TOL
    first = float(fails[0]) if fails else (best_x if over else float("nan"))
    return {"vmax_path": best_y, "argmax_mw": best_x, "first_fail_mw": first,
            "nonconvergence": nonconv, "replica_mismatch": mismatch,
            "skipped_violation": bool(fails or nonconv or over)}


# --- Targets: which stored results, replayed how -----------------------------

def _replay(seed: int, draws: set[int]) -> dict[int, FeederSpec]:
    rng = np.random.default_rng(seed)
    out = {}
    for i in range(max(draws) + 1):
        s = sample_spec(rng)
        if i in draws:
            out[i] = s
    return out


def target_sweep(tag=None):
    from run_siting import replay
    for t in (tag,) if tag else ("regulated", "explicit"):
        for row, spec in replay(t):
            yield ({"tag": t, "draw_index": int(row.draw_index), "config": "uniform"},
                   path_plain(spec, "uniform"), float(row.hosting_mw), row.binding)


def target_siting(tag=None):
    from run_siting import replay
    sit = pd.read_csv(ROOT / "siting_sweep.csv")
    for t in (tag,) if tag else ("regulated", "explicit"):
        mine = sit[sit.tag == t].set_index("draw_index")
        for row, spec in replay(t):
            d = int(row.draw_index)
            for p in ("tail_quarter", "end"):
                yield ({"tag": t, "draw_index": d, "config": p}, path_plain(spec, p),
                       float(mine.at[d, f"hc_{p}_mw"]), mine.at[d, f"binding_{p}"])


def target_hunt(tag=None):
    from run_siting import spec_from_hunt
    for _, row in pd.read_csv(ROOT / "siting_hunt.csv").iterrows():
        spec = spec_from_hunt(row)
        yield ({"tag": "siting_hunt", "draw_index": int(row.corner), "config": "end"},
               path_plain(spec, "end"), float(row.hc_end_mw), row.binding_end)


def target_capbank(tag=None):
    for name, seed in (("capbank_sweep.csv", 59), ("capbank_holdout.csv", 61)):
        if tag and not name.startswith(f"capbank_{tag}"):
            continue
        cb = pd.read_csv(ROOT / name)
        specs = _replay(seed, set(int(i) for i in cb.draw_index))
        for _, r in cb.iterrows():
            spec = specs[int(r.draw_index)]
            assert abs(spec.length_km - r.length_km) < 1e-9, name
            ft = hosting.fast_track_limit(spec)
            key = {"tag": name.removesuffix(".csv"), "draw_index": int(r.draw_index)}
            yield ({**key, "config": "base"}, path_plain(spec, "uniform"),
                   float(r.ratio_base) * ft, r.binding_base)
            for mode in ("fixed", "voltage"):
                if bool(r[f"misapplied_{mode}"]):
                    continue
                bank = capbank.CapBank(kvar_frac=float(r.kvar_frac), mode=mode)
                yield ({**key, "config": mode}, path_capbank(spec, bank),
                       float(r[f"ratio_{mode}"]) * ft, r[f"binding_{mode}"])


def target_voltvar(tag=None):
    vv_rows = pd.read_csv(ROOT / "voltvar_sweep.csv")
    specs = _replay(23, set(int(i) for i in vv_rows.draw_index))
    for _, r in vv_rows.iterrows():
        spec = specs[int(r.draw_index)]
        assert abs(spec.length_km - r.length_km) < 1e-9
        key = {"tag": "voltvar_sweep", "draw_index": int(r.draw_index)}
        yield ({**key, "config": "base"}, path_plain(spec, "uniform"),
               float(r.hosting_base_mw), r.binding_base)
        vv = voltvar.VoltVar(s_rating_factor=float(r.s_over_p))
        yield ({**key, "config": f"voltvar_s{r.s_over_p:g}"}, path_voltvar(spec, vv),
               float(r.hosting_vv_mw), r.binding_vv)


def target_regulator(tag=None):
    rg = pd.read_csv(ROOT / "regulator_sweep.csv")
    specs = _replay(41, set(int(i) for i in rg.draw_index))
    for _, r in rg.iterrows():
        spec = specs[int(r.draw_index)]
        assert abs(spec.length_km - r.length_km) < 1e-9
        key = {"tag": "regulator_sweep", "draw_index": int(r.draw_index)}
        yield ({**key, "config": "bidirectional"},
               path_regulator(spec, regulator.Regulator(mode="bidirectional"), None),
               float(r.bi_hosting_mw), r.bi_binding)
        tap = int(r.lk_tap)
        if tap == -99 or not np.isfinite(r.lk_hosting_mw):
            continue  # pre-DER solve failed; nothing was bisected
        yield ({**key, "config": "locked"},
               path_regulator(spec, regulator.Regulator(mode="locked"), tap),
               float(r.lk_hosting_mw), r.lk_binding)


TARGETS = {"sweep": target_sweep, "siting": target_siting, "hunt": target_hunt,
           "capbank": target_capbank, "voltvar": target_voltvar,
           "regulator": target_regulator}


KEY_COLS = ("tag", "draw_index", "config")


def run_target(name: str, tag: str | None = None, out: Path | None = None,
               flush_every: int = 10) -> pd.DataFrame:
    """Audit every result of a target. With `out`, rows already in that file
    are skipped and progress is written every `flush_every` results, so an
    interrupted run resumes where it stopped instead of starting over."""
    done = pd.read_csv(out) if out is not None and out.exists() else pd.DataFrame()
    have = set(map(tuple, done[list(KEY_COLS)].astype(str).values)) if len(done) else set()
    rows, pending = [], 0
    for key, path, h, binding in TARGETS[name](tag):
        if tuple(str(key[c]) for c in KEY_COLS) in have:
            continue
        rows.append({**key, "hosting_mw": h, "binding": binding, **audit_path(path, h)})
        pending += 1
        if out is not None and pending >= flush_every:
            pd.concat([done, pd.DataFrame(rows)], ignore_index=True).round(8).to_csv(out, index=False)
            pending = 0
    frame = pd.concat([done, pd.DataFrame(rows)], ignore_index=True)
    if out is not None:
        frame.round(8).to_csv(out, index=False)
    return frame


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=tuple(TARGETS), required=True)
    ap.add_argument("--tag", help="restrict to one sample (e.g. regulated, explicit, sweep, holdout)")
    args = ap.parse_args()
    name = f"audit_{args.target}" + (f"_{args.tag}" if args.tag else "") + ".csv"
    df = run_target(args.target, args.tag, out=ROOT / name)
    print(f"{name}: {len(df)} results, {int(df.skipped_violation.sum())} skipped a violation, "
          f"{int(df.replica_mismatch.sum())} replica mismatches, "
          f"max path voltage {df.vmax_path.max():.5f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
