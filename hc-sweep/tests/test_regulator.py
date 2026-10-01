"""Tests for the mid-line regulator extension.

The load-bearing ones are `test_tap_changer_type_must_be_set` (a pandapower
trap that silently disables the device), `test_lock_point_is_pre_der_not_peak`
(the assumption that produced a false headline before it was corrected), and
`test_null_result_survives_regulators` (the robustness check itself).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from hcsweep.feeder import FeederSpec, baseline_feasible, run
from hcsweep.regulator import (
    STEP_PERCENT,
    TAP_MAX,
    TAP_MIN,
    Regulator,
    baseline_feasible_with_regulator,
    build_feeder_with_regulator,
    hosting_capacity_regulated,
    peak_load_tap,
    pre_der_tap,
    solve_with_regulator,
)

ROOT = Path(__file__).resolve().parents[1]

MARGINAL = dict(
    length_km=16, sc_mva=100, peak_load_mw=4, r_ohm_per_km=0.28,
    x_ohm_per_km=0.42, max_i_ka=0.40, ltc_setpoint_pu=1.03,
)


@pytest.fixture(scope="module")
def reg_sweep():
    path = ROOT / "regulator_sweep.csv"
    if not path.exists():
        pytest.skip("regulator_sweep.csv not generated; run tools/run_regulator.py")
    return pd.read_csv(path)


# ---- the pandapower trap -------------------------------------------------


def test_tap_changer_type_must_be_set():
    """pandapower 3.x ignores tap_pos unless tap_changer_type is set.

    Left at its NaN default the regulator is electrically present and
    completely inert, which is indistinguishable from a regulator that does
    nothing useful. Same class of trap as s_sc_max_mva being ignored by runpp.
    """
    net, _, _ = build_feeder_with_regulator(FeederSpec(), Regulator())
    assert net.trafo.loc[0, "tap_changer_type"] == "Ratio"


def test_tap_actually_moves_voltage():
    net, _, reg_bus = build_feeder_with_regulator(
        FeederSpec(length_km=12), Regulator()
    )
    seen = {}
    for tap in (-12, 0, 12):
        net.trafo.loc[0, "tap_pos"] = tap
        assert run(net)
        seen[tap] = float(net.res_bus.vm_pu.loc[reg_bus])
    assert seen[-12] > seen[0] > seen[12]


def test_raising_tap_lowers_load_side_voltage():
    """Sign convention, verified rather than assumed.

    Getting this backwards yields a controller that walks the wrong way and
    rails every time, which looks like a physics result and is not one.
    """
    net, _, reg_bus = build_feeder_with_regulator(
        FeederSpec(length_km=12), Regulator()
    )
    net.trafo.loc[0, "tap_pos"] = -8
    run(net)
    low_tap_v = float(net.res_bus.vm_pu.loc[reg_bus])
    net.trafo.loc[0, "tap_pos"] = 8
    run(net)
    assert float(net.res_bus.vm_pu.loc[reg_bus]) < low_tap_v


def test_regulator_is_electrically_in_series():
    """Downstream lines must be re-homed, or the device is a dead-end stub."""
    spec = FeederSpec()
    net, buses, reg_bus = build_feeder_with_regulator(spec, Regulator())
    assert (net.line.from_bus == reg_bus).sum() >= 1
    split = Regulator().bus_index(spec.n_buses)
    assert (net.line.from_bus == buses[split]).sum() == 0


def test_tap_limits_are_ansi_standard():
    assert (TAP_MAX - TAP_MIN) == 32
    assert TAP_MAX * STEP_PERCENT == pytest.approx(10.0)


# ---- control behaviour ---------------------------------------------------


def test_controller_holds_setpoint_within_band():
    reg = Regulator()
    net, _, reg_bus = build_feeder_with_regulator(
        FeederSpec(**MARGINAL), reg, load_scale=1.0
    )
    ok, _ = solve_with_regulator(net, reg_bus, reg)
    assert ok
    v = float(net.res_bus.vm_pu.loc[reg_bus])
    assert abs(v - reg.setpoint_pu) <= reg.bandwidth_pu / 2 + 1e-6


def test_controller_falls_back_when_the_feeder_has_no_operating_point():
    """Past a certain boost the network has no solution: that is real physics.

    The controller must return the last reachable tap rather than reporting a
    hard failure, since a real regulator cannot reach a nonexistent solution
    either.
    """
    spec = FeederSpec(length_km=14, sc_mva=120, peak_load_mw=6,
                      r_ohm_per_km=0.28, x_ohm_per_km=0.42, max_i_ka=0.45,
                      ltc_setpoint_pu=1.03)
    net, _, reg_bus = build_feeder_with_regulator(spec, Regulator(), load_scale=1.0)
    ok, tap = solve_with_regulator(net, reg_bus, Regulator())
    assert ok
    assert TAP_MIN < tap <= TAP_MAX  # railed short of the rail, not crashed


def test_regulator_rescues_marginal_feeders_not_collapsed_ones():
    marginal = FeederSpec(**MARGINAL)
    assert not baseline_feasible(marginal)[0]
    assert baseline_feasible_with_regulator(marginal, Regulator())[0]

    collapsed = FeederSpec(length_km=14, sc_mva=120, peak_load_mw=6,
                           r_ohm_per_km=0.28, x_ohm_per_km=0.42,
                           max_i_ka=0.45, ltc_setpoint_pu=1.03)
    assert not baseline_feasible_with_regulator(collapsed, Regulator())[0]


# ---- the assumption that mattered ----------------------------------------


def test_lock_point_is_pre_der_not_peak():
    """Freezing at the peak tap is not a unidirectional regulator.

    A device without reverse-power detection still regulates normally under
    forward flow, so by midday it has already tapped down as load fell. An
    earlier version froze at the peak tap and reported 31 of 60 feeders below
    the screen; that was an artifact of the assumption. The two tap positions
    differ substantially, which is why the choice changed the headline.
    """
    spec = FeederSpec(**MARGINAL)
    peak = peak_load_tap(spec, Regulator())
    pre = pre_der_tap(spec, Regulator())
    assert peak is not None and pre is not None
    assert pre > peak  # less boost needed once load has fallen
    assert abs(pre - peak) >= 4


def test_locked_mode_uses_the_pre_der_tap():
    spec = FeederSpec(**MARGINAL)
    row = hosting_capacity_regulated(spec, Regulator(mode="locked"))
    assert row["locked_tap"] == pre_der_tap(spec, Regulator())


# ---- the robustness check ------------------------------------------------


def test_null_result_survives_regulators(reg_sweep):
    """The headline claim, re-tested on the feeders regulators add back."""
    assert (reg_sweep.bi_ratio > 1.0).all()
    assert (reg_sweep.lk_ratio > 1.0).all()


def test_regulators_add_back_longer_feeders(reg_sweep):
    """The unregulated sample was biased short; this quantifies by how much."""
    rescued = reg_sweep[~reg_sweep.feasible_without_regulator]
    assert len(rescued) >= 5
    assert rescued.length_km.median() > reg_sweep.length_km.median()


def test_rescued_feeders_are_not_the_near_counterexamples(reg_sweep):
    """The feeders a regulator adds back sit comfortably above the screen."""
    rescued = reg_sweep[~reg_sweep.feasible_without_regulator]
    assert rescued.bi_ratio.min() > 2.0


def test_unidirectional_regulator_costs_hosting_capacity(reg_sweep):
    """Losing reverse-flow response is expensive but not disqualifying."""
    q = reg_sweep.lk_hosting_mw / reg_sweep.bi_hosting_mw
    assert q.median() < 0.9
    assert q.min() > 0.2
    assert (q <= 1.0 + 1e-9).all()


def test_stiffness_trend_holds_under_regulation(reg_sweep):
    r = np.corrcoef(reg_sweep.end_z_ohm, reg_sweep.bi_ratio)[0, 1]
    assert r < -0.25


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
    target = '8.03x'
    assert target in findings, "fixture drifted: pick a different target"
    (work / "FINDINGS.md").write_text(findings.replace(target, '9.99x', 1))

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
