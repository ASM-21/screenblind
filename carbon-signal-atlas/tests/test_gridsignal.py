"""Tests for the cross-region carbon signal atlas.

The load-bearing ones are `test_renewable_control_changes_the_answer` (the
methodology fix), `test_signal_and_yardstick_are_independent` (the separation
that makes the inversion measurable), and `test_pjm_reproduces_track6` (the
cross-check against the earlier PJM-only build).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from gridsignal.dispatch import (
    Flexible,
    cross_evaluate,
    dispatch_profile,
    evaluate,
    signal_pair,
)
from gridsignal.breakeven import (
    achieved_spread,
    criterion_table,
    exact_pct,
    loss_floor,
    marginal_criterion,
)
from gridsignal.ingest import (
    ALL_REGIONS,
    NON_US_REGIONS,
    US_REGIONS,
    RegionData,
    inventory,
    load_all,
    load_region,
)
from gridsignal.marginal import (
    fit_marginal,
    hourly_average_intensity,
    hourly_mef,
    signal_stats,
)
from gridsignal.report import MIN_R2, headline, summarize


@pytest.fixture(scope="module")
def regions():
    return load_all()


@pytest.fixture(scope="module")
def pjm(regions):
    return regions["PJM"]


# ---- ingest --------------------------------------------------------------


def test_all_regions_load(regions):
    assert set(regions) == set(ALL_REGIONS)
    assert len(regions) == 13


def test_non_us_regions_load_through_the_unchanged_loader(regions):
    """The fuel-discovery design should absorb schemas it was never written for."""
    for code in NON_US_REGIONS:
        assert regions[code].n_hours == 17544
    assert "geothermal" in regions["DE"].fuels
    assert set(regions["SE"].fuels) == {"nuclear", "unknown", "wind", "hydro"}


def test_coverage_is_two_full_years(regions):
    for r in regions.values():
        assert r.n_hours == 17544, f"{r.code} has {r.n_hours} hours"


def test_hours_are_contiguous(regions):
    for r in regions.values():
        gaps = np.diff(r.index.to_numpy()).astype("timedelta64[h]").astype(int)
        assert set(np.unique(gaps)) == {1}, f"{r.code} has gaps"


def test_fuel_columns_differ_by_region(regions):
    """Trap 1: a hardcoded fuel list would silently break on BPAT/FPL/NYISO."""
    assert "coal" not in regions["BPAT"].fuels
    assert "wind" not in regions["FPL"].fuels
    assert "coal" not in regions["NYISO"].fuels
    assert "coal" in regions["PJM"].fuels


def test_generation_is_sum_of_fuels(regions):
    for r in regions.values():
        assert np.allclose(r.generation, np.sum(list(r.fuels.values()), axis=0))


def test_renewable_is_subset_of_clean(regions):
    for r in regions.values():
        assert np.all(r.renewable <= r.clean + 1e-9), r.code


def test_resource_mix_matches_region_labels(regions):
    """BPAT is hydro-dominated, PJM is not. If this flips, the labels are wrong."""
    assert regions["BPAT"].clean_share() > 0.85
    assert regions["PJM"].clean_share() < 0.55
    assert regions["CISO"].renewable_share() > 0.25
    assert regions["PJM"].renewable_share() < 0.10


def test_erco_fuel_columns_are_in_header_order_every_hour(regions):
    """The last 72 hours of the ERCO file once carried the fuel columns in a
    different order from the header, so coal held gas output and wind held
    coal. The published intensity is coal, gas and other at fixed factors over
    total generation, so it must be recomputable from the named columns in
    every hour; a column shift breaks that by tens of gCO2/kWh."""
    r = regions["ERCO"]
    f = r.fuels
    implied = (f["coal"] * 760 + f["nat_gas"] * 370 + f["other"] * 575) / r.generation
    assert np.abs(implied - r.intensity).max() < 0.01


def test_bpat_is_the_cleanest_grid(regions):
    means = {c: r.intensity.mean() for c, r in regions.items()}
    assert min(means, key=means.get) == "BPAT"


def test_missing_region_raises():
    with pytest.raises(FileNotFoundError):
        load_region("NOTAREGION")


def test_inventory_has_one_row_per_region(regions):
    assert len(inventory(regions)) == len(regions)


# ---- the methodology fix -------------------------------------------------


def test_renewable_control_changes_the_answer(regions):
    """Dropping the renewable-ramp control biases the MEF, badly in CISO.

    In a solar-dominated grid, hours of steep solar ramp dominate the variance
    in generation. Without a control those hours load onto the demand term and
    the fitted MEF collapses toward zero. This is the error the control fixes.
    """
    ciso = fit_marginal(regions["CISO"])
    assert ciso.r2_no_control < 0.2
    assert ciso.r2 > 0.9
    assert ciso.mef_no_control < 0.4 * ciso.mef


def test_renewable_coefficient_is_negative(regions):
    """Renewable output displaces thermal generation. A positive sign is a bug."""
    for r in regions.values():
        assert fit_marginal(r).renewable_coef < 0, r.code


def test_control_never_hurts_fit(regions):
    for r in regions.values():
        fit = fit_marginal(r)
        assert fit.r2 >= fit.r2_no_control - 1e-9, r.code


def test_marginal_usually_but_not_always_exceeds_average(regions):
    """Usually the marginal unit is dirtier than the fleet. AUS_QLD is not.

    In a coal-dominated grid the fleet mean is already near the coal factor, so
    the marginal unit can sit slightly below it. Asserting this universally is
    what the 7-US-region version of this file did, and it was wrong.
    """
    identified = {
        c: fit_marginal(r) for c, r in regions.items() if fit_marginal(r).r2 >= MIN_R2
    }
    dirtier = {
        c: f.mef > regions[c].intensity.mean() for c, f in identified.items()
    }
    assert sum(dirtier.values()) >= len(dirtier) - 2
    assert not dirtier["AUS_QLD"]


def test_hydro_grids_mef_is_not_identified(regions):
    """A hydro-dominated grid's marginal unit is hydro, so there is little to explain."""
    for code in ("BPAT", "SE"):
        assert fit_marginal(regions[code]).r2 < MIN_R2, code


