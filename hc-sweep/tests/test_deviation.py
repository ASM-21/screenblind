"""Tests for the voltage-deviation criteria (claim 9; docs/PREREGISTRATION-DEVIATION.md).

Everything above the results section runs on hand-built specs only, as the
pre-registration states.
"""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hcsweep.deviation import (
    PRIMARY_DEVIATION,
    REGULATOR_DEVIATION_FRACTION,
    deviation_hosting,
    deviation_path,
    deviation_stats,
    first_crossing,
)
from hcsweep.feeder import FeederSpec
from hcsweep.regulator import Regulator

ROOT = Path(__file__).resolve().parents[1]


def test_thresholds_are_the_new_york_drive_values():
    assert PRIMARY_DEVIATION == 0.03
    assert REGULATOR_DEVIATION_FRACTION == 0.5
    assert REGULATOR_DEVIATION_FRACTION * Regulator().bandwidth_pu == pytest.approx(0.00625)


def test_first_crossing_finds_the_first_violation():
    assert first_crossing(lambda p: p, 2.0, 10.0) == pytest.approx(2.0, abs=0.006)
    assert first_crossing(lambda p: 0.0, 1.0, 3.0) == 3.0          # never crosses
    # A violation that clears again later is still the answer: first, not last.
    bump = lambda p: 2.0 if 4.0 < p < 5.0 else 0.0
    assert first_crossing(bump, 1.0, 10.0, steps=48) == pytest.approx(4.0, abs=0.006)
    # An unsolvable size counts as a violation.
    assert first_crossing(lambda p: float("inf") if p > 6 else 0.0, 1.0, 10.0) == pytest.approx(6.0, abs=0.006)


def test_deviation_is_zero_without_generation():
    f = deviation_path(FeederSpec(), Regulator())
    primary, reg = f(0.0)
    assert primary == pytest.approx(0.0, abs=1e-12) and reg == pytest.approx(0.0, abs=1e-12)


def test_taps_are_held_while_the_step_is_measured():
    """The criterion is the step before any tap moves. A deviation path that
    let the regulator act would measure nothing."""
    import hcsweep.deviation as dev
    from hcsweep.regulator import pre_der_tap
    spec, reg = FeederSpec(length_km=16), Regulator()
    captured = {}
    orig = dev.build_feeder_with_regulator

    def spy(*a, **k):
        net, buses, rb = orig(*a, **k)
        captured["net"] = net
        return net, buses, rb

    dev.build_feeder_with_regulator = spy
    try:
        f = deviation_path(spec, reg)
        f(3.0)
    finally:
        dev.build_feeder_with_regulator = orig
    assert int(captured["net"].trafo.tap_pos.iloc[0]) == pre_der_tap(spec, reg)


def test_regulator_step_is_what_the_registration_says_of_the_estimate():
    """The registration's estimate, P r (3L/8) / V^2 for uniformly spread
    generation and a mid-trunk regulator, is stated to run low by about 18% on
    this feeder (bus discreteness, tap ratio, reduced losses). Check exactly
    that: never above the measured step, and within 25% of it."""
    spec = FeederSpec(length_km=16, n_buses=13)
    f = deviation_path(spec, Regulator())
    p = 0.5
    linear = p * spec.r_ohm_per_km * (3 * spec.length_km / 8) / spec.vn_kv**2
    measured = f(p)[1]
    assert linear <= measured <= 1.25 * linear
    assert measured / linear == pytest.approx(1.18, abs=0.02)


def test_deviation_hosting_never_exceeds_its_search_bound():
    spec = FeederSpec(length_km=16)
    out = deviation_hosting(spec, 2.0, Regulator())
    assert 0 <= out["regulator_dev_mw"] <= 2.0 and 0 <= out["primary_dev_mw"] <= 2.0


def test_deviation_stats_scores_a_constructed_frame():
    reg = pd.DataFrame({
        "sample": "regulated", "fast_track_mw": [1.0, 1.0, 1.0, 1.0],
        "bi_hosting_mw": [5.0, 5.0, 5.0, 0.8], "regulator_dev_mw": [0.5, 2.0, 0.9, 5.0],
        "reg_primary_dev_mw": [3.0, 3.0, 3.0, 3.0],
        "feasible_without_regulator": [True, True, False, True],
        "plain_hosting_mw": [4.0, 4.0, np.nan, 4.0], "plain_primary_dev_mw": [2.0, 0.5, np.nan, 3.0],
    })
    c1 = pd.DataFrame({"sample": "claim1", "c1_fast_track_mw": [1.0, 1.0],
                       "c1_hosting_mw": [5.0, 5.0], "c1_primary_dev_mw": [4.0, 9.0]})
    st = deviation_stats(pd.concat([reg, c1], ignore_index=True))
    assert st["reg_n"] == 4 and st["reg_regdev_permissive"] == 3   # 0.5, 0.9 and the 0.8 bound
    assert st["reg_regdev_binds"] == 3                              # 0.5, 2.0 and 0.9 sit under 5.0
    assert st["plain_n"] == 3 and st["plain_primary_permissive"] == 1
    assert st["c1_n"] == 2 and st["c1_primary_permissive"] == 0 and st["c1_primary_binds"] == 1


# --- Pre-registration discipline ----------------------------------------------

