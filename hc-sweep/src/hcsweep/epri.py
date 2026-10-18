"""EPRI's public test circuits: where they come from, and where each feeder starts.

The six circuits are distributed with OpenDSS by the Electric Power Research
Institute under a BSD license (copyright EPRI and DSS-Extensions contributors;
the license travels with the files, see `data/epri/License.txt` once fetched).
They are reduced or anonymized models derived from real utility feeders:
ckt5, ckt7 and ckt24 from EPRI's test-circuit set, J1, K1 and M1 from EPRI's
Distributed PV (DPV) project, where the readme calls them "feeder backbone
models". They are public, and none of them is a model of any particular
utility's system that this repository's author has had access to.

They are not vendored. `tools/fetch_epri.py` takes them from the DSS-Extensions
mirror of the OpenDSS repository at one pinned commit and checks every file
against `data/epri_manifest.sha256`, so a result here is tied to exact bytes.

**Real versus modeled, per circuit.** Topology, conductors, transformers,
regulators, capacitor banks and their controls, and per-load allocated kW are
as EPRI ships them. Three circuits (ckt5, ckt7, ckt24) ship 8,760-hour load
shapes, so peak and minimum daytime load are their own. The three DPV
backbones ship flat shapes only (the full shapes were published on EPRI's DPV
site, not in the repository), so their minimum daytime load is a stated
assumption, evaluated at three levels, never a measurement.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np  # noqa: F401
import pandas as pd

from .dssfeeder import V_LIMIT_PU, DSSFeeder
from .hosting import FAST_TRACK_FRACTION

REPO_URL = "https://github.com/dss-extensions/electricdss-tst"
COMMIT = "3b208397160213cae4a9e2d0a7d1aa3528ce26e1"
SUBDIR = "Version8/Distrib/EPRITestCircuits"
LICENSE_FILE = "License.txt"

STUDY_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = STUDY_ROOT / "data" / "epri"
MANIFEST = STUDY_ROOT / "data" / "epri_manifest.sha256"

# Minimum daytime load as a fraction of peak, for circuits whose shapes are
# flat: the synthetic sample's lowest and highest draws, and the 15% screen's
# own design assumption between them (README, "Why it is conservative").
FLAT_MIN_LOAD_FRACS = (0.20, 0.30, 0.55)
REFERENCE_FLAT_FRAC = 0.30


@dataclass(frozen=True)
class CircuitDef:
    key: str
    master: str  # relative to SUBDIR
    feeder_head: str
    note: str
    unrated: tuple[str, ...] = ()  # elements the files give no rating (see DSSFeeder)


CIRCUITS: tuple[CircuitDef, ...] = (
    CircuitDef("ckt5", "ckt5/Master_ckt5.dss", "Line.MDV201_connector",
               "12.47 kV; no regulator; four current-controlled banks",
               unrated=("line.mdv201_connector",)),
    CircuitDef("ckt7", "ckt7/Master_ckt7.dss", "Line.333",
               "12.47 kV; no regulator; two voltage-controlled banks; other feeders as aggregate loads"),
    CircuitDef("ckt24", "ckt24/master_ckt24.dss", "Line.fdr_05410",
               "34.5 kV; substation LTC with line-drop compensation; three fixed banks"),
    CircuitDef("J1", "epri_dpv/J1/Master_noPV.dss", "Line.temp_sub",
               "12.47 kV; substation LTC and line regulators; two fixed and three voltage-controlled banks"),
    CircuitDef("K1", "epri_dpv/K1/Master_NoPV.dss", "Line.K21_feeder",
               "13.8 kV; substation LTC; one fixed bank; a second feeder as an aggregate load"),
    CircuitDef("M1", "epri_dpv/M1/Master_NoPV.dss", "Line.temp2",
               "12.47 kV; substation LTC; three kvar-controlled banks; a second feeder as an aggregate load",
               unrated=("line.*",)),
)


def circuit(key: str) -> CircuitDef:
    for c in CIRCUITS:
        if c.key.lower() == key.lower():
            return c
    raise KeyError(key)


def master_path(c: CircuitDef, root: Path = DATA_DIR) -> Path:
    return root / SUBDIR / c.master


def available(root: Path = DATA_DIR) -> bool:
    return all(master_path(c, root).exists() for c in CIRCUITS)


def load_feeder(c: CircuitDef, root: Path = DATA_DIR):
    return DSSFeeder(master_path(c, root), c.feeder_head, name=c.key, unrated=c.unrated)


# ---------------------------------------------------------------- the study
# Every constant below is part of the registration (docs/PREREGISTRATION-EPRI.md).
SEARCH_HI_PEAKS = 10.0        # distributed search ceiling, in multiples of peak load
NODAL_HI_ALLOWANCES = 20.0    # nodal search ceiling, in multiples of the 15% allowance
TOL_ALLOWANCE = 0.005         # search tolerance, as a fraction of the allowance
NODAL_CONFIGS = ("none", "modeled")
HEADROOM_THRESHOLD = 0.01     # claim 6's registered 1% light-load headroom
CLAIM1_MEDIAN_RATIO = 8.03    # claim 1's published median
P13B_CIRCUIT = "ckt7"         # every bank voltage-controlled
P13B_TOL = 0.01
UNSAFE_SHARE_MAX = 0.05
MIN_VOLTAGE_LIMITED = 10
MIN_SCORABLE_CIRCUITS = 4
NO_REGULATOR_CIRCUITS = ("ckt5", "ckt7")
P15B_RANGE = (-0.20, 0.0)


def levels(c: CircuitDef, f) -> list[tuple[str, float | None, bool]]:
    """(label, supplied fraction or None, is_reference) for one circuit."""
    feeder_shapes = f.shape_multipliers()
    flat = all(feeder_shapes[r.shape.lower()].size == 1 for r in f.loads if r.in_feeder)
    if not flat:
        return [("own", None, True)]
    return [(level_label(x), x, x == REFERENCE_FLAT_FRAC) for x in FLAT_MIN_LOAD_FRACS]


def level_label(frac: float) -> str:
    """'m30' for minimum daytime load at 30% of peak; never parsed as a number."""
    return f"m{int(round(100 * frac)):02d}"


def prepare(c: CircuitDef, config: str, frac: float | None, root: Path = DATA_DIR):
    """A compiled circuit at minimum daytime load with one bank configuration,
    settled, with no generation. Returns (feeder, light-load record)."""
    f = load_feeder(c, root)
    ll = f.light_load(min_load_frac=frac)
    f.apply_cap_config(config)
    f.apply_load_level(ll["mult"])
    f.settle()
    return f, ll


def distributed_row(c: CircuitDef, config: str, label: str, frac, reference: bool,
                    root: Path = DATA_DIR) -> dict:
    f, ll = prepare(c, config, frac, root)
    allowance = FAST_TRACK_FRACTION * ll["peak_kw"]
    headroom = V_LIMIT_PU - f.base_vmax_pu
    loading = f.max_loading_pct()
    f.place_distributed()
    res = f.hosting(SEARCH_HI_PEAKS * ll["peak_kw"], TOL_ALLOWANCE * allowance)
    return {
        "circuit": c.key, "config": config, "level": label, "reference": reference,
        "min_frac": ll["min_frac"], "hour": ll["hour"], "peak_kw": ll["peak_kw"],
        "allowance_kw": allowance, "headroom_pu": headroom, "base_loading_pct": loading,
        "hosting_kw": res.hosting_kw, "binding": res.binding,
        "ratio": res.hosting_kw / allowance, "evaluations": res.evaluations,
    }


def path_resistance_pu(c: CircuitDef, root: Path = DATA_DIR) -> dict[str, float]:
    """Positive-sequence series resistance from the source to every primary bus
    on the feeder and its source path, in ohms per kV squared (per unit on a
    1 MVA base), so buses at different voltages compare. A separate compile,
    because the fault study disables every shunt element."""
    f = load_feeder(c, root)
    buses = sorted(b for b in f.buses | set(f.source_path_buses) if f.is_primary(b))
    r1 = f.positive_sequence_r1(buses)
    return {b: r1[b] / f.kv_base_ll[b] ** 2 for b in buses}


def subtree_vmax(f, base_v: dict) -> dict[str, float]:
    """Highest light-load primary voltage in each feeder bus's subtree."""
    order, stack = [], [(f.head_down, False)]
    while stack:
        b, expanded = stack.pop()
        if expanded:
            order.append(b)
            continue
        stack.append((b, True))
        stack.extend((ch, False) for ch in f.children.get(b, []))
    smax: dict[str, float] = {}
    for b in order:
        m = base_v.get(b, float("-inf"))
        for ch in f.children.get(b, []):
            m = max(m, smax[ch])
        smax[b] = m
    return smax