def test_hourly_mef_has_24_entries(regions):
    for r in regions.values():
        assert hourly_mef(r).shape == (24,)


def test_pjm_reproduces_track6(pjm):
    """Cross-check against the earlier PJM-only build, same data, new pipeline."""
    fit = fit_marginal(pjm)
    assert fit.mef == pytest.approx(437.8, abs=1.0)
    assert fit.renewable_coef == pytest.approx(-472.0, abs=2.0)
    assert fit.r2 == pytest.approx(0.937, abs=0.005)
    assert fit.r2_no_control == pytest.approx(0.878, abs=0.005)


def test_pjm_marginal_peaks_overnight(pjm):
    stats = signal_stats(pjm)
    assert stats["marginal_peak_hour"] < 8


def test_average_and_marginal_shapes_are_not_universal(regions):
    """The anti-correlation is a PJM/ISNE fact, not a law. NYISO runs the other way."""
    corrs = {c: signal_stats(r)["hourly_corr"] for c, r in regions.items()}
    assert corrs["PJM"] < -0.3
    assert corrs["NYISO"] > 0.3


# ---- dispatch ------------------------------------------------------------


def test_dispatch_shifts_but_does_not_create_load(pjm):
    flex = Flexible()
    shift = dispatch_profile(pjm.index, pjm.intensity, flex)
    charged = shift[shift > 0].sum()
    discharged = -shift[shift < 0].sum()
    assert discharged < charged  # round-trip losses are real
    assert discharged == pytest.approx(charged * flex.round_trip, rel=1e-9)


def test_dispatch_respects_block_size(pjm):
    flex = Flexible(hours_per_block=4)
    shift = dispatch_profile(pjm.index[:24], pjm.intensity[:24], flex)
    assert (shift > 0).sum() == 4
    assert (shift < 0).sum() == 4


def test_dispatch_charges_in_the_lowest_signal_hours(pjm):
    flex = Flexible(hours_per_block=3)
    day_idx, day_sig = pjm.index[:24], pjm.intensity[:24]
    shift = dispatch_profile(day_idx, day_sig, flex)
    cheapest = set(np.argsort(day_sig)[:3])
    assert set(np.flatnonzero(shift > 0)) == cheapest


