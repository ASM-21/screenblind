"""Claim 10, exploratory: analyses run after the registered predictions were scored.

    python tools/run_epri_explore.py --pockets      # ckt24's step-down pockets
    python tools/run_epri_explore.py --phase-rise   # why the estimate misses on ckt5
    python tools/run_epri_explore.py --tap-path     # the window the registered search skipped

Nothing here was registered, and FINDINGS labels it so. Each part answers a
question the scored results raised:

- **Pockets.** Every single-project failure (P14) sits on ckt24's 13.2 kV
  areas, each served from the 34.5 kV feeder through a step-down transformer.
  This lists each such transformer, its rating, the load behind it, and what
  15% of that area's own peak would allow: the screen's line-section reading,
  with the step-down transformer as the section boundary.
- **Phase rise.** Claim 8's estimate uses positive-sequence resistance. On an
  untransposed, unbalanced circuit a balanced project raises the phases by
  different amounts. For every voltage-limited bus (banks out, reference
  level), a 200 kW project is connected and each phase's rise at the bus is
  compared with the positive-sequence prediction P R / V^2.
- **Tap path.** The audit (tools/audit_epri.py) found the registered search
  had skipped a violation on ckt24 with its fixed banks in. This traces the
  highest primary voltage and the substation tap changer's tap along the
  injection path, banks in and banks out, so the window can be seen.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hcsweep import epri  # noqa: E402
from hcsweep.hosting import FAST_TRACK_FRACTION  # noqa: E402

PROBE_KW = 200.0


def pockets() -> pd.DataFrame:
    import opendssdirect as dss
    nodal = pd.read_csv(ROOT / "epri_nodal.csv")
    rows = []
    for c in epri.CIRCUITS:
        f = epri.load_feeder(c)
        ll = f.light_load(min_load_frac=epri.REFERENCE_FLAT_FRAC)
        fails = set(nodal[(nodal.circuit == c.key) & (nodal.config == "none") & nodal.reference
                          & (nodal.ratio < 1)].bus)
        mults = f.shape_multipliers()
        for name in f.pd_names:
            if not name.startswith("transformer.") or name not in f.pd_buses:
                continue
            terms = f.pd_buses[name]
            if len(set(terms)) != 2 or not all(f.is_primary(t) for t in terms):
                continue
            kv = [f.kv_base_ll[t] for t in terms]
            if abs(kv[0] - kv[1]) < 0.5:
                continue  # a regulator, not a step-down transformer
            low = terms[int(np.argmin(kv))]
            if low not in f.buses:
                continue
            dss.Circuit.SetActiveElement(name)
            if dss.CktElement.NumPhases() != 3:
                continue
            dss.Transformers.Name(name.split(".", 1)[1])
            area = set(f.subtree(low))
            loads = [r for r in f.loads if r.bus in area]
            if ll["flat"]:
                peak = sum(r.kw for r in loads)
            else:
                n = max(m.size for m in mults.values())
                peak = float(sum(r.kw * (mults[r.shape.lower()] if mults[r.shape.lower()].size > 1
                                         else np.full(n, 1.0)) for r in loads).max())
            three = [b for b in f.three_phase_primary_buses() if b in area]
            rows.append({
                "circuit": c.key, "transformer": name, "kva": dss.Transformers.kVA(),
                "kv_high": max(kv), "kv_low": min(kv), "area_buses": len(area),
                "area_three_phase_buses": len(three), "area_loads": len(loads),
                "area_peak_kw": peak, "section_allowance_kw": FAST_TRACK_FRACTION * peak,
                "feeder_allowance_kw": FAST_TRACK_FRACTION * ll["peak_kw"],
                "failing_buses_inside": len(fails & set(three)),
            })
    return pd.DataFrame(rows)


LENGTH_TO_MILES = {1: 1.0, 2: 0.189394, 3: 0.621371, 4: 0.000621371, 5: 0.000189394,
                   6: 1.0 / 63360.0, 7: 6.21371e-6, 8: 6.21371e-7}  # OpenDSS length units


def _miles(f, elements) -> float:
    """Primary line length along `elements`, in miles: distance from the
    substation's low side. Transformers have none."""
    import opendssdirect as dss
    total = 0.0
    for el in elements:
        if not el.startswith("line.") or not all(f.is_primary(t) for t in f.pd_buses[el]):
            continue
        dss.Lines.Name(el.split(".", 1)[1])
        units = dss.Lines.Units()
        if units not in LENGTH_TO_MILES:
            raise ValueError(f"{el}: line length has no units")
        total += dss.Lines.Length() * LENGTH_TO_MILES[units]
    return total


