"""Tests for the hosting-capacity screen sweep.

The load-bearing ones are `test_sc_mva_does_nothing_in_power_flow` (the
modeling trap that motivated this whole build),
`test_ratio_has_peak_load_in_its_denominator` (the confound the archetypes
hid), and `test_stiffness_effect_survives_controlling_for_load` (the claim
under test, which held).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hcsweep.controlled import (
    BASE,
    decompose,
    load_at_fixed_stiffness,
    partial_correlation,
    sweep_one,
)
from hcsweep.feeder import (
    V_MAX_PU,
    V_MIN_PU,
    FeederSpec,
    baseline_feasible,
    build_feeder,
    run,
)
from hcsweep.hosting import (
    FAST_TRACK_FRACTION,
    fast_track_limit,
    hosting_capacity,
    reverse_power_limit,
)
from hcsweep.sweep import RANGES, sample_spec, trend_stats

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def sweeps():
    frames = {}
    for tag in ("regulated", "explicit"):
        path = ROOT / f"sweep_{tag}.csv"
        if not path.exists():
            pytest.skip(f"{path.name} not generated; run tools/run_sweep.py")
        frames[tag] = pd.read_csv(path)
    return frames


# ---- the modeling trap ---------------------------------------------------


def test_sc_mva_does_nothing_in_power_flow():
    """pandapower's ext_grid ignores s_sc_max_mva in runpp.

    It is a short-circuit parameter. A hosting-capacity model that sets it and
    expects source strength to matter is silently varying nothing, which is
    what motivated splitting stiffness into its parts.
    """
    results = []
    for sc in (50.0, 600.0):
        net, _ = build_feeder(FeederSpec(sc_mva=sc), load_scale=0.35)
        assert run(net)
        results.append((net.res_bus.vm_pu.min(), net.res_bus.vm_pu.max()))
    assert results[0] == pytest.approx(results[1], abs=1e-12)


def test_explicit_source_impedance_makes_sc_mva_matter():
    weak = hosting_capacity(FeederSpec(sc_mva=60, explicit_source_impedance=True))
    strong = hosting_capacity(FeederSpec(sc_mva=600, explicit_source_impedance=True))
    assert strong.hosting_mw > weak.hosting_mw
    assert strong.hosting_mw / weak.hosting_mw > 1.1


def test_source_strength_effect_is_smaller_than_length_effect():
    """Even modeled explicitly, source strength is the weaker lever.

    Compared as hosting-capacity spread across each parameter's feasible range,
    since the two sweeps keep different numbers of points after the baseline
    gate and a fold-change between endpoints would not be comparable.
    """
    src = sweep_one("sc_mva", np.linspace(60, 600, 6),
                    explicit_source_impedance=True)
    length = sweep_one("length_km", np.linspace(2, 16, 6),
                       explicit_source_impedance=True)
    assert len(src) >= 3 and len(length) >= 3, (len(src), len(length))

    def spread(df):
        hc = df["hosting_mw"].to_numpy()
        return hc.max() / hc.min()

    assert spread(length) > spread(src)


# ---- feeder validity -----------------------------------------------------


def test_baseline_gate_rejects_undervoltage():
    bad = FeederSpec(length_km=22, sc_mva=50, peak_load_mw=14,
                     r_ohm_per_km=0.34, x_ohm_per_km=0.45, ltc_setpoint_pu=1.015)
    ok, why = baseline_feasible(bad)
    # Nonconvergence is also a valid rejection: an overloaded feeder can fail
    # to solve before it reports a voltage number.
    assert not ok
    assert any(w in why for w in ("undervoltage", "overload", "converge")), why


def test_baseline_gate_accepts_a_reasonable_feeder():
    ok, why = baseline_feasible(FeederSpec(**BASE))
    assert ok, why


def test_rejection_rate_is_substantial():
    """Most of the stated parameter box is not physically realizable.

    If this ever drops near zero the ranges have gone slack and the sweep is
    no longer sampling a realistic feeder population.
    """
    rng = np.random.default_rng(3)
    ok = sum(baseline_feasible(sample_spec(rng))[0] for _ in range(40))
    assert 0.15 < ok / 40 < 0.80


def test_spec_validation_rejects_degenerate_input():
    with pytest.raises(ValueError):
        FeederSpec(n_buses=1)
    with pytest.raises(ValueError):
        FeederSpec(peak_load_mw=0.0)


def test_load_profile_sums_to_peak():
    spec = FeederSpec(peak_load_mw=7.5, taper=1.2)
    assert spec.load_profile().sum() == pytest.approx(7.5)


def test_taper_concentrates_load_at_the_head():
    flat = FeederSpec(taper=0.0).load_profile()
    tapered = FeederSpec(taper=1.5).load_profile()
    assert tapered[0] > flat[0]
    assert tapered[-1] < flat[-1]


# ---- hosting capacity ----------------------------------------------------


def test_hosting_capacity_is_a_real_boundary():
    """Just below the solved capacity is feasible; well above it is not."""
    spec = FeederSpec(**BASE)
    res = hosting_capacity(spec)
    import pandapower as pp

    for scale, expect_ok in ((0.95, True), (1.30, False)):
        net, buses = build_feeder(spec, load_scale=spec.min_daytime_load_frac)
        share = res.hosting_mw * scale / (spec.n_buses - 1)
        for i in range(1, spec.n_buses):
            pp.create_sgen(net, buses[i], p_mw=share, q_mvar=0.0)
        assert run(net)
        within = bool(
            net.res_bus.vm_pu.max() <= V_MAX_PU + 1e-6
            and net.res_line.loading_percent.max() <= 100.0 + 1e-6
        )
        assert within == expect_ok, f"scale={scale}"


def test_binding_constraint_is_reported():
    res = hosting_capacity(FeederSpec(**BASE))
    assert res.binding in {"voltage", "thermal"}


def test_fast_track_is_fifteen_percent_of_peak():
    spec = FeederSpec(peak_load_mw=8.0)
    assert fast_track_limit(spec) == pytest.approx(0.15 * 8.0)
    assert FAST_TRACK_FRACTION == 0.15


def test_reverse_power_limit_is_reported_separately():
    """Kept out of the headline number, the same call track 2 made.

    On a radial feeder the substation reverse-power criterion collapses to
    minimum daytime load, a property of the load profile rather than of the
    feeder, so bundling it would hide the voltage and thermal behaviour.
    """
    spec = FeederSpec(**BASE)
    res = hosting_capacity(spec)
    assert res.reverse_power_mw == pytest.approx(
        spec.min_daytime_load_frac * spec.peak_load_mw
    )
    assert res.hosting_mw != pytest.approx(res.reverse_power_mw)


def test_capacity_is_evaluated_at_minimum_daytime_load():
    """Overvoltage binds when load is lowest, so peak-load evaluation is wrong."""
    spec = FeederSpec(**BASE)
    at_min = hosting_capacity(spec).hosting_mw
    at_peak = hosting_capacity(spec, load_scale=1.0).hosting_mw
    assert at_peak > at_min


# ---- the confound --------------------------------------------------------


def test_ratio_has_peak_load_in_its_denominator():
    """Load moves the ratio mostly by arithmetic, not by physics.

    Holding the electrical feeder fixed and raising peak load, hosting capacity
    RISES (more load absorbs more DER) while the ratio FALLS, because the 15%
    allowance grows faster. The archetypes could not separate these because
    'urban' meant stiff and heavily loaded at once.
    """
    df = load_at_fixed_stiffness()
    d = decompose(df)
    assert d["corr_hosting_mw"] > 0.9
    assert d["corr_ratio"] < -0.7


def test_stiffness_effect_survives_controlling_for_load(sweeps):
    """The claim under test. It held, and strengthened under control."""
    for tag, df in sweeps.items():
        raw = np.corrcoef(df["end_z_ohm"], df["ratio"])[0, 1]
        partial = partial_correlation(df, "end_z_ohm", "ratio", "peak_load_mw")
        assert raw < -0.25, tag
        assert partial < raw, tag  # controlling for load strengthens it
        assert partial < -0.45, tag


def test_line_impedance_not_source_impedance_drives_the_trend(sweeps):
    for tag, df in sweeps.items():
        line = partial_correlation(df, "line_z_ohm", "ratio", "peak_load_mw")
        source = partial_correlation(df, "source_z_ohm", "ratio", "peak_load_mw")
        assert line < -0.45, tag
        assert abs(source) < 0.15, tag


# ---- sweep results -------------------------------------------------------


def test_screen_is_conservative_in_every_sampled_feeder(sweeps):
    for tag, df in sweeps.items():
        assert (df["ratio"] > 1.0).all(), tag
        assert trend_stats(df)["frac_screen_conservative"] == 1.0, tag


def test_population_range_is_wider_than_three_archetypes(sweeps):
    """Three feeders understated the spread by roughly half."""
    df = sweeps["regulated"]
    assert df["ratio"].min() < 3.0
    assert df["ratio"].max() > 30.0


def test_voltage_binds_far_more_often_than_thermal(sweeps):
    for tag, df in sweeps.items():
        stats = trend_stats(df)
        assert stats["frac_binding_voltage"] > 0.8, tag


def test_adversarial_minimum_is_below_the_random_minimum():
    """Directed search beat random sampling, which is why it was worth running."""
    path = ROOT / "hunt_minimum.csv"
    if not path.exists():
        pytest.skip("hunt_minimum.csv not generated")
    hunted = pd.read_csv(path)["ratio"].iloc[0]
    sampled = pd.read_csv(ROOT / "sweep_regulated.csv")["ratio"].min()
    assert hunted < sampled
    assert hunted > 1.0  # but still no counterexample


def test_no_counterexample_claim_is_scoped_to_the_box():
    """The search only covers RANGES; the claim must not outrun it."""
    assert set(RANGES) == {
        "length_km", "sc_mva", "peak_load_mw", "r_ohm_per_km", "x_ohm_per_km",
        "max_i_ka", "min_daytime_load_frac", "ltc_setpoint_pu", "taper",
    }


# ---- the README guard -----------------------------------------------------


def test_readme_claims_match_the_code():
    """The prose is checked by the suite, not only by a script."""
    import os
    import subprocess

    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "check_claims.py")],
        capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_the_guard_rejects_an_overclaimed_readme(tmp_path):
    """A guard that cannot fail is decoration.

    Overstating the bounded null result into a proof must be caught.
    """
    import os
    import subprocess

    broken = (ROOT / "README.md").read_text()
    broken += "\n\nThis proves the screen is always conservative.\n"
    bad = tmp_path / "README.md"
    bad.write_text(broken)

    script = tmp_path / "check_claims.py"
    src = (ROOT / "tools" / "check_claims.py").read_text()
    src = src.replace(
        "ROOT = Path(__file__).resolve().parents[1]", f'ROOT = Path(r"{ROOT}")'
    ).replace('README = ROOT / "README.md"', f'README = Path(r"{bad}")')
    script.write_text(src)

    proc = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )
    assert proc.returncode != 0
    assert "overclaim" in proc.stdout