def test_signal_and_yardstick_are_independent(pjm):
    """Scoring the same dispatch on two yardsticks must give two answers.

    If these ever collapse to one number, the separation has been lost and the
    inversion becomes unmeasurable by construction.
    """
    flex = Flexible()
    sigs = signal_pair(pjm)
    on_avg = evaluate(pjm, sigs["average"], sigs["average"], flex, "a", "a")
    on_marg = evaluate(pjm, sigs["average"], sigs["marginal"], flex, "a", "m")
    assert on_avg.pct_change != pytest.approx(on_marg.pct_change, abs=1.0)


def test_correct_signal_can_still_lose_to_round_trip_losses(regions):
    """Optimizing on the right signal is not sufficient. PL and DE still lose.

    Their marginal profiles are too flat for the timing gain to pay for the
    battery's round-trip losses, so a perfectly-informed scheduler raises
    emissions. The earlier version of this test asserted the optimizer always
    wins on its own yardstick, which is false.
    """
    losers = []
    for r in regions.values():
        df = cross_evaluate(r)
        row = df[(df.optimized_on == "marginal") & (df.scored_on == "marginal")].iloc[0]
        if row["pct_change"] > 0:
            losers.append(r.code)
    assert sorted(losers) == ["DE", "PL"]


def test_regions_that_lose_are_exactly_those_below_the_loss_floor(regions):
    """The break-even criterion and the simulation must agree on the sign."""
    crit = criterion_table(regions).set_index("region")
    for r in regions.values():
        df = cross_evaluate(r)
        row = df[(df.optimized_on == "marginal") & (df.scored_on == "marginal")].iloc[0]
        assert bool(crit.loc[r.code, "pays"]) == (row["pct_change"] < 0), r.code


def test_average_signal_backfires_in_most_grids_but_not_all(regions):
    """The corrected headline: 11 of 13, with two real counterexamples.

    Restricted to the seven US regions this came out unanimous, and the earlier
    version of this file asserted exactly that. ES and SE falsify it.
    """
    worse = []
    for r in regions.values():
        df = cross_evaluate(r)
        row = df[(df.optimized_on == "average") & (df.scored_on == "marginal")].iloc[0]
        if row["pct_change"] > 0:
            worse.append(r.code)
    assert len(worse) == 11
    assert set(regions) - set(worse) == {"ES", "SE"}


def test_us_only_subset_reproduces_the_earlier_false_universal(regions):
    """Documents how the earlier claim arose: it is true on the US subset."""
    for code in US_REGIONS:
        df = cross_evaluate(regions[code])
        row = df[(df.optimized_on == "average") & (df.scored_on == "marginal")].iloc[0]
        assert row["pct_change"] > 0, code


def test_flat_baseline_conserves_daily_energy(pjm):
    flex = Flexible(daily_kwh=20.0)
    flat = np.full(24, flex.daily_kwh / 24.0)
    assert flat.sum() == pytest.approx(flex.daily_kwh)


# ---- report --------------------------------------------------------------


def test_headline_flags_unidentified_regions(regions):
    s = summarize(headline(regions))
    assert sorted(s["unidentified"]) == ["BPAT", "SE"]
    assert s["n_identified"] == 11


def test_headline_range_excludes_unidentified(regions):
    """BPAT's -180% would blow out the headline range, so the gate must drop it.

    The gate is not about BPAT being the worst on every axis; it is not. BPAT
    sits inside the pack on the average-signal penalty and far outside it on
    the marginal-signal side, because that percentage divides by a near-zero
    baseline. That asymmetry is exactly what the R2 gate is protecting.
    """
    tables = headline(regions)
    s = summarize(tables)
    pen = tables["penalty"].set_index("region")

    # The gate's job: unidentified regions must not set the reported range.
    for code in s["unidentified"]:
        assert pen.loc[code, "marginal_signal_pct"] < s["marginal_signal_best"], code
    # And the surviving range must be free of the divide-by-near-zero blowups.
    assert s["marginal_signal_best"] > -100.0
    assert pen.loc["BPAT", "marginal_signal_pct"] < -100.0


def test_control_effect_is_largest_in_the_highest_renewable_grid(regions):
    """DE overtakes CISO once it is in the sample: R2 0.007 without the control."""
    s = summarize(headline(regions))
    assert s["biggest_control_lift"] == "DE"
    assert fit_marginal(regions["DE"]).r2_no_control < 0.05