def _git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


def _first_commit(path):
    return _git("log", "--diff-filter=A", "--format=%H", "--", path).stdout.split()


def test_deviation_predictions_were_committed_before_the_data():
    if _git("rev-parse", "--git-dir").returncode != 0:
        pytest.skip("not a git checkout")
    prereg, data = _first_commit("docs/PREREGISTRATION-DEVIATION.md"), _first_commit("deviation_sweep.csv")
    if not prereg or not data:
        pytest.skip("not committed yet, or history not available")
    assert prereg[-1] != data[-1]
    assert _git("merge-base", "--is-ancestor", prereg[-1], data[-1]).returncode == 0


def _source(text, name):
    tree = ast.parse(text)
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name == name:
            return ast.get_source_segment(text, n)
        if isinstance(n, (ast.Assign, ast.AnnAssign)):
            targets = n.targets if isinstance(n, ast.Assign) else [n.target]
            if any(getattr(t, "id", None) == name for t in targets):
                return ast.get_source_segment(text, n)
    raise KeyError(name)


@pytest.mark.parametrize("path,names", [
    ("src/hcsweep/deviation.py", ["deviation_stats", "deviation_hosting", "deviation_path",
                                  "first_crossing", "PRIMARY_DEVIATION",
                                  "REGULATOR_DEVIATION_FRACTION", "STEPS", "REFINE_TOL_MW"]),
    ("tools/run_deviation.py", ["rows_regulated", "rows_claim1", "replay_regulated",
                                "REGULATOR_SEED"]),
])
def test_deviation_scoring_is_unchanged_since_registration(path, names):
    if _git("rev-parse", "--git-dir").returncode != 0:
        pytest.skip("not a git checkout")
    added = _first_commit("docs/PREREGISTRATION-DEVIATION.md")
    if not added:
        pytest.skip("not registered yet, or history not available")
    old = _git("show", f"{added[-1]}:hc-sweep/{path}")
    if old.returncode != 0:
        pytest.skip("history not available")
    now = (ROOT / path).read_text()
    for name in names:
        assert _source(now, name) == _source(old.stdout, name), name


def test_deviation_registration_is_append_only():
    if _git("rev-parse", "--git-dir").returncode != 0:
        pytest.skip("not a git checkout")
    added = _first_commit("docs/PREREGISTRATION-DEVIATION.md")
    if not added:
        pytest.skip("not registered yet")
    original = _git("show", f"{added[-1]}:hc-sweep/docs/PREREGISTRATION-DEVIATION.md").stdout
    assert (ROOT / "docs" / "PREREGISTRATION-DEVIATION.md").read_text().startswith(original)



# --- Results: the registered verdicts, and rows reproduced from code ----------

@pytest.fixture(scope="module")
def dev():
    return pd.read_csv(ROOT / "deviation_sweep.csv")


def _ratio(reg):
    return np.minimum(reg.bi_hosting_mw, reg.regulator_dev_mw) / reg.fast_track_mw


def test_p9_failed_low_and_the_findings_say_so(dev):
    reg = dev[dev["sample"] == "regulated"]
    frac = (_ratio(reg) < 1).mean()
    assert frac < 0.25
    text = " ".join((ROOT / "FINDINGS.md").read_text().split())
    assert "| 14 of 60 (23%) | **failed**, low |" in text


def test_p10_primary_deviation_never_makes_claim_one_permissive(dev):
    c1 = dev[dev["sample"] == "claim1"]
    assert len(c1) == 300
    assert (np.minimum(c1.c1_hosting_mw, c1.c1_primary_dev_mw) / c1.c1_fast_track_mw >= 1).all()


def test_p11_without_the_regulator_nothing_fails(dev):
    plain = dev[(dev["sample"] == "regulated") & dev.feasible_without_regulator.astype(bool)]
    assert len(plain) == 48
    assert (np.minimum(plain.plain_hosting_mw, plain.plain_primary_dev_mw) / plain.fast_track_mw >= 1).all()


def test_failures_concentrate_where_the_regulator_is_needed(dev):
    reg = dev[dev["sample"] == "regulated"]
    needs = ~reg.feasible_without_regulator.astype(bool)
    fail = _ratio(reg) < 1
    assert (fail & needs).sum() / needs.sum() > 0.8
    assert (fail & ~needs).sum() / (~needs).sum() < 0.1


def _regulated_specs():
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location("run_deviation", ROOT / "tools" / "run_deviation.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run_deviation"] = mod
    spec.loader.exec_module(mod)
    return mod.replay_regulated()


def test_regulated_row_is_what_the_code_produces(dev):
    """The most permissive regulated feeder, recomputed from its replayed spec."""
    reg = dev[dev["sample"] == "regulated"]
    row = reg.loc[_ratio(reg).idxmin()]
    spec = dict((int(r.draw_index), s) for r, s in _regulated_specs())[int(row.draw_index)]
    fresh = deviation_hosting(spec, float(row.bi_hosting_mw), Regulator())
    assert fresh["regulator_dev_mw"] == pytest.approx(float(row.regulator_dev_mw), abs=1e-9)
    assert fresh["primary_dev_mw"] == pytest.approx(float(row.reg_primary_dev_mw), abs=1e-9)
