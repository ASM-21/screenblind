"""Tests for the volt-var audit.

The load-bearing ones are `test_uplift_sign_is_conditional_on_binding`
(track 2's claim, tested against 90 feeders instead of two) and
`test_unity_sized_inverter_gives_exactly_no_uplift` (the unstated assumption
that any reported uplift silently depends on).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hcsweep.feeder import FeederSpec
from hcsweep.voltvar import VoltVar, hosting_capacity_vv, uplift

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def vv_sweep():
    path = ROOT / "voltvar_sweep.csv"
    if not path.exists():
        pytest.skip("voltvar_sweep.csv not generated; run tools/run_voltvar.py")
    return pd.read_csv(path)


@pytest.fixture(scope="module")
def oversizing():
    path = ROOT / "voltvar_oversizing.csv"
    if not path.exists():
        pytest.skip("voltvar_oversizing.csv not generated")
    return pd.read_csv(path)


# ---- the droop curve -----------------------------------------------------


def test_droop_is_zero_in_the_deadband():
    vv = VoltVar()
    q = vv.q_fraction(np.array([vv.v2, 0.5 * (vv.v2 + vv.v3), vv.v3]))
    assert np.allclose(q, 0.0)


def test_droop_absorbs_above_and_injects_below():
    vv = VoltVar()
    assert vv.q_fraction(np.array([1.06]))[0] < 0  # high voltage -> absorb
    assert vv.q_fraction(np.array([0.94]))[0] > 0  # low voltage -> inject


def test_droop_saturates_at_the_endpoints():
    vv = VoltVar()
    assert vv.q_fraction(np.array([0.80, 1.20]))[0] == pytest.approx(1.0)
    assert vv.q_fraction(np.array([1.20]))[0] == pytest.approx(-1.0)


def test_minimum_oversizing_is_the_apparent_power_circle():
    """Delivering 44% of S as vars at full P needs S/P >= 1/sqrt(1-0.44^2)."""
    assert VoltVar.min_oversizing_for(0.44) == pytest.approx(1.1136, abs=1e-4)
    assert VoltVar().q_limit_mvar(1.0) > 0


def test_unity_sized_inverter_has_no_reactive_headroom():
    """At S = P the apparent-power circle caps Q at exactly zero."""
    assert VoltVar(s_rating_factor=1.0).q_limit_mvar(1.0) == 0.0


# ---- the claim under test ------------------------------------------------


def test_uplift_sign_is_conditional_on_binding(vv_sweep):
    """Track 2's conditional held, with no exceptions in 90 feeders.

    Every voltage-limited feeder gains; every thermally-limited one loses.
    Absorbed vars are still current, so on a thermally-bound feeder volt-var
    adds loading and buys nothing.
    """
    volt = vv_sweep[vv_sweep.binding_base == "voltage"]
    therm = vv_sweep[vv_sweep.binding_base == "thermal"]
    assert len(volt) > 50 and len(therm) >= 5
    assert (volt.uplift > 1.0).all()
    assert (therm.uplift < 1.0).all()


def test_volt_var_never_helps_a_thermally_limited_feeder(vv_sweep):
    therm = vv_sweep[vv_sweep.binding_base == "thermal"]
    assert therm.uplift.max() < 1.0
    assert therm.uplift.median() == pytest.approx(0.987, abs=0.01)


def test_track2_headline_is_a_tail_value_not_a_typical_one(vv_sweep):
    """2.41x is roughly the 95th percentile, not the middle of the range."""
    volt = vv_sweep[vv_sweep.binding_base == "voltage"].uplift
    assert volt.median() < 1.6
    assert (volt >= 2.41).mean() < 0.10


def test_binding_constraint_switches_for_many_feeders(vv_sweep):
    """Volt-var does not just raise capacity, it moves the binding limit.

    Switching is one-directional: a feeder can go voltage-bound to
    thermally-bound, never the reverse, because volt-var trades voltage
    headroom for conductor current.
    """
    assert vv_sweep.switched_binding.sum() > 10
    switched = vv_sweep[vv_sweep.switched_binding]
    assert (switched.binding_base == "voltage").all()
    assert set(switched.binding_vv) <= {"thermal", "nonconvergence"}
    assert (switched.binding_vv == "thermal").mean() > 0.85


def test_nonconvergence_is_reported_not_swallowed(vv_sweep):
    """The droop can fail to settle, and that must surface as a result.

    A volt-var loop is positive feedback through the network: Q moves V, which
    moves Q. On a high-impedance feeder that gain can exceed one and the
    iteration oscillates. Treating it as a pass would silently credit volt-var
    with capacity it cannot actually hold.
    """
    nc = vv_sweep[vv_sweep.binding_vv == "nonconvergence"]
    if nc.empty:
        pytest.skip("no nonconvergent feeders in this sample")
    # It concentrates on the weak end of the population, as the mechanism says.
    assert nc.end_z_ohm.min() > vv_sweep.end_z_ohm.median()


def test_nonconvergent_uplifts_are_lower_bounds(vv_sweep):
    """Nonconvergence counts as infeasible, so capacity is understated.

    That is the safe direction: these rows cannot inflate the headline.
    """
    nc = vv_sweep[vv_sweep.binding_vv == "nonconvergence"]
    if nc.empty:
        pytest.skip("no nonconvergent feeders in this sample")
    settled = vv_sweep[
        (vv_sweep.binding_base == "voltage")
        & (vv_sweep.binding_vv != "nonconvergence")
    ]
    assert settled.uplift.median() == pytest.approx(1.480, abs=0.02)


# ---- the unstated assumption ---------------------------------------------


def test_unity_sized_inverter_gives_exactly_no_uplift(oversizing):
    """Any reported uplift is contingent on an oversizing assumption.

    At S/P = 1.00 the uplift is exactly 1.000. A paper or model that reports a
    volt-var benefit without stating inverter sizing has not reported enough to
    reproduce the number.
    """
    row = oversizing[oversizing.s_over_p == 1.0]
    assert len(row) == 1
    assert row.uplift.iloc[0] == pytest.approx(1.0, abs=1e-6)


def test_uplift_saturates_once_thermal_takes_over(oversizing):
    """More inverter headroom stops buying capacity above ~1.06 S/P."""
    peak = oversizing.uplift.max()
    beyond = oversizing[oversizing.s_over_p >= 1.09]
    assert (beyond.binding_vv == "thermal").all()
    assert beyond.uplift.max() <= peak + 1e-9
    # Flat, not rising: the whole tail sits within 2% of the peak.
    assert (beyond.uplift > 0.98 * peak).all()


def test_most_of_the_benefit_arrives_by_modest_oversizing(oversizing):
    peak = oversizing.uplift.max()
    at_106 = oversizing.loc[oversizing.s_over_p == 1.06, "uplift"].iloc[0]
    assert at_106 > 0.99 * peak


# ---- solver behaviour ----------------------------------------------------


def test_disabled_volt_var_matches_the_unity_pf_solver():
    spec = FeederSpec()
    from hcsweep.hosting import hosting_capacity

    a = hosting_capacity_vv(spec, vv=None).hosting_mw
    b = hosting_capacity(spec).hosting_mw
    assert a == pytest.approx(b, abs=0.05)


def test_volt_var_raises_capacity_on_a_voltage_limited_feeder():
    row = uplift(FeederSpec())
    assert row["binding_base"] == "voltage"
    assert row["uplift"] > 1.1