def headroom_estimate(f, bus: str, base_v: dict, smax: dict, rpu: dict) -> tuple[float, str]:
    """Claim 8's power-flow-free test, generalized from a trunk to a tree.

    A project at `bus` exporting P raises every node that shares its path to
    the source. Walking up from the project, each bus `a` on that path carries
    a region with it (its own nodes and every branch hanging off it away from
    the project), and that region rises by about P R(a) / V^2, R(a) being the
    series resistance from the source to `a`. Every regulating device is held
    where it sat at light load, as in claim 9: devices that act can only help.
    The estimate is the smallest P that takes any region to 1.05 pu, and the
    bus whose region sets it. Needs no power flow beyond the light-load case."""
    best, where, prev = float("inf"), bus, None
    for a in f.ancestors(bus):
        if a in f.parent:
            if prev is None:
                region = smax[a]
            else:
                region = max([base_v.get(a, float("-inf"))]
                             + [smax[ch] for ch in f.children.get(a, []) if ch != prev])
        else:
            region = base_v.get(a, float("-inf"))
        prev = a
        r = rpu.get(a, 0.0)
        if region == float("-inf") or not r > 0:
            continue
        cap = 1000.0 * max(V_LIMIT_PU - region, 0.0) / r  # kW: pu / (ohm/kV^2) = MW
        if cap < best:
            best, where = cap, a
    return best, where


