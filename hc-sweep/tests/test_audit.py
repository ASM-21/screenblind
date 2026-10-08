"""Tests for the bisection audit (tools/audit_bisection.py)."""

from __future__ import annotations

import importlib.util
import math
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def audit():
    return _load("audit_bisection")


def test_audit_catches_a_violation_bisection_would_skip(audit):
    """Voltage peaks above 1.05 mid-path and falls back: the shape that fools bisection."""
    h = 10.0
    f = lambda p: 1.03 + 0.03 * math.sin(math.pi * p / h)   # 1.06 at p = 5, 1.03 at p = 10
    path = audit.Path_(vmax=f, verdict=lambda p: f(p) <= 1.05)
    r = audit.audit_path(path, h)
    crossing = h * math.asin(2 / 3) / math.pi          # first size above 1.05: 2.32 MW
    assert r["skipped_violation"]
    assert crossing < r["first_fail_mw"] <= crossing + h / audit.GRID


def test_audit_catches_a_violation_narrower_than_the_grid(audit):
    """The golden-section refinement finds a peak that falls between grid points."""
    h = 24.0
    f = lambda p: 1.049 + 0.004 * max(0.0, 1 - abs(p - 12.5) / 0.6)   # 1.053 at 12.5 only
    path = audit.Path_(vmax=f, verdict=lambda p: True)  # a verdict that misses it entirely
    r = audit.audit_path(path, h)
    assert r["skipped_violation"] and r["vmax_path"] > 1.05


def test_audit_passes_a_monotone_path(audit):
    f = lambda p: 1.02 + 0.003 * p
    r = audit.audit_path(audit.Path_(vmax=f, verdict=lambda p: f(p) <= 1.05), 9.9)
    assert not r["skipped_violation"] and not r["replica_mismatch"]




# --- The fix: every search returns the first violation ------------------------

def test_first_violation_moves_a_bisected_answer_down():
    from hcsweep.hosting import first_violation
    # Feasible below 3, infeasible from 3 to 6, feasible again above 6: the
    # shape that let bisection report 8.
    ok = lambda p: (not 3.0 <= p <= 6.0, "voltage")
    lo, hi, why = first_violation(ok, 8.0, 8.01, "thermal", tol=0.005)
    assert lo == pytest.approx(3.0, abs=0.006) and hi > lo and why == "voltage"


def test_first_violation_leaves_a_clean_path_alone():
    from hcsweep.hosting import first_violation
    assert first_violation(lambda p: (True, "none"), 5.0, 5.01, "thermal", 0.005) == (5.0, 5.01, "thermal")
    assert first_violation(lambda p: (True, "none"), 0.0, 0.01, "voltage", 0.005) == (0.0, 0.01, "voltage")


def test_build_feeder_returns_independent_copies():
    """build_feeder is memoized; callers mutate what they get, so each call
    must hand back its own network."""
    import pandapower as pp
    from hcsweep.feeder import FeederSpec, build_feeder
    s = FeederSpec()
    a, buses = build_feeder(s)
    pp.create_sgen(a, buses[3], p_mw=1.0)
    b, _ = build_feeder(s)
    assert len(a.sgen) == 1 and len(b.sgen) == 0
    assert b.load.p_mw.sum() == pytest.approx(s.peak_load_mw)


def test_the_audited_feeder_now_reports_its_first_violation():
    """explicit draw 214, generation on the last quarter of buses: bisection
    stored 13.41 MW (thermal); voltage first crosses 1.05 near 6.65 MW."""
    from hcsweep.hosting import hosting_capacity
    from hcsweep.siting import der_buses
    runner = _load("run_siting")
    spec = dict((int(r.draw_index), s) for r, s in runner.replay("explicit"))[214]
    res = hosting_capacity(spec, der_buses=der_buses(spec, "tail_quarter"))
    assert res.binding == "voltage"
    assert res.hosting_mw == pytest.approx(6.65, abs=0.02)


# --- The audit's outputs ------------------------------------------------------

def _git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


def test_no_stored_result_skips_a_violation():
    files = [f for f in ROOT.glob("audit_*.csv") if f.name != "audit_corrections.csv"]
    assert {f.stem for f in files} >= {"audit_sweep", "audit_siting", "audit_hunt", "audit_capbank",
                                       "audit_voltvar", "audit_regulator"}
    for f in files:
        a = pd.read_csv(f)
        assert not a.skipped_violation.astype(bool).any(), f.name
        assert not a.replica_mismatch.astype(bool).any(), f.name


def test_the_correction_changed_two_cells_of_the_preregistered_data_and_nothing_else():
    """siting_sweep.csv as first committed, against the corrected file: exactly
    one line differs, and only in the two cells the correction log names."""
    if _git("rev-parse", "--git-dir").returncode != 0:
        pytest.skip("not a git checkout")
    first = _git("log", "--diff-filter=A", "--format=%H", "--", "siting_sweep.csv").stdout.split()
    if not first:
        pytest.skip("history not available")
    old = _git("show", f"{first[-1]}:hc-sweep/siting_sweep.csv").stdout.splitlines()
    new = (ROOT / "siting_sweep.csv").read_text().splitlines()
    assert len(old) == len(new)
    diffs = [(a, b) for a, b in zip(old, new) if a != b]
    assert len(diffs) == 1
    header = new[0].split(",")
    changed = {header[i] for i, (x, y) in enumerate(zip(diffs[0][0].split(","), diffs[0][1].split(","))) if x != y}
    log = pd.read_csv(ROOT / "audit_corrections.csv")
    assert changed == set(log[log.file == "siting_sweep.csv"].column)


def test_every_correction_is_what_the_fixed_code_produces():
    from hcsweep.hosting import hosting_capacity
    from hcsweep.siting import der_buses
    runner = _load("run_siting")
    log = pd.read_csv(ROOT / "audit_corrections.csv")
    sit = pd.read_csv(ROOT / "siting_sweep.csv")
    for (tag, d, cfg), _ in log[log.file == "siting_sweep.csv"].groupby(["tag", "draw_index", "config"]):
        spec = dict((int(r.draw_index), s) for r, s in runner.replay(tag))[int(d)]
        res = hosting_capacity(spec, der_buses=der_buses(spec, cfg))
        row = sit[(sit.tag == tag) & (sit.draw_index == d)].iloc[0]
        assert row[f"hc_{cfg}_mw"] == pytest.approx(res.hosting_mw, abs=1e-12)
        assert row[f"binding_{cfg}"] == res.binding
