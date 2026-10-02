"""Tests for tiered energy blocks and demand ratchets.

The load-bearing ones are `test_tier_max_is_a_ceiling_not_a_width` and
`test_ratchet_window_looks_backwards_only`. Both encode mistakes that produce
plausible-looking numbers rather than errors.
"""

from __future__ import annotations

import numpy as np
import pytest

from tarifflab.rates import EnergyTier, parse_urdb
from tarifflab.tiers import (
    apply_ratchet,
    effective_marginal_rate,
    parse_tiers_and_ratchet,
    ratchet_uplift,
    tiered_energy_charge,
)

TIERS = [
    EnergyTier(rate=0.10, max_kwh=500),
    EnergyTier(rate=0.18, max_kwh=1000),
    EnergyTier(rate=0.26),
]


def test_zero_and_negative_usage_cost_nothing():
    assert tiered_energy_charge(0.0, TIERS) == 0.0
    assert tiered_energy_charge(-5.0, TIERS) == 0.0


def test_single_tier_is_a_flat_rate():
    flat = [EnergyTier(rate=0.15)]
    assert tiered_energy_charge(800.0, flat) == pytest.approx(120.0)


def test_tier_max_is_a_ceiling_not_a_width():
    """URDB states cumulative thresholds, not block widths.

    Reading 'max' as a width would bill 800 kWh as 500*0.10 + 300*0.18 only by
    accident on the first tier, and would overcharge everyone past it. Checked
    against an explicit hand calculation.
    """
    assert tiered_energy_charge(800.0, TIERS) == pytest.approx(500 * 0.10 + 300 * 0.18)
    assert tiered_energy_charge(1400.0, TIERS) == pytest.approx(
        500 * 0.10 + 500 * 0.18 + 400 * 0.26
    )


def test_charge_is_monotone_and_convex_in_usage():
    xs = np.arange(0, 2000, 50.0)
    charges = np.array([tiered_energy_charge(x, TIERS) for x in xs])
    steps = np.diff(charges)
    assert (steps >= -1e-9).all()
    assert (np.diff(steps) >= -1e-9).all()  # rates only ever increase


def test_marginal_rate_is_the_next_kwh():
    assert effective_marginal_rate(300, TIERS) == pytest.approx(0.10)
    assert effective_marginal_rate(500, TIERS) == pytest.approx(0.18)
    assert effective_marginal_rate(1200, TIERS) == pytest.approx(0.26)


def test_usage_above_a_finite_top_tier_is_still_priced():
    """A capped top tier must not leave consumption unbilled."""
    capped = [EnergyTier(rate=0.10, max_kwh=100)]
    assert tiered_energy_charge(250.0, capped) == pytest.approx(25.0)


def test_der_offsets_the_marginal_tier_not_the_average():
    """Why tiers matter for DER: solar shaves the most expensive block first."""
    gross, offset = 1200.0, 300.0
    saved = tiered_energy_charge(gross, TIERS) - tiered_energy_charge(
        gross - offset, TIERS
    )
    average_rate = tiered_energy_charge(gross, TIERS) / gross
    assert saved / offset > average_rate


# ---- ratchets ------------------------------------------------------------


PEAKS = np.array([20, 19, 21, 24, 30, 42, 45, 41, 33, 25, 21, 20], float)


def test_zero_ratchet_is_a_no_op():
    assert np.array_equal(apply_ratchet(PEAKS, 0.0), PEAKS)


def test_ratchet_never_lowers_billed_demand():
    billed = apply_ratchet(PEAKS, 80.0)
    assert (billed >= PEAKS - 1e-9).all()


def test_ratchet_window_looks_backwards_only():
    """Using the annual maximum would apply a ratchet before the peak happens.

    January cannot be ratcheted by a July peak that has not occurred yet. The
    tempting one-liner (max over the whole year) does exactly that and
    overstates the ratchet's bite in early months.
    """
    billed = apply_ratchet(PEAKS, 80.0)
    assert billed[0] == pytest.approx(PEAKS[0])  # nothing precedes January
    annual_max_version = np.maximum(PEAKS, 0.80 * PEAKS.max())
    assert billed[0] < annual_max_version[0]


def test_ratchet_binds_after_the_seasonal_peak():
    billed = apply_ratchet(PEAKS, 80.0)
    assert billed[-1] > PEAKS[-1]      # December carries the summer peak
    assert billed[6] == pytest.approx(PEAKS[6])  # July sets its own


def test_ratchet_window_length_is_respected():
    short = apply_ratchet(PEAKS, 80.0, window=1)
    long_ = apply_ratchet(PEAKS, 80.0, window=11)
    assert short.sum() < long_.sum()


def test_ratchet_uplift_reports_where_it_binds():
    u = ratchet_uplift(PEAKS, 80.0, rate_per_kw=12.0)
    assert u["annual_with_ratchet"] > u["annual_without_ratchet"]
    assert 0 < u["months_set_by_ratchet"] < 12


# ---- parser wiring -------------------------------------------------------


def _record():
    return {
        "label": "tiered",
        "energyratestructure": [
            [{"rate": 0.10, "max": 500}, {"rate": 0.18}],
        ],
        "energyweekdayschedule": [[0] * 24] * 12,
        "energyweekendschedule": [[0] * 24] * 12,
        "demandratchetpercentage": [80] * 12,
    }


def test_parser_still_flags_these_before_they_are_wired_in():
    schedule = parse_urdb(_record())
    assert any("tier" in u for u in schedule.unsupported)
    assert any("ratchet" in u for u in schedule.unsupported)