def nodal_rows(c: CircuitDef, config: str, label: str, frac, reference: bool,
               rpu: dict, root: Path = DATA_DIR, skip: set = frozenset()):
    """One row per three-phase primary bus: hosting capacity of a single
    balanced project there, and claim 8's power-flow-free estimate."""
    f, ll = prepare(c, config, frac, root)
    allowance = FAST_TRACK_FRACTION * ll["peak_kw"]
    base_v = f.node_voltages_pu()
    smax = subtree_vmax(f, base_v)
    for bus in f.three_phase_primary_buses():
        if bus in skip:
            continue
        kv = f.kv_base_ll[bus]
        estimate, where = headroom_estimate(f, bus, base_v, smax, rpu)
        f.place_nodal(bus)
        res = f.hosting(NODAL_HI_ALLOWANCES * allowance, TOL_ALLOWANCE * allowance)
        yield {
            "circuit": c.key, "config": config, "level": label, "reference": reference,
            "bus": bus, "kv_ll": kv, "r_poi_ohm": rpu[bus] * kv**2,
            "poi_headroom_pu": V_LIMIT_PU - smax[bus], "allowance_kw": allowance,
            "hosting_kw": res.hosting_kw, "binding": res.binding,
            "ratio": res.hosting_kw / allowance,
            "estimate_kw": estimate, "estimate_bus": where,
            "estimate_ratio": estimate / allowance, "evaluations": res.evaluations,
        }


