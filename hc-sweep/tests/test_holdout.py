"""Tests for the pre-registered out-of-sample holdout (docs/PREREGISTRATION.md)."""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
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
def holdout():
    cb = pd.read_csv(ROOT / "capbank_holdout.csv")
    sp = pd.read_csv(ROOT / "supplemental_holdout.csv")
    return cb[~cb.misapplied_fixed.astype(bool)], sp[~sp.misapplied_fixed.astype(bool)]


def _git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


def test_predictions_were_committed_before_the_holdout_data():
    """'Pre-registered' is checkable: the prediction commit must be an ancestor."""
    if _git("rev-parse", "--git-dir").returncode != 0:
        pytest.skip("not a git checkout")
    first = lambda path: _git("log", "--diff-filter=A", "--format=%H", "--", path).stdout.split()
    prereg, data = first("docs/PREREGISTRATION.md"), first("capbank_holdout.csv")
    if not prereg or not data:
        pytest.skip("history not available (shallow clone?)")
    assert prereg[-1] != data[-1]
    assert _git("merge-base", "--is-ancestor", prereg[-1], data[-1]).returncode == 0


def test_headroom_tool_reproduces_both_committed_columns():
    ah = _load("add_headroom")
    for name, seed in (("capbank_sweep.csv", 59), ("capbank_holdout.csv", 61)):
        frame = pd.read_csv(ROOT / name)
        fresh = ah.compute(frame, seed).to_numpy()
        assert np.allclose(fresh, frame.headroom_fixed_pu.to_numpy(), atol=1e-12), name


def test_holdout_results_file_is_what_the_code_produces():
    fresh = _load("run_supplemental").per_feeder("capbank_holdout.csv", 61)
    saved = pd.read_csv(ROOT / "supplemental_holdout.csv")
    for col in ("ml_sec_fixed", "section_factor", "headroom_fixed_pu"):
        a, b = fresh[col].to_numpy(), saved[col].to_numpy()
        ok = np.isfinite(a) & np.isfinite(b)
        assert np.array_equal(np.isfinite(a), np.isfinite(b)), col
        assert np.allclose(a[ok], b[ok], atol=1e-6), col


def test_p1_no_fast_track_counterexample_at_one_percent(holdout):
    ok, _ = holdout
    assert len(ok[(ok.headroom_fixed_pu >= 0.01) & (ok.ratio_fixed < 1)]) == 0


def test_p2_no_minimum_load_counterexample_at_one_and_a_half_percent(holdout):
    _, so = holdout
    assert len(so[(so.headroom_fixed_pu >= 0.015) & (so.ml_sec_fixed < 1)]) == 0


def test_p2_held_narrowly_and_the_findings_say_so(holdout):
    """The worst counterexample sits within 0.05 points of the cutoff."""
    _, so = holdout
    worst = so[so.ml_sec_fixed < 1].headroom_fixed_pu.max()
    assert 0.0145 < worst < 0.015
    assert "not as a line with" in (ROOT / "FINDINGS.md").read_text().replace("\n", " ")


def test_p3_minimum_load_failures_outnumber_fast_track(holdout):
    ok, so = holdout
    assert (so.ml_sec_fixed < 1).sum() > (ok.ratio_fixed < 1).sum()


def test_voltage_controlled_banks_again_produce_no_counterexample(holdout):
    ok, so = holdout
    assert (ok.ratio_voltage >= 1).all() and (so.ml_sec_voltage >= 1).all()


def test_number_parser_does_not_read_a_lone_comma():
    """Regression: '-?[\\d,]+' matched the comma in 'too, 5 of 55' and crashed."""
    src = (ROOT / "tools" / "check_claims.py").read_text()
    assert r'"-?[\d,]+' not in src
    assert re.findall(r"-?\d[\d,]*\.?\d*", "too, 5 of 55")[0] == "5"