def test_wiring_them_in_clears_the_flags():
    schedule = parse_tiers_and_ratchet(_record(), parse_urdb(_record()))
    assert schedule.ratchet_percent == 80.0
    assert schedule.tiers_priced
    assert not any("ratchet" in u for u in schedule.unsupported)
    assert not any("tier" in u for u in schedule.unsupported)


def test_defaults_leave_existing_tariffs_untouched():
    """A tariff declaring neither feature must behave exactly as before."""
    plain = parse_urdb(
        {
            "label": "flat",
            "energyratestructure": [[{"rate": 0.15}]],
            "energyweekdayschedule": [[0] * 24] * 12,
            "energyweekendschedule": [[0] * 24] * 12,
        }
    )
    assert plain.ratchet_percent == 0.0
    assert plain.tiers_priced is False
    assert plain.unsupported == []


# ---- the README guard -----------------------------------------------------


def test_readme_claims_match_the_code():
    """The prose is checked by the suite, not only by a script."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, str(root / "tools" / "check_claims.py")],
        capture_output=True, text=True,
        env={**os.environ, "PYTHONPATH": str(root / "src")},
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_the_guard_rejects_a_dropped_caveat(tmp_path):
    """A guard that cannot fail is decoration.

    Deleting the synthetic-fixture caveat is the headline error available to
    this repo, so removing it must break the build.
    """
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    broken = (root / "README.md").read_text().replace(
        "synthetic in their numbers", "drawn from filed tariffs"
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
    assert "fixture caveat" in proc.stdout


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


# ---- tier descent: tiers wired into the bill engine (FINDINGS claim 6) ----


@pytest.fixture(scope="module")
def tier_case():
    from pathlib import Path

    from tarifflab.rates import load_rate
    from tarifflab.scenarios import load_case
    from tarifflab.tierdescent import premium_table

    site, _ = load_case("residential", "rate_res_flat.json")
    root = Path(__file__).resolve().parents[1]
    tiered = load_rate(root / "fixtures" / "rate_res_tiered.json", price_to_compare=0.095)
    table = premium_table(site, tiered)
    return site, tiered, table


def test_tiered_bill_prices_each_months_total_through_the_blocks(tier_case):
    from tarifflab.billing import annual_bill

    site, tiered, _ = tier_case
    bill = annual_bill(site.index, site.load_kwh, None, tiered)
    months = site.index.month.to_numpy()
    expected = sum(
        tiered_energy_charge(float(site.load_kwh[months == m].sum()), tiered.energy_tiers[0])
        for m in range(1, 13)
    )
    assert bill.energy == pytest.approx(expected, rel=1e-12)


def test_tier_wiring_leaves_every_existing_tariff_untouched():
    """Opt-in by declaration: tariffs without tiers price exactly as before."""
    from pathlib import Path

    from tarifflab.rates import load_rate

    root = Path(__file__).resolve().parents[1] / "fixtures"
    for name in ("rate_res_flat.json", "rate_res_tou.json", "rate_gs_demand.json"):
        assert load_rate(root / name).tiers_priced is False, name


def test_tiers_combined_with_time_of_use_stay_flagged_not_approximated(tmp_path):
    import json

    from tarifflab.rates import load_rate

    record = {
        "label": "tou-tiered",
        "energyratestructure": [
            [{"rate": 0.10, "max": 500}, {"rate": 0.20}],
            [{"rate": 0.25}],
        ],
        "energyweekdayschedule": [[1 if 14 <= h < 20 else 0 for h in range(24)]] * 12,
        "energyweekendschedule": [[0] * 24] * 12,
    }
    path = tmp_path / "r.json"
    path.write_text(json.dumps(record))
    sched = load_rate(path)
    assert sched.tiers_priced is False
    assert any("tier" in u for u in sched.unsupported)


def test_flat_equivalent_is_revenue_neutral_without_solar(tier_case):
    from tarifflab.billing import annual_bill
    from tarifflab.tierdescent import flat_equivalent

    site, tiered, _ = tier_case
    flat = flat_equivalent(site, tiered)
    t = annual_bill(site.index, site.load_kwh, None, tiered)
    f = annual_bill(site.index, site.load_kwh, None, flat)
    assert f.energy == pytest.approx(t.energy, rel=1e-12)
    assert f.total == pytest.approx(t.total, rel=1e-12)


def test_first_kwh_of_solar_earns_the_top_block_rate(tier_case):
    _, tiered, table = tier_case
    top = tiered.energy_tiers[0][-1].total
    small = table[table.offset == 0.1]
    assert (abs(small.value_per_pv_kwh_tiered - top) < 0.005).all()


def test_netting_erases_the_tier_premium_at_full_offset(tier_case):
    _, _, table = tier_case
    ann = table[table.regime == "annual_trueup_ptc"].set_index("offset")
    assert ann.loc[1.0, "premium_pct"] < 2.0
    assert ann["premium"].idxmax() < 0.75  # peaks at partial offset


def test_net_billing_keeps_the_tier_premium_at_full_offset(tier_case):
    _, _, table = tier_case
    nb = table[table.regime == "net_billing"].set_index("offset")
    assert nb.loc[1.0, "premium_pct"] > 15.0
    assert nb.loc[1.25, "premium"] >= nb.loc[1.0, "premium"] - 1.0  # plateau, no decay


def test_winter_imports_are_what_sustain_it(tier_case):
    from tarifflab.billing import Regime
    from tarifflab.tierdescent import months_in_top_block

    site, tiered, _ = tier_case
    assert months_in_top_block(site, tiered, 1.0, Regime.NET_BILLING) > 0
    assert months_in_top_block(site, tiered, 1.0, Regime.MONTHLY_EXPIRE) == 0
