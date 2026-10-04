"""Tests for the supplemental-review minimum-load screen (FINDINGS claim 7)."""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hcsweep.feeder import FeederSpec
from hcsweep.hosting import hosting_capacity
from hcsweep.supplemental import (
    fast_track_to_minimum_load,
    minimum_load_allowance,
    section_factor,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def sup():
    return pd.read_csv(ROOT / "supplemental_capbank.csv")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_section_factor_is_one_for_uniform_load_and_tighter_when_head_weighted():
    assert section_factor(FeederSpec(taper=0.0)) == pytest.approx(1.0)
    assert section_factor(FeederSpec(taper=1.5)) < 0.8


def test_ratio_conversion_matches_the_two_allowances():
    s = FeederSpec(min_daytime_load_frac=0.4)
    hc = hosting_capacity(s)
    direct = hc.hosting_mw / minimum_load_allowance(s)
    assert fast_track_to_minimum_load(hc.ratio, 0.4) == pytest.approx(direct, rel=1e-9)


def test_screen_holds_without_a_fixed_bank(sup):
    ok = sup[~sup.misapplied_fixed.astype(bool)]
    for col in ("ml_base", "ml_sec_base", "ml_voltage", "ml_sec_voltage"):
        assert (ok[col] >= 1.0).all(), col
    pop = pd.concat([pd.read_csv(ROOT / "sweep_regulated.csv"),
                     pd.read_csv(ROOT / "sweep_explicit.csv")])
    assert (pop.hosting_mw / pop.reverse_power_mw >= 1.0).all()


def test_directed_search_floor_reproduces_and_stays_above_one():
    h = pd.read_csv(ROOT / "supplemental_hunt.csv")
    best = h.loc[h.min_ratio.idxmin()]
    assert 1.0 <= best.min_ratio < 1.1
    keys = ("ltc_setpoint_pu", "taper", "min_daytime_load_frac", "length_km",
            "peak_load_mw", "r_ohm_per_km", "max_i_ka")
    spec = FeederSpec(n_buses=int(best.n_buses), sc_mva=best.sc_mva,
                      x_ohm_per_km=best.x_ohm_per_km,
                      **{k: float(best[k]) for k in keys})
    r = hosting_capacity(spec, tol_mw=0.02).hosting_mw / minimum_load_allowance(spec)
    assert r == pytest.approx(best.min_ratio, abs=1e-6)


def test_fixed_bank_breaks_it_more_often_than_fast_track(sup):
    cb = pd.read_csv(ROOT / "capbank_sweep.csv")
    ok_cb = cb[~cb.misapplied_fixed.astype(bool)]
    ok = sup[~sup.misapplied_fixed.astype(bool)]
    fast_track = int((ok_cb.ratio_fixed < 1).sum())
    assert int((ok.ml_fixed < 1).sum()) > 2 * fast_track
    assert int((ok.ml_sec_fixed < 1).sum()) > fast_track


def test_line_section_reading_reduces_but_does_not_remove_failures(sup):
    ok = sup[~sup.misapplied_fixed.astype(bool)]
    feeder, section = int((ok.ml_fixed < 1).sum()), int((ok.ml_sec_fixed < 1).sum())
    assert 0 < section < feeder
    assert int((ok[ok.headroom_fixed_pu >= 0.015].ml_sec_fixed < 1).sum()) == 0


def test_results_file_is_what_the_code_produces(sup):
    fresh = _load("run_supplemental").per_feeder()
    for col in ("section_factor", "ml_base", "ml_fixed", "ml_sec_fixed", "ml_sec_voltage"):
        a, b = fresh[col].to_numpy(), sup[col].to_numpy()
        both = np.isfinite(a) & np.isfinite(b)
        assert np.array_equal(np.isfinite(a), np.isfinite(b)), col
        assert np.allclose(a[both], b[both], atol=1e-6), col


def test_the_two_margin_tables_are_checked_independently():
    """Both tables have a 'none' row; a shared parse let one overwrite the other."""
    cc = _load("check_claims")
    vals = cc.compute()
    text = (ROOT / "FINDINGS.md").read_text()
    assert cc.check_margin_table(text, vals) == []
    broken = text.replace("| none | 82 | 16 |", "| none | 82 | 9 |")
    assert broken != text
    fails = cc.check_margin_table(broken, vals)
    assert fails and all("supplemental" in f for f in fails)


# ---- claim 7's own falsifier: sectionalizer arrangements ------------------


def test_general_section_factor_reproduces_the_midpoint_case():
    from hcsweep.supplemental import sectioned_factor

    for taper in (0.0, 0.4, 0.9, 1.5):
        s = FeederSpec(taper=taper)
        assert sectioned_factor(s, [0.5]) == pytest.approx(section_factor(s), abs=1e-12)


def test_the_tail_section_always_binds():
    """Adding an upstream device cannot tighten the screen; only the last one can."""
    from hcsweep.supplemental import sectioned_factor

    for taper in (0.3, 0.9, 1.5):
        s = FeederSpec(taper=taper)
        assert sectioned_factor(s, [1 / 3, 2 / 3]) == pytest.approx(sectioned_factor(s, [2 / 3]))
        assert sectioned_factor(s, [0.75]) < sectioned_factor(s, [0.5])


def test_uniform_load_is_never_tightened_and_empty_sections_constrain_nothing():
    from hcsweep.supplemental import sectioned_factor

    assert sectioned_factor(FeederSpec(taper=0.0), [0.25, 0.5, 0.75]) == pytest.approx(1.0)
    # A device so near the end that no load bus lies downstream is degenerate.
    assert sectioned_factor(FeederSpec(taper=1.5, n_buses=8), [0.99]) == pytest.approx(1.0)


def test_no_sectionalizer_arrangement_removes_the_failures():
    t = pd.read_csv(ROOT / "supplemental_sectionalizers.csv")
    for sample, floor in (("original", 10), ("holdout", 8)):
        sub = t[t["sample"] == sample]
        assert sub.permissive.min() >= floor, sample
        none = int(sub[sub.config == "none"].permissive.iloc[0])
        assert (sub.permissive <= none).all(), sample  # devices only ever tighten


def test_sectionalizer_results_file_is_what_the_code_produces():
    fresh = _load("run_supplemental").sectionalizer_table()
    saved = pd.read_csv(ROOT / "supplemental_sectionalizers.csv")
    assert list(fresh.permissive) == list(saved.permissive)
    assert np.allclose(fresh.median_factor, saved.median_factor, atol=1e-6)


def test_sectionalizer_table_check_catches_a_wrong_cell():
    cc = _load("check_claims")
    vals = cc.compute()
    text = (ROOT / "FINDINGS.md").read_text()
    assert cc.check_sectionalizer_table(text, vals) == []
    broken = text.replace("| two at 1/3 and 2/3 | 12 | 8 |", "| two at 1/3 and 2/3 | 9 | 8 |")
    assert broken != text
    assert any("two at 1/3 and 2/3" in f for f in cc.check_sectionalizer_table(broken, vals))