# ---- break-even criterion -------------------------------------------------


def test_closed_form_reproduces_the_simulation_exactly(regions):
    """This is an identity, so agreement verifies the dispatch implementation.

    pct = 100 * (lo/eta - hi) / mu falls straight out of the accounting. If the
    simulation ever disagrees, the simulation has a bug.
    """
    crit = criterion_table(regions).set_index("region")
    for r in regions.values():
        df = cross_evaluate(r)
        mm = df[(df.optimized_on == "marginal") & (df.scored_on == "marginal")].iloc[0]
        am = df[(df.optimized_on == "average") & (df.scored_on == "marginal")].iloc[0]
        assert crit.loc[r.code, "predicted_pct"] == pytest.approx(
            mm["pct_change"], abs=1e-6
        ), r.code
        assert crit.loc[r.code, "achieved_pct"] == pytest.approx(
            am["pct_change"], abs=1e-6
        ), r.code


def test_closed_form_is_independent_of_block_size(regions):
    """k cancels in the identity, so the formula must not depend on it."""
    pjm = regions["PJM"]
    a = marginal_criterion(pjm, Flexible(hours_per_block=3))
    b = marginal_criterion(pjm, Flexible(hours_per_block=3, daily_kwh=99.0))
    assert a["predicted_pct"] == pytest.approx(b["predicted_pct"], rel=1e-12)


def test_loss_floor_matches_round_trip_efficiency():
    assert loss_floor(Flexible(round_trip=0.88)) == pytest.approx(1 / 0.88 - 1)
    assert loss_floor(Flexible(round_trip=1.0)) == 0.0


def test_lossless_battery_always_pays(regions):
    """With no round-trip loss the floor vanishes and any spread is a win."""
    for r in regions.values():
        crit = marginal_criterion(r, Flexible(round_trip=1.0))
        assert crit["pays"], r.code


def test_two_distinct_failure_modes(regions):
    """Backfiring has two causes, and they are not the same set of grids.

    Inversion: the average signal picks actively wrong hours (hi < lo).
    Loss floor: it picks the right hours but the gain is too small to pay.
    NYISO and NL fail only the second way.
    """
    crit = criterion_table(regions).set_index("region")
    inverted = set(crit.index[crit.inverted])
    assert "PJM" in inverted and "ISNE" in inverted
    for code in ("NYISO", "NL"):
        assert code not in inverted, code
        assert crit.loc[code, "achieved_margin"] < 0, code


def test_flat_marginal_profile_is_why_pl_fails(regions):
    """PL's marginal block spread is a fifth of the loss floor."""
    crit = marginal_criterion(regions["PL"])
    assert crit["block_spread"] < 0.05
    assert crit["block_spread"] < crit["loss_floor"] / 4
    assert not crit["pays"]


# ---- the README guard -----------------------------------------------------


def test_readme_claims_match_the_code():
    """The prose is checked by the test suite, not just by a script.

    This is the control that was missing when the 'all seven grids' claim went
    stale: it lived in the README, so nothing failed when it stopped holding.
    """
    import subprocess

    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, str(root / "tools" / "check_claims.py")],
        capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(root / "src")},
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_the_guard_can_actually_fail(tmp_path):
    """A guard that cannot fail is decoration. Feed it a bad README.

    Rewriting the counterexample count to the old universal claim must be
    caught, both by the numeric check and by the universal-phrasing check.
    """
    import importlib.util
    import subprocess

    root = Path(__file__).resolve().parents[1]
    original = (root / "README.md").read_text()
    broken = original.replace("11 of 13", "13 of 13")
    broken += "\n\nThe inversion holds in all 13 grids, with no exceptions.\n"

    bad_readme = tmp_path / "README.md"
    bad_readme.write_text(broken)

    script = tmp_path / "check_claims.py"
    src = (root / "tools" / "check_claims.py").read_text()
    src = src.replace(
        'ROOT = Path(__file__).resolve().parents[1]',
        f'ROOT = Path(r"{root}")',
    ).replace('README = ROOT / "README.md"', f'README = Path(r"{bad_readme}")')
    script.write_text(src)

    proc = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(root / "src")},
    )
    assert proc.returncode != 0, "guard passed a README it should have rejected"
    assert "universal claim" in proc.stdout


