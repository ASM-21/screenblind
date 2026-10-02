"""Tests for the capacitor-bank extension (FINDINGS claim 6).

The load-bearing ones are `test_a_fixed_bank_makes_the_screen_permissive`
(the counterexample itself), `test_every_counterexample_has_under_one_percent_headroom`
(the condition they share), and `test_misapplied_banks_are_excluded_not_scored`
(the gate that keeps an artifact out of the count).
"""

from __future__ import annotations

import importlib.util
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pandapower as pp
import pytest

from hcsweep.capbank import (
    CapBank,
    hosting_capacity_capbank,
    light_load_overvoltage_without_der,
)
from hcsweep.feeder import FeederSpec, build_feeder, run
from hcsweep.hosting import hosting_capacity

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def adversarial():
    h = pd.read_csv(ROOT / "hunt_minimum.csv").iloc[0]
    return FeederSpec(
        n_buses=int(h.n_buses), length_km=h.length_km, sc_mva=h.sc_mva,
        peak_load_mw=h.peak_load_mw, r_ohm_per_km=0.34, x_ohm_per_km=0.45,
        max_i_ka=0.20, min_daytime_load_frac=0.20, ltc_setpoint_pu=1.05, taper=1.5,
    )


@pytest.fixture(scope="module")
def sweep():
    return pd.read_csv(ROOT / "capbank_sweep.csv")


def test_negative_q_mvar_is_a_capacitor():
    """Pinned because a backwards sign would model an inductor and look fine."""
    v = {}
    for q in (0.0, -1.0):
        net, buses = build_feeder(FeederSpec(length_km=12), load_scale=0.35)
        if q:
            pp.create_shunt(net, buses[8], q_mvar=q, p_mw=0.0)
        assert run(net)
        v[q] = float(net.res_bus.vm_pu.iloc[8])
    assert v[-1.0] > v[0.0]


def test_a_fixed_bank_makes_the_screen_permissive(adversarial):
    assert hosting_capacity(adversarial).ratio > 1.0
    fixed = hosting_capacity_capbank(adversarial, CapBank(kvar_frac=0.3, mode="fixed"))
    assert not fixed["misapplied"]
    assert fixed["ratio"] < 1.0


def test_the_same_feeder_recovers_with_a_lower_substation_setpoint(adversarial):
    """The counterexample needs the setpoint near the top of the ANSI band."""
    s = replace(adversarial, ltc_setpoint_pu=1.045)
    assert hosting_capacity_capbank(s, CapBank(kvar_frac=0.3, mode="fixed"))["ratio"] > 1.0


def test_voltage_control_removes_the_effect(adversarial):
    base = hosting_capacity(adversarial).ratio
    volt = hosting_capacity_capbank(adversarial, CapBank(kvar_frac=0.3, mode="voltage"))
    assert volt["ratio"] == pytest.approx(base, rel=0.02)


def test_misapplied_banks_are_excluded_not_scored(adversarial):
    """A bank that overvolts with no solar would score zero for a non-solar reason."""
    big = CapBank(kvar_frac=1.0, mode="fixed")
    assert light_load_overvoltage_without_der(adversarial, big)
    row = hosting_capacity_capbank(adversarial, big)
    assert row["misapplied"] and row["binding"] == "misapplied-bank"
    assert row["ratio"] != row["ratio"]  # NaN, never 0


def test_every_counterexample_has_under_one_percent_headroom(sweep):
    scored = sweep[~sweep.misapplied_fixed.astype(bool)]
    ce = scored[scored.ratio_fixed < 1.0]
    assert len(ce) >= 1
    assert (ce.headroom_fixed_pu < 0.01).all()
    margin = scored[scored.headroom_fixed_pu >= 0.01]
    assert (margin.ratio_fixed >= 1.0).all()


def test_voltage_controlled_banks_never_produce_a_counterexample(sweep):
    assert (sweep.ratio_voltage >= 1.0).all()
    assert not sweep.misapplied_voltage.astype(bool).any()


def test_the_margin_table_check_catches_a_wrong_cell():
    spec = importlib.util.spec_from_file_location("cc", ROOT / "tools" / "check_claims.py")
    cc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cc)
    vals = cc.compute()
    text = (ROOT / "FINDINGS.md").read_text()
    assert cc.check_margin_table(text, vals) == []
    broken = text.replace("| 1% | 54 | 0 |", "| 1% | 54 | 2 |")
    assert broken != text
    assert any("1%" in f for f in cc.check_margin_table(broken, vals))