def pocket_screens() -> pd.DataFrame:
    """Every bus where a single project at the feeder-wide allowance fails (P14),
    against the rest of Fast Track's screen set, as claim 8 did for its
    counterexample: the section 2.1 eligibility table, screen 2.2.1.4 (10% of
    the maximum fault current at the point of interconnection, for inverter
    fault multiples k), and the 15% screen read per line section."""
    import opendssdirect as dss
    from hcsweep.siting import (ELIGIBILITY_TABLE, FAULT_MULTIPLES,
                                FAULT_SCREEN_FRACTION, MAINLINE_MILES)
    nodal = pd.read_csv(ROOT / "epri_nodal.csv")
    pk = pd.read_csv(ROOT / "epri_pockets.csv")
    rows = []
    for c in epri.CIRCUITS:
        fails = nodal[(nodal.circuit == c.key) & (nodal.config == "none") & nodal.reference
                      & (nodal.ratio < 1)]
        if not len(fails):
            continue
        f = epri.load_feeder(c)
        area_of = {}
        for p in pk[pk.circuit == c.key].itertuples():
            low = min(f.pd_buses[p.transformer], key=lambda t: f.kv_base_ll[t])
            for b in f.subtree(low):
                area_of[b] = p
        miles = {}
        for b in fails.bus:
            path, cur = [], b
            while cur in f.parent and f.parent[cur][0] is not None:
                path.append(f.parent[cur][1])
                cur = f.parent[cur][0]
            path.append(f.parent[cur][1])  # the feeder head itself
            miles[b] = _miles(f, path + list(f.source_path_elements))
        dss.Text.Command("batchedit load..* enabled=no")
        dss.Text.Command("batchedit capacitor..* enabled=no")
        dss.Text.Command("solve mode=faultstudy")
        for r in fails.itertuples():
            dss.Circuit.SetActiveBus(r.bus)
            z1 = complex(*dss.Bus.Zsc1()[:2])
            fault_mva = r.kv_ll ** 2 / abs(z1)
            anywhere = near = 0.0
            for lo, hi, a, n in ELIGIBILITY_TABLE:
                if lo <= r.kv_ll < hi:
                    anywhere, near = 1000.0 * a, 1000.0 * n
            p = area_of[r.bus]
            row = {
                "circuit": c.key, "bus": r.bus, "kv_ll": r.kv_ll, "hosting_kw": r.hosting_kw,
                "binding": r.binding, "feeder_allowance_kw": r.allowance_kw,
                "section_allowance_kw": p.section_allowance_kw, "pocket": p.transformer,
                "miles_from_substation": miles[r.bus],
                "eligibility_anywhere_kw": anywhere,
                "eligibility_mainline_near_kw": near if miles[r.bus] <= MAINLINE_MILES else anywhere,
                "fault_mva": fault_mva,
            }
            for k in FAULT_MULTIPLES:
                row[f"fault_screen_kw_k{k}"] = 1000.0 * FAULT_SCREEN_FRACTION * fault_mva / k
            rows.append(row)
        dss.Text.Command("set mode=snapshot")
    return pd.DataFrame(rows)


