"""Tests for the netting-period versus export-price decomposition.

FINDINGS.md claim 3 used to assert the ranking in prose with nothing computing
it. These pin the measurement, including the case where it fails.
"""

from __future__ import annotations

import pytest

from tarifflab.levers import CA_NBT_EXPORT, EXPORT_FLOOR, NV_RETAIL_FRACTION, decompose, lever_table
from tarifflab.scenarios import load_case


@pytest.fixture(scope="module")
def flat():
    return load_case("residential", "rate_res_flat.json")


@pytest.fixture(scope="module")
def tou():
    return load_case("residential", "rate_res_tou.json")


def test_both_levers_start_from_the_same_bill(flat):
    """The isolation only holds if neither lever gets a head start."""
    site, rate = flat
    r = decompose(site, rate, offset=1.0)
    assert r.baseline_bill > 0
    assert r.netting_lever > 0 and r.price_lever_ca > 0


def test_closed_form_when_the_annual_bank_clears(flat):
    """While the credit bank clears, annual netting values every export at retail.

    The ranking then needs no simulation at all: the ratio of the two levers is
    (retail - floor) / (price - floor). This is why the ratio was constant
    across small array sizes, and the constancy is what exposed the closed form.
    """
    site, rate = flat
    retail = rate.blended_energy_rate()
    expected = (retail - EXPORT_FLOOR) / (CA_NBT_EXPORT - EXPORT_FLOOR)
    for offset in (0.25, 0.5, 0.75):
        r = decompose(site, rate, offset=offset).as_dict()
        assert r["netting_over_ca"] == pytest.approx(expected, rel=1e-9)


def test_breakeven_equals_retail_while_the_bank_clears(flat):
    site, rate = flat
    r = decompose(site, rate, offset=0.5)
    assert r.price_lever_breakeven == pytest.approx(rate.blended_energy_rate(), rel=1e-9)


def test_netting_beats_california_level_export_price_everywhere(flat, tou):
    for site, rate in (flat, tou):
        t = lever_table(site, rate)
        assert t["netting_dominates_ca"].all()
        assert t["netting_over_ca"].min() > 2.0


def test_ranking_flips_for_an_oversized_array_against_nevada(flat):
    """The claim is not universal, and this is where it breaks.

    Beyond full offset the year-end surplus is paid only the floor, so the
    netting lever saturates while the price lever keeps growing with exports.
    At 125% of consumption on a flat rate, raising the export price to 75% of
    retail saves more than lengthening the netting window.
    """
    site, rate = flat
    r = decompose(site, rate, offset=1.25)
    assert not r.netting_dominates_nv
    assert r.as_dict()["netting_over_nv"] < 1.0


def test_netting_beats_nevada_in_nine_of_ten_cases(flat, tou):
    wins = sum(
        int(lever_table(site, rate)["netting_dominates_nv"].sum())
        for site, rate in (flat, tou)
    )
    assert wins == 9


def test_netting_lever_saturates_past_full_offset(flat):
    site, rate = flat
    t = lever_table(site, rate).set_index("offset")
    early_gain = t.loc[0.75, "netting_lever"] - t.loc[0.5, "netting_lever"]
    late_gain = t.loc[1.25, "netting_lever"] - t.loc[1.0, "netting_lever"]
    assert late_gain < 0.2 * early_gain


def test_nevada_ceiling_is_derived_not_hardcoded(flat):
    site, rate = flat
    assert NV_RETAIL_FRACTION == 0.75
    r = decompose(site, rate, offset=0.5).as_dict()
    retail = rate.blended_energy_rate()
    expected = (retail - EXPORT_FLOOR) / (NV_RETAIL_FRACTION * retail - EXPORT_FLOOR)
    assert r["netting_over_nv"] == pytest.approx(expected, rel=1e-9)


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
    target = 'exactly 3.714'
    assert target in findings, "fixture drifted: pick a different target"
    (work / "FINDINGS.md").write_text(findings.replace(target, 'exactly 9.999', 1))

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