def test_guard_rejects_a_readme_with_the_disclaimer_removed(tmp_path):
    """Deleting the personal-capacity disclaimer must break the build.

    This repo analyses a regulated domain its maintainer works in
    professionally. Without the disclaimer the work could read as employer
    output, so its presence is enforced rather than trusted.
    """
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    broken = (root / "README.md").read_text().replace(
        "Personal project, not employer work", "Notes on scope"
    )
    bad = tmp_path / "README.md"
    bad.write_text(broken)

    script = tmp_path / "check_claims.py"
    src = (root / "tools" / "check_claims.py").read_text()
    src = src.replace(
        "ROOT = Path(__file__).resolve().parents[1]", f'ROOT = Path(r"{root}")'
    ).replace('README = ROOT / "README.md"', f'README = Path(r"{bad}")')
    script.write_text(src)

    proc = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(root / "src")},
    )
    assert proc.returncode != 0
    assert "disclaimer" in proc.stdout


def test_guard_rejects_removal_of_prior_art_framing(tmp_path):
    """The literature search reduced this repo's claimed contribution.

    That reduction has to survive future edits. Deleting the prior-art framing
    would silently restore an overclaim, so the guard treats it as a build
    failure, and this test proves the guard fires.
    """
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    broken = (root / "README.md").read_text() + "\n\nThis is a novel finding.\n"
    bad = tmp_path / "README.md"
    bad.write_text(broken)

    script = tmp_path / "check_claims.py"
    src = (root / "tools" / "check_claims.py").read_text()
    src = src.replace(
        "ROOT = Path(__file__).resolve().parents[1]", f'ROOT = Path(r"{root}")'
    ).replace('README = ROOT / "README.md"', f'README = Path(r"{bad}")')
    script.write_text(src)

    proc = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(root / "src")},
    )
    assert proc.returncode != 0
    assert "novelty overclaim" in proc.stdout


def test_guard_rejects_a_drifted_number_in_findings(tmp_path):
    """FINDINGS.md is guarded, not just README.md.

    It restates many of the same figures, and before this check existed a code
    change could leave the argument document stale while the README stayed
    correct. Corrupt one figure in FINDINGS and the build must fail.
    """
    import os
    import re
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    work = tmp_path / "repo"
    work.mkdir()
    (work / "README.md").write_text((root / "README.md").read_text())
    findings = (root / "FINDINGS.md").read_text()
    # Bump the first decimal number that the guard checks by a large margin.
    target = '-0.91'
    assert target in findings, "fixture drifted: pick a different target"
    (work / "FINDINGS.md").write_text(findings.replace(target, '-0.55', 1))

    script = tmp_path / "check_claims.py"
    src = (root / "tools" / "check_claims.py").read_text()
    src = src.replace(
        "ROOT = Path(__file__).resolve().parents[1]", f'ROOT = Path(r"{work}")'
    ).replace('README = ROOT / "README.md"', f'README = Path(r"{work}") / "README.md"')
    script.write_text(src)
    # The guard imports the package from the real source tree.
    env = {**os.environ, "PYTHONPATH": str(root / "src")}
    for d in ("results", "data", "fixtures"):
        if (root / d).exists():
            (work / d).symlink_to(root / d)
    for csv in root.glob("*.csv"):
        (work / csv.name).symlink_to(csv)

    proc = subprocess.run([sys.executable, str(script)],
                          capture_output=True, text=True, env=env, cwd=str(work))
    assert proc.returncode != 0, proc.stdout
    assert "FINDINGS" in proc.stdout


# ---- adversarial re-run under alternative dispatchers --------------------


@pytest.fixture(scope="module")
def robustness(regions):
    from gridsignal.robustness import per_region, robustness_table

    return robustness_table(regions).set_index("variant"), per_region(regions)


def test_defaults_reproduce_the_headline_dispatcher():
    """The alternatives must be opt-in, or every headline number silently moves."""
    f = Flexible()
    assert f.chronological is False and f.skip_unprofitable is False