def epri_stats(dist: pd.DataFrame, nodal: pd.DataFrame) -> dict:
    """Every registered quantity, and its verdict, from the two results files."""
    out: dict = {}
    valid = dist[dist["binding"] != "infeasible-at-zero"]
    out["dist_rows"] = int(len(dist))
    out["dist_invalid"] = int(len(dist) - len(valid))

    # P12: claim 1 transferred. Banks out, every level evaluated.
    none = valid[valid["config"] == "none"]
    ref_none = none[none["reference"]]
    out["p12_circuits_scored"] = int(ref_none["circuit"].nunique())
    out["p12_permissive"] = int((none["ratio"] < 1).sum())
    out["p12_min_ratio"] = float(none["ratio"].min()) if len(none) else float("nan")
    out["p12_min_where"] = (f"{none.loc[none['ratio'].idxmin(), 'circuit']} at "
                            f"{none.loc[none['ratio'].idxmin(), 'level']}") if len(none) else ""
    out["p12_held"] = bool(out["p12_circuits_scored"] >= MIN_SCORABLE_CIRCUITS
                           and out["p12_permissive"] == 0)
    out["p12b_median_ratio"] = float(ref_none["ratio"].median()) if len(ref_none) else float("nan")
    out["p12b_held"] = bool(out["p12_circuits_scored"] >= MIN_SCORABLE_CIRCUITS
                            and out["p12b_median_ratio"] < CLAIM1_MEDIAN_RATIO)

    # P13: claim 6 transferred. Every configuration and level.
    perm = valid[valid["ratio"] < 1]
    out["p13_permissive"] = int(len(perm))
    out["p13_permissive_with_headroom"] = int((perm["headroom_pu"] >= HEADROOM_THRESHOLD).sum())
    out["p13_max_headroom_permissive"] = float(perm["headroom_pu"].max()) if len(perm) else float("nan")
    out["p13_held"] = out["p13_permissive_with_headroom"] == 0

    # P13b: claim 6's voltage-controlled banks, on the circuit whose banks all are.
    sub = valid[(valid["circuit"] == P13B_CIRCUIT) & valid["reference"]].set_index("config")
    if {"modeled", "none"} <= set(sub.index):
        rel = sub.loc["modeled", "hosting_kw"] / sub.loc["none", "hosting_kw"] - 1
        out["p13b_change"] = float(rel)
        out["p13b_held"] = bool(abs(rel) <= P13B_TOL)
    else:
        out["p13b_change"], out["p13b_held"] = float("nan"), False

    # P14 and P15: claim 8 transferred. Banks out, reference level.
    nv = nodal[(nodal["config"] == "none") & nodal["reference"]
               & (nodal["binding"] != "infeasible-at-zero")]
    out["p14_buses"] = int(len(nv))
    out["p14_circuits_scored"] = int(nv["circuit"].nunique())
    out["p14_permissive"] = int((nv["ratio"] < 1).sum())
    out["p14_permissive_circuits"] = int(nv.loc[nv["ratio"] < 1, "circuit"].nunique())
    out["p14_min_ratio"] = float(nv["ratio"].min()) if len(nv) else float("nan")
    out["p14_held"] = bool(out["p14_circuits_scored"] >= MIN_SCORABLE_CIRCUITS
                           and out["p14_permissive"] == 0)
    vl = nv[nv["binding"] == "voltage"]
    tol = TOL_ALLOWANCE * vl["allowance_kw"]
    unsafe = vl["estimate_kw"] > vl["hosting_kw"] + tol
    shares = {}
    for key, g in vl.assign(unsafe=unsafe).groupby("circuit"):
        if len(g) >= MIN_VOLTAGE_LIMITED:
            shares[key] = float(g["unsafe"].mean())
    out["p15_voltage_limited"] = int(len(vl))
    out["p15_circuits_scored"] = len(shares)
    out["p15_unsafe"] = int(unsafe.sum())
    out["p15_worst_share"] = max(shares.values()) if shares else float("nan")
    out["p15_held"] = bool(shares and max(shares.values()) <= UNSAFE_SHARE_MAX)

    # P15b: how tight the estimate is where holding devices costs it nothing.
    nr = vl[vl["circuit"].isin(NO_REGULATOR_CIRCUITS)]
    err = nr["estimate_kw"] / nr["hosting_kw"] - 1
    out["p15b_n"] = int(len(nr))
    out["p15b_median_error"] = float(err.median()) if len(nr) else float("nan")
    out["p15b_held"] = bool(len(nr) and P15B_RANGE[0] <= out["p15b_median_error"] <= P15B_RANGE[1])

    # Not a prediction: how many results a non-settling solve decided.
    out["dist_nonconvergence"] = int((dist["binding"] == "nonconvergence").sum())
    out["nodal_nonconvergence"] = int((nodal["binding"] == "nonconvergence").sum())
    return out


# ------------------------------------------------- the audit (not registered)
def skipped_violations(audit: pd.DataFrame) -> pd.DataFrame:
    """Rows of an audit file (`tools/audit_epri.py`) whose walk found a violation
    more than one search tolerance below the stored hosting capacity. Added
    after the results, for the exploratory audit; it scores nothing registered.

    A flag closer than that is the boundary the search converged to: OpenDSS
    solves to 1e-4 pu, starting from the previous solution, so a size called
    feasible can read slightly over 1.05 pu when solved again."""
    hosting = pd.to_numeric(audit["hosting_kw"])
    tol = TOL_ALLOWANCE * hosting / pd.to_numeric(audit["ratio"])
    first = pd.to_numeric(audit["first_fail_kw"], errors="coerce")
    flag = audit["skipped_violation"].astype(str) == "True"
    return audit[flag & (first < hosting - tol)]
