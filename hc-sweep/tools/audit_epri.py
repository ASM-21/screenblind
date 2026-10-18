"""Claim 10, robustness: re-walk EPRI hosting capacities for a skipped violation.

    python tools/audit_epri.py --circuit ckt5      # audit one circuit; resumable
    python tools/audit_epri.py --walk ckt5         # walk one circuit up to its allowance
    python tools/audit_epri.py --merge             # write epri_audit.csv, epri_walk.csv
    python tools/audit_epri.py --correct           # fix flagged results, log the change
    python tools/audit_epri.py --check             # exit 1 if any result still skips one

The audit `tools/audit_bisection.py` ran on claims 1-8, applied to the OpenDSS
harness. Exploratory: nothing here was registered.

**The audit.** The harness already ends every search with
`hosting.first_violation`, which scans 24 evenly spaced sizes below the
answer, so re-walking those 24 points would find nothing by construction. This
walks 48, half of them between the scan's, records both the harness's verdict
and its highest primary voltage at each, and refines around the highest
voltage with a golden-section search. Which results: every valid distributed
result (P12, P13), and every nodal result with banks out at the reference
level that is voltage-limited (P15) or within 2x of the allowance (P14). A
skipped violation can only make a stored hosting capacity too high, so these
are the rows where one could hide a failure.

**What counts as skipped.** A violation more than one search tolerance (0.5% of
the allowance) below the stored hosting capacity. A flag within that distance
of the stored capacity is the boundary the search converged to: OpenDSS solves
to a voltage tolerance of 1e-4 pu, starting from the previous solution, so a
size the search called feasible can read up to about that much over 1.05 when
solved again from a different start (the largest seen here is 0.00007 pu).

**The walk.** The audit's grid scales with the hosting capacity, so on a
circuit hosting 20 times its allowance it steps past the allowance in two.
The walk evaluates evenly spaced sizes from zero to the allowance itself (100
for distributed results, 20 per nodal bus, every bus banks out at the
reference level), the range that decides P12, P13 and P14.

**Corrections.** A flagged result is searched again with the registered search,
its ceiling set at the first violation the audit found, then audited again
until it passes. Only `hosting_kw`, `binding` and `ratio` change, in place,
cell by cell (`apply_audit.patch_csv`), and every change is logged in
epri_corrections.csv. `run_epri.py --part merge` rebuilds the results from the
registered runs and would undo them, so it is followed by `--correct`.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import audit_bisection as ab  # noqa: E402
from apply_audit import patch_csv  # noqa: E402

from hcsweep import epri  # noqa: E402
from hcsweep.hosting import FAST_TRACK_FRACTION  # noqa: E402

ab.GRID = 48  # twice the harness's own scan, so half the points fall between its points
NODAL_RATIO_WITHIN = 2.0
WALK_DISTRIBUTED, WALK_NODAL = 100, 20
MAX_REAUDITS = 5
AUDIT, WALK, CORRECTIONS = ROOT / "epri_audit.csv", ROOT / "epri_walk.csv", ROOT / "epri_corrections.csv"
RUNS = ROOT / "data" / "epri_runs"
KEY = ["circuit", "part", "config", "level", "bus"]
READ = dict(dtype={"bus": str, "level": str}, keep_default_na=False)


def dss_path(f) -> "ab.Path_":
    def vmax(p):
        _, why = f.evaluate(p)
        return float("nan") if why == "nonconvergence" else f.vmax_pu()

    def verdict(p):
        return f.evaluate(p)[0]

    return ab.Path_(vmax, verdict)


def audit_one(f, hosting_kw: float) -> dict:
    res = ab.audit_path(dss_path(f), float(hosting_kw))
    # audit_path names its sizes in MW; the harness works in kW
    res["argmax_kw"], res["first_fail_kw"] = res.pop("argmax_mw"), res.pop("first_fail_mw")
    return res


def _frac(level: str):
    return None if level == "own" else int(level[1:]) / 100.0


def _prepared(groups):
    """Yield (prepared feeder, light-load record, rows) per circuit, part,
    configuration and level, generation placed for distributed rows."""
    for (key, part, cfg, level), grp in groups:
        f, ll = epri.prepare(epri.circuit(key), cfg, _frac(level))
        if part == "distributed":
            f.place_distributed()
        yield f, ll, grp


def results() -> pd.DataFrame:
    dist = pd.read_csv(ROOT / "epri_distributed.csv").assign(part="distributed", bus="")
    nodal = pd.read_csv(ROOT / "epri_nodal.csv", dtype={"bus": str}).assign(part="nodal")
    out = pd.concat([dist, nodal], ignore_index=True)
    out["level"] = out["level"].astype(str)
    return out


def audit_targets(df: pd.DataFrame) -> pd.DataFrame:
    d = df[(df.part == "distributed") & (df.binding != "infeasible-at-zero")]
    n = df[(df.part == "nodal") & (df.config == "none") & df.reference.astype(bool)
           & ((df.binding == "voltage") | (df.ratio < NODAL_RATIO_WITHIN))]
    return pd.concat([d, n])


def walk_targets(df: pd.DataFrame) -> pd.DataFrame:
    d = df[(df.part == "distributed") & (df.binding != "infeasible-at-zero")]
    n = df[(df.part == "nodal") & (df.config == "none") & df.reference.astype(bool)]
    return pd.concat([d, n])


def _resume(out: Path, todo: pd.DataFrame):
    """This process's file, and the rows still to do: none already in any file
    for the same circuit, so shards and earlier runs are never repeated."""
    done = pd.read_csv(out, **READ) if out.exists() else pd.DataFrame(columns=KEY)
    prefix = out.stem.split("_s")[0] if "_s" in out.stem else out.stem
    have = set()
    for p in RUNS.glob(f"{prefix}*.csv"):
        have |= set(map(tuple, pd.read_csv(p, **READ)[KEY].astype(str).values))
    keep = [tuple(map(str, r)) not in have for r in todo[KEY].values]
    return done, todo[keep]


def _run(circuit: str, prefix: str, select, measure, flush_every: int = 10,
         shard: tuple[int, int] = (0, 1)):
    i, n = shard
    out = RUNS / (f"{prefix}_{circuit}.csv" if n == 1 else f"{prefix}_{circuit}_s{i}of{n}.csv")
    todo = select(results())
    todo = todo[todo.circuit == circuit]
    todo = todo[np.arange(len(todo)) % n == i]
    done, todo = _resume(out, todo)
    rows = []
    groups = todo.groupby(["circuit", "part", "config", "level"], sort=False)
    for f, ll, grp in _prepared(groups):
        for r in grp.itertuples():
            if r.part == "nodal":
                f.place_nodal(r.bus)
            rows.append({**{k: getattr(r, k) for k in KEY}, "hosting_kw": r.hosting_kw,
                         "binding": r.binding, "ratio": r.ratio, **measure(f, ll, r)})
            if len(rows) >= flush_every:
                done = pd.concat([done, pd.DataFrame(rows)], ignore_index=True)
                done.to_csv(out, index=False)
                rows = []
        print(f"  {circuit} {grp.part.iloc[0]} {grp.config.iloc[0]} {grp.level.iloc[0]}: "
              f"{len(grp)} done", flush=True)
    done = pd.concat([done, pd.DataFrame(rows)], ignore_index=True)
    done.to_csv(out, index=False)


def walk_one(f, ll, r) -> dict:
    allowance = FAST_TRACK_FRACTION * ll["peak_kw"]
    n = WALK_DISTRIBUTED if r.part == "distributed" else WALK_NODAL
    for p in np.linspace(allowance / n, allowance, n):
        ok, why = f.evaluate(float(p))
        if not ok:
            return {"sizes": n, "walk_first_fail_kw": float(p), "walk_binding": why}
    return {"sizes": n, "walk_first_fail_kw": float("nan"), "walk_binding": "none"}


def _merge(prefix: str, out: Path) -> pd.DataFrame:
    order = {c.key: i for i, c in enumerate(epri.CIRCUITS)}
    df = pd.concat([pd.read_csv(p, **READ) for p in sorted(RUNS.glob(f"{prefix}_*.csv"))],
                   ignore_index=True)
    df = df.drop_duplicates(subset=KEY, keep="last")
    df = df.assign(_o=df.circuit.map(order)).sort_values(["_o", "part", "config", "level", "bus"])
    df.drop(columns="_o").to_csv(out, index=False)
    return df


# What counts as skipped lives in the package, so the claim guard can use it
# without importing from tools/ (a relocated guard has no tools/ beside it).
skipped = epri.skipped_violations


def correct() -> list[dict]:
    """Search each skipped result again below the violation the audit found,
    re-audit until it passes, patch the three cells, log the change, and
    replace the result's audit row with the re-audit."""
    audit = pd.read_csv(AUDIT, **READ)
    bad = skipped(audit)
    log = []
    for r in bad.itertuples():
        f, ll = epri.prepare(epri.circuit(r.circuit), r.config, _frac(r.level))
        allowance = FAST_TRACK_FRACTION * ll["peak_kw"]
        tol = epri.TOL_ALLOWANCE * allowance
        if r.part == "distributed":
            f.place_distributed()
        else:
            f.place_nodal(r.bus)
        ceiling = float(r.first_fail_kw)
        for _ in range(MAX_REAUDITS):
            res = f.hosting(ceiling, tol)
            if res.binding == "none":
                raise SystemExit(f"{r.circuit} {r.config} {r.level}: the audit's violation at "
                                 f"{ceiling:.1f} kW did not reproduce")
            again = audit_one(f, res.hosting_kw)
            first = again["first_fail_kw"]
            if not again["skipped_violation"] or first >= res.hosting_kw - tol:
                break
            ceiling = first
        else:
            raise SystemExit(f"{r.circuit} {r.config} {r.level}: still skipping after "
                             f"{MAX_REAUDITS} searches")
        updates = {"hosting_kw": float(res.hosting_kw), "binding": res.binding,
                   "ratio": float(res.hosting_kw / allowance)}
        key = {"circuit": r.circuit, "config": r.config, "level": r.level}
        path = ROOT / ("epri_distributed.csv" if r.part == "distributed" else "epri_nodal.csv")
        if r.part == "nodal":
            key["bus"] = r.bus
        old = patch_csv(path, key, updates)
        for col, new in updates.items():
            log.append({"file": path.name, "circuit": r.circuit, "config": r.config,
                        "level": r.level, "bus": r.bus, "column": col, "old": old[col],
                        "new": repr(new) if isinstance(new, float) else new})
        row = {k: getattr(r, k) for k in KEY}
        row.update(hosting_kw=res.hosting_kw, binding=res.binding,
                   ratio=res.hosting_kw / allowance, **again)
        run_file = RUNS / f"audit_{r.circuit}.csv"
        if run_file.exists():
            runs = pd.concat([pd.read_csv(run_file, **READ), pd.DataFrame([row])],
                             ignore_index=True)
            runs.drop_duplicates(subset=KEY, keep="last").to_csv(run_file, index=False)
        audit = pd.concat([audit, pd.DataFrame([row])], ignore_index=True)
    audit = audit.drop_duplicates(subset=KEY, keep="last")
    audit.to_csv(AUDIT, index=False)
    if log:
        prior = pd.read_csv(CORRECTIONS, **READ) if CORRECTIONS.exists() else pd.DataFrame()
        pd.concat([prior, pd.DataFrame(log)], ignore_index=True).to_csv(CORRECTIONS, index=False)
    return log


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--circuit", action="append", default=[])
    ap.add_argument("--walk", action="append", default=[])
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--correct", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--shard", default="0/1", help="i/n: this process takes every n-th row")
    args = ap.parse_args(argv)
    shard = tuple(int(x) for x in args.shard.split("/"))
    RUNS.mkdir(parents=True, exist_ok=True)
    for c in args.circuit:
        _run(epri.circuit(c).key, "audit", audit_targets,
             lambda f, ll, r: audit_one(f, r.hosting_kw), shard=shard)
    for c in args.walk:
        _run(epri.circuit(c).key, "walk", walk_targets, walk_one)
    if args.merge:
        a = _merge("audit", AUDIT)
        print(f"epri_audit.csv: {len(a)} results, {len(skipped(a))} skipped a violation")
        if list(RUNS.glob("walk_*.csv")):
            w = _merge("walk", WALK)
            print(f"epri_walk.csv: {len(w)} results, "
                  f"{int((w.walk_binding != 'none').sum())} with a violation below the allowance")
    if args.correct:
        log = correct()
        print(f"corrected {len({(x['circuit'], x['config'], x['level'], x['bus']) for x in log})} "
              f"results; logged in {CORRECTIONS.name}")
    if args.check:
        bad = skipped(pd.read_csv(AUDIT, **READ))
        if len(bad):
            print(f"{len(bad)} EPRI result(s) skip a violation:")
            print(bad[KEY + ["hosting_kw", "first_fail_kw"]].to_string(index=False))
            return 1
        print("no EPRI result skips a violation")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