def phase_rise() -> pd.DataFrame:
    import opendssdirect as dss
    nodal = pd.read_csv(ROOT / "epri_nodal.csv")
    rows = []
    for c in epri.CIRCUITS:
        nv = nodal[(nodal.circuit == c.key) & (nodal.config == "none") & nodal.reference
                   & (nodal.binding == "voltage")]
        if not len(nv):
            continue
        rpu = epri.path_resistance_pu(c)
        frac = None if nv.level.iloc[0] == "own" else epri.REFERENCE_FLAT_FRAC
        f, _ = epri.prepare(c, "none", frac)
        for r in nv.itertuples():
            f.place_nodal(r.bus)
            f.evaluate(0.0)
            dss.Circuit.SetActiveBus(r.bus)
            v0 = np.asarray(dss.Bus.puVmagAngle()[0::2])
            f.evaluate(PROBE_KW)
            dss.Circuit.SetActiveBus(r.bus)
            v1 = np.asarray(dss.Bus.puVmagAngle()[0::2])
            rise, pred = v1 - v0, PROBE_KW / 1000.0 * rpu[r.bus]
            rows.append({
                "circuit": c.key, "bus": r.bus,
                "estimate_error": r.estimate_kw / r.hosting_kw - 1,
                "unsafe": bool(r.estimate_kw > r.hosting_kw + epri.TOL_ALLOWANCE * r.allowance_kw),
                "max_phase_over_positive": float(rise.max() / pred),
                "mean_phase_over_positive": float(rise.mean() / pred),
                "corrected_error": float((r.estimate_kw / r.hosting_kw) / (rise.max() / pred) - 1),
            })
    return pd.DataFrame(rows)


TAP_PATH_STEP_KW = 50.0
TAP_PATH_TOP_KW = 26000.0


def tap_path(key: str = "ckt24") -> pd.DataFrame:
    import opendssdirect as dss
    rows = []
    c = epri.circuit(key)
    for cfg in ("modeled", "none"):
        f, _ = epri.prepare(c, cfg, None)
        f.place_distributed()
        xf = f.regulators[0][0]
        for p in np.arange(0.0, TAP_PATH_TOP_KW + TAP_PATH_STEP_KW, TAP_PATH_STEP_KW):
            ok, why = f.evaluate(float(p))
            dss.Transformers.Name(xf)
            rows.append({"circuit": key, "config": cfg, "kw": float(p), "ok": ok, "binding": why,
                         "vmax_pu": f.vmax_pu(), "tap": dss.Transformers.Tap()})
    return pd.DataFrame(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pockets", action="store_true")
    ap.add_argument("--phase-rise", action="store_true")
    ap.add_argument("--tap-path", action="store_true")
    args = ap.parse_args(argv)
    if args.tap_path:
        df = tap_path()
        df.to_csv(ROOT / "epri_tap_path.csv", index=False)
        for cfg, g in df.groupby("config"):
            fails = g[~g.ok]
            print(cfg, "violations between", fails.kw.min(), "and", fails.kw.max(), "kW;",
                  "tap steps at", g.kw[g.tap.diff() != 0].iloc[1:].tolist())
    if args.pockets:
        df = pockets()
        df.to_csv(ROOT / "epri_pockets.csv", index=False)
        print(df.to_string())
        sc = pocket_screens()
        sc.to_csv(ROOT / "epri_pocket_screens.csv", index=False)
        cols = ["bus", "hosting_kw", "section_allowance_kw", "miles_from_substation",
                "eligibility_anywhere_kw", "eligibility_mainline_near_kw", "fault_mva",
                "fault_screen_kw_k1.1", "fault_screen_kw_k2.0"]
        print(sc[cols].round(1).to_string())
    if args.phase_rise:
        df = phase_rise()
        df.to_csv(ROOT / "epri_phase_rise.csv", index=False)
        print(df.groupby("circuit")[["estimate_error", "max_phase_over_positive",
                                     "mean_phase_over_positive", "corrected_error"]].median())
        print("unsafe:", int(df.unsafe.sum()), "after the worst-phase correction:",
              int((df.corrected_error > 0).sum()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