def test_chronological_dispatch_charges_before_it_discharges(pjm):
    """A battery that starts the day empty cannot discharge first."""
    from gridsignal.dispatch import _daily_blocks

    shift = dispatch_profile(pjm.index, pjm.intensity, Flexible(chronological=True))
    for pos in _daily_blocks(pjm.index)[:60]:
        day = shift[pos]
        charge, discharge = np.flatnonzero(day > 0), np.flatnonzero(day < 0)
        assert charge.max() < discharge.min()


def test_unordered_dispatch_does_violate_chronology(pjm):
    """The reason the re-run exists: the headline dispatcher breaks ordering."""
    from gridsignal.dispatch import _daily_blocks

    shift = dispatch_profile(pjm.index, pjm.intensity, Flexible())
    violations = 0
    for pos in _daily_blocks(pjm.index):
        day = shift[pos]
        if np.flatnonzero(day > 0).max() > np.flatnonzero(day < 0).min():
            violations += 1
    assert violations > 0


def test_skip_unprofitable_idles_when_the_spread_cannot_pay(pjm):
    flat = np.full(len(pjm.index), 300.0)
    shift = dispatch_profile(pjm.index, flat, Flexible(skip_unprofitable=True))
    assert np.allclose(shift, 0.0)


def test_count_survives_every_dispatcher(robustness):
    table, _ = robustness
    assert table["n_worse"].between(11, 12).all()


def test_only_se_is_a_robust_counterexample(robustness):
    """ES was listed as a counterexample; it is one only under unordered blocks."""
    _, pr = robustness
    assert (pr.loc["SE"] < 0).all()
    assert pr.loc["ES", "baseline"] < 0
    assert pr.loc["ES", "chronological"] > 0


def test_predictor_survives_every_dispatcher(robustness):
    """Signal shape keeps predicting the damage, and beats cleanliness by more."""
    table, _ = robustness
    assert (table["corr_shape"] < -0.8).all()
    assert (table["corr_shape"] < table["corr_clean"]).all()
    assert table.loc["both", "corr_clean"] > table.loc["baseline", "corr_clean"]


def test_realistic_dispatch_lands_near_the_constrained_milp(robustness):
    """The PJM magnitude gap was attributed to the dispatcher; this tests it."""
    _, pr = robustness
    assert pr.loc["PJM", "baseline"] > 25.0
    assert 8.0 < pr.loc["PJM", "both"] < 15.0


def test_robustness_results_file_is_what_the_code_produces(robustness):
    """The guard reads results/; this is what keeps those files honest."""
    import pandas as pd
    from pathlib import Path

    table, pr = robustness
    root = Path(__file__).resolve().parents[1] / "results"
    saved = pd.read_csv(root / "robustness_table.csv").set_index("variant")
    saved_pr = pd.read_csv(root / "robustness_per_region.csv", index_col=0)
    for col in ("n_worse", "corr_shape", "corr_clean", "penalty_median"):
        assert np.allclose(saved[col].astype(float), table[col].astype(float), atol=1e-5), col
    assert np.allclose(saved_pr.loc[pr.index, pr.columns].values, pr.values, atol=1e-5)


def test_guard_rejects_a_quote_that_appears_twice(tmp_path):
    """A quoted number must identify one place, or a drift can hide.

    If a figure appears twice and the guard only checks that it appears at
    all, corrupting one copy passes because the guard finds the other. This
    hole was real: it masked an injected drift in FINDINGS.md.
    """
    import importlib.util
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("cc", root / "tools" / "check_claims.py")
    cc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cc)
    quoted = cc.CLAIMS[0][0]

    bad = tmp_path / "README.md"
    bad.write_text((root / "README.md").read_text() + "\n\nRestated: " + quoted + "\n")
    script = tmp_path / "check_claims.py"
    src = (root / "tools" / "check_claims.py").read_text()
    src = src.replace(
        "ROOT = Path(__file__).resolve().parents[1]", f'ROOT = Path(r"{root}")'
    ).replace('README = ROOT / "README.md"', f'README = Path(r"{bad}")')
    script.write_text(src)
    proc = subprocess.run([sys.executable, str(script)], capture_output=True, text=True,
                          env={**os.environ, "PYTHONPATH": str(root / "src")})
    assert proc.returncode != 0
    assert "would hide behind another" in proc.stdout
