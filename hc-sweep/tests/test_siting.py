"""Tests for end-of-feeder siting against the full Fast Track screen set (claim 8)."""

from __future__ import annotations

import math
import warnings

import pytest

from hcsweep.feeder import FeederSpec, build_feeder
from hcsweep.hosting import fast_track_limit, hosting_capacity
from hcsweep.hunt import ratio_of
from hcsweep.siting import (
    KM_PER_MILE,
    bus_distance_km,
    der_buses,
    eligibility_mw,
    fast_track_set_mw,
    fault_mva,
    fault_screen_mw,
    fault_to_screen_ratio,
    tail_section_share,
)


@pytest.mark.parametrize("spec", [
    FeederSpec(),
    FeederSpec(sc_mva=50, length_km=22, n_buses=15, rx_ratio=0.35),
    FeederSpec(sc_mva=600, length_km=2, n_buses=6, r_ohm_per_km=0.34, x_ohm_per_km=0.45),
])
def test_fault_mva_matches_pandapower_iec60909(spec):
    """The analytic fault level is pandapower's, once conventions are aligned.

    IEC 60909 reads ext_grid s_sc_max_mva as already including the voltage
    factor c = 1.1, so pandapower's source impedance is 1.1 V^2/S where this
    repo's power flow uses V^2/S. Scaling s_sc_max_mva by 1.1 aligns the two,
    and the analytic value with a 1.1 pu prefault then matches at every bus.
    """
    import pandapower.shortcircuit as sc

    net, buses = build_feeder(spec)
    net.ext_grid.at[0, "s_sc_max_mva"] = 1.1 * spec.sc_mva
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sc.calc_sc(net, case="max", ip=False, ith=False)
    for b in range(spec.n_buses):
        s_pp = math.sqrt(3) * spec.vn_kv * net.res_bus_sc.ikss_ka.at[buses[b]]
        s_an = fault_mva(spec, bus_distance_km(spec, b), prefault_pu=1.1)
        assert s_pp == pytest.approx(s_an, rel=1e-9)


def test_fault_level_falls_along_the_feeder():
    s = FeederSpec()
    levels = [fault_mva(s, bus_distance_km(s, b)) for b in range(s.n_buses)]
    assert levels[0] == pytest.approx(s.sc_mva)  # 1.0 pu prefault at the source bus
    assert all(a > b for a, b in zip(levels, levels[1:]))


def test_eligibility_table_from_section_2_1():
    s = FeederSpec()  # 12.47 kV
    edge = 2.5 * KM_PER_MILE
    assert eligibility_mw(s, edge) == 3.0
    assert eligibility_mw(s, edge + 0.01) == 2.0
    assert eligibility_mw(s, 1.0, mainline=False) == 2.0
    assert eligibility_mw(FeederSpec(vn_kv=4.16), 1.0) == 0.5
    assert eligibility_mw(FeederSpec(vn_kv=24.94), 1.0) == 4.0
    assert eligibility_mw(FeederSpec(vn_kv=34.5), 10.0) == 4.0
    assert eligibility_mw(FeederSpec(vn_kv=69.0), 1.0) == 5.0
    assert eligibility_mw(FeederSpec(vn_kv=115.0), 1.0) == 0.0  # above 69 kV: ineligible


def test_placements():
    s = FeederSpec(n_buses=12)  # 11 load buses
    assert der_buses(s, "uniform") is None
    assert der_buses(s, "end") == [11]
    assert der_buses(s, "tail_quarter") == [9, 10, 11]  # ceil(11 / 4) = 3
    assert der_buses(FeederSpec(n_buses=3), "tail_quarter") == [2]
    with pytest.raises(ValueError):
        der_buses(s, "middle")


def test_fault_screen_ratio_is_the_stiffness_identity():
    """fault / 15% = (0.10 / (0.15 k)) * S_fault,end / peak."""
    s = FeederSpec()
    for k in (1.1, 2.0):
        expect = (0.10 / (0.15 * k)) * fault_mva(s, s.length_km) / s.peak_load_mw
        assert fault_to_screen_ratio(s, k) == pytest.approx(expect)


def test_fast_track_set_is_the_tightest_limit():
    s = FeederSpec()
    for k in (1.1, 2.0, 5.0):
        got = fast_track_set_mw(s, s.length_km, k)
        assert got == min(fast_track_limit(s), eligibility_mw(s, s.length_km),
                          fault_screen_mw(s, s.length_km, k))


def test_tail_section_share():
    s = FeederSpec(n_buses=11, taper=0.0)  # 10 equal loads
    assert tail_section_share(s, 0.5) == pytest.approx(0.5)
    assert tail_section_share(s, 0.0) == 1.0
    assert tail_section_share(s, 1.0) == 1.0  # empty section: feeder-level reading
    head = FeederSpec(n_buses=11, taper=1.5)
    assert tail_section_share(head, 0.5) < 0.5


def test_moving_generation_outward_lowers_hosting_capacity():
    """First-order physics: voltage rise grows with electrical distance."""
    s = FeederSpec()
    uni = hosting_capacity(s).hosting_mw
    tail = hosting_capacity(s, der_buses=der_buses(s, "tail_quarter")).hosting_mw
    end = hosting_capacity(s, der_buses=der_buses(s, "end")).hosting_mw
    assert end < tail < uni
    n = s.n_buses - 1
    assert end / uni == pytest.approx((n + 1) / (2 * n), abs=0.05)


def test_hunt_default_placement_is_claim_two():
    s = FeederSpec()
    assert ratio_of(s) == ratio_of(s, "uniform")


# --- Results-file tests, added with siting_sweep.csv -------------------------

import importlib.util
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


def test_siting_predictions_were_committed_before_the_data():
    """'Pre-registered' is checkable: the prediction commit must be an ancestor."""
    if _git("rev-parse", "--git-dir").returncode != 0:
        pytest.skip("not a git checkout")
    first = lambda path: _git("log", "--diff-filter=A", "--format=%H", "--", path).stdout.split()
    prereg = first("docs/PREREGISTRATION-SITING.md")
    data = first("siting_sweep.csv") + first("siting_hunt.csv")
    if not prereg or not data:
        pytest.skip("history not available (shallow clone?)")
    for d in data:
        assert prereg[-1] != d
        assert _git("merge-base", "--is-ancestor", prereg[-1], d).returncode == 0


@pytest.fixture(scope="module")
def runner():
    return _load("run_siting")


@pytest.mark.parametrize("tag", ["regulated", "explicit"])
def test_uniform_baseline_is_what_the_code_produces(runner, tag):
    """evaluate_siting does not recompute uniform hosting capacity; it reads
    claim 1's column. That is only sound if the column is reproducible."""
    row, spec = runner.replay(tag)[0]
    assert hosting_capacity(spec).hosting_mw == pytest.approx(float(row.hosting_mw), abs=1e-9)


PREREG_COMMIT = "b0e8aff"  # docs/PREREGISTRATION-SITING.md


def _function_source(text: str, name: str) -> str:
    import ast
    tree = ast.parse(text)

    def named(n):
        if isinstance(n, ast.FunctionDef):
            return n.name == name
        if isinstance(n, ast.Assign):
            return any(getattr(t, "id", None) == name for t in n.targets)
        if isinstance(n, ast.AnnAssign):
            return getattr(n.target, "id", None) == name
        return False

    node = next(n for n in tree.body if named(n))
    return ast.get_source_segment(text, node)


@pytest.mark.parametrize("path,names", [
    ("src/hcsweep/siting.py", ["siting_stats", "der_buses", "fault_mva", "fault_screen_mw",
                               "eligibility_mw", "fast_track_set_mw", "tail_section_share",
                               "evaluate_siting", "FAULT_SCREEN_FRACTION",
                               "ELIGIBILITY_TABLE", "FAULT_MULTIPLES", "PLACEMENTS",
                               "MAINLINE_MILES"]),
    ("tools/run_siting.py", ["population", "hunt_corner", "replay",
                             "SWEEP_SEED"]),
])
def test_scoring_and_design_are_unchanged_since_preregistration(path, names):
    """'No placement, multiple, tolerance or scoring rule will be changed after
    seeing the data' is checkable: these functions must match the commit that
    registered them, character for character."""
    if _git("rev-parse", "--git-dir").returncode != 0:
        pytest.skip("not a git checkout")
    old = _git("show", f"{PREREG_COMMIT}:hc-sweep/{path}")
    if old.returncode != 0:
        pytest.skip("pre-registration commit not available (shallow clone?)")
    now = (ROOT / path).read_text()
    for name in names:
        assert _function_source(now, name) == _function_source(old.stdout, name), name


@pytest.mark.parametrize("doc", ["docs/PREREGISTRATION.md", "docs/PREREGISTRATION-SITING.md"])
def test_preregistrations_are_append_only(doc):
    """An outcome section may be added below a pre-registration; nothing above
    it may change. The text as first committed must be a prefix of the file."""
    if _git("rev-parse", "--git-dir").returncode != 0:
        pytest.skip("not a git checkout")
    added = _git("log", "--diff-filter=A", "--format=%H", "--", doc).stdout.split()
    if not added:
        pytest.skip("history not available (shallow clone?)")
    original = _git("show", f"{added[-1]}:hc-sweep/{doc}").stdout
    assert original, doc
    assert (ROOT / doc).read_text().startswith(original), f"{doc} was edited above its outcome"


# --- Results: reproduced from code, and the registered verdicts --------------

@pytest.fixture(scope="module")
def siting():
    return pd.read_csv(ROOT / "siting_sweep.csv")


@pytest.fixture(scope="module")
def hunt_row():
    return pd.read_csv(ROOT / "siting_hunt.csv").sort_values("min_ratio").iloc[0]


def test_siting_results_file_is_what_the_code_produces(runner, siting):
    """Recompute the row with the lowest end ratio from its replayed spec."""
    from hcsweep.siting import evaluate_siting
    row = siting.loc[(siting.hc_end_mw / siting.fast_track_mw).idxmin()]
    spec = dict((int(r.draw_index), s) for r, s in runner.replay(row.tag))[int(row.draw_index)]
    fresh = evaluate_siting(spec)
    for col in ("hc_end_mw", "hc_tail_quarter_mw", "fault_mva_end", "ft_set_end_k2_mw"):
        assert fresh[col] == pytest.approx(float(row[col]), abs=1e-9), col


def test_hunt_counterexample_is_what_the_code_produces(runner, hunt_row):
    spec = runner.spec_from_hunt(hunt_row)
    res = hosting_capacity(spec, der_buses=der_buses(spec, "end"))
    assert res.hosting_mw == pytest.approx(float(hunt_row.hc_end_mw), abs=1e-9)
    assert res.ratio < 1


def test_p4_end_share_of_uniform(siting):
    volt = siting[siting.binding_uniform == "voltage"]
    assert 0.50 <= (volt.hc_end_mw / volt.hc_uniform_mw).median() <= 0.65


def test_p5_screen_alone_conservative_on_every_sampled_feeder(siting):
    r = siting.hc_end_mw / siting.fast_track_mw
    assert (r >= 1).all() and 1.0 <= r.min() <= 1.6


def test_p6_directed_search_finds_a_permissive_feeder(hunt_row):
    assert hunt_row.min_ratio < 1


def test_p7_failed_and_the_findings_say_so(siting):
    binds = siting["fault_screen_end_k2_mw"] < siting.fast_track_mw
    assert binds.sum() > 0
    assert set(siting[binds].tag) == {"regulated"}
    text = " ".join((ROOT / "FINDINGS.md").read_text().split())
    assert "| 2 of 300, at k = 2.0 | **failed** |" in text


def test_p8_no_other_fast_track_screen_removes_the_counterexample(hunt_row):
    hc = hunt_row.hc_end_mw
    assert hunt_row.eligibility_end_mw > hc
    for k in ("1.1", "1.2", "1.5", "2", "5"):
        assert hunt_row[f"fault_screen_end_k{k}_mw"] > hc, k


def test_per_section_reading_catches_the_counterexample(runner, hunt_row):
    spec = runner.spec_from_hunt(hunt_row)
    allowance = hunt_row.fast_track_mw * tail_section_share(spec, 0.5)
    assert hunt_row.hc_end_mw > allowance


# --- The exploratory closed form ---------------------------------------------

def test_closed_form_reduces_to_the_stated_formula():
    """At 1.05 pu with no source impedance: (m / 0.15) c (1 + X/R tan phi)."""
    from hcsweep.headroom import end_ratio_analytic, load_center
    for taper, m in ((0.0, 0.3), (1.5, 0.2), (0.7, 0.45)):
        s = FeederSpec(ltc_setpoint_pu=1.05, taper=taper, min_daytime_load_frac=m)
        tan_phi = math.tan(math.acos(s.load_pf))
        expect = m / 0.15 * load_center(s) * (1 + tan_phi * s.x_ohm_per_km / s.r_ohm_per_km)
        assert end_ratio_analytic(s) == pytest.approx(expect, rel=1e-12)


def test_closed_form_at_the_rules_own_assumption_never_fails():
    """Minimum load 30% of peak and uniform load keep the ratio above 1."""
    from hcsweep.headroom import end_ratio_analytic
    for n in (6, 11, 16):
        for r, x in ((0.34, 0.28), (0.11, 0.45)):
            s = FeederSpec(n_buses=n, ltc_setpoint_pu=1.05, taper=0.0, min_daytime_load_frac=0.3,
                           r_ohm_per_km=r, x_ohm_per_km=x)
            assert end_ratio_analytic(s) > 1


def test_length_cancels_at_the_top_of_the_band():
    from hcsweep.headroom import end_ratio_analytic
    base = FeederSpec(ltc_setpoint_pu=1.05, taper=1.5, min_daytime_load_frac=0.2)
    vals = [end_ratio_analytic(FeederSpec(**{**base.__dict__, "length_km": L})) for L in (2, 8, 22)]
    assert max(vals) - min(vals) < 1e-12
    pf = [ratio_of(FeederSpec(**{**base.__dict__, "length_km": L, "peak_load_mw": 1.5}), "end")
          for L in (4.0, 12.0)]
    assert pf[0] == pytest.approx(pf[1], abs=0.02)


def test_closed_form_errs_low_never_high():
    from hcsweep.headroom import hosting_estimate_mw
    for s in (FeederSpec(), FeederSpec(explicit_source_impedance=True, sc_mva=60),
              FeederSpec(length_km=18, taper=1.2, ltc_setpoint_pu=1.045)):
        actual = hosting_capacity(s, der_buses=der_buses(s, "end")).hosting_mw
        assert hosting_estimate_mw(s) <= actual + 0.01


def test_analytic_headroom_matches_the_power_flow_across_the_population(runner):
    """Linearized headroom against the stored power-flow headroom, all 300
    feeders. The error is second order in the drop, so it is checked on the
    population the claim is about rather than on a hand-picked extreme."""
    from hcsweep.headroom import headroom_analytic_pu
    ex = pd.read_csv(ROOT / "siting_explore.csv")
    for tag in ("regulated", "explicit"):
        mine = ex[ex.source == tag].set_index("draw_index")
        for row, spec in runner.replay(tag):
            pf = float(mine.at[int(row.draw_index), "headroom_end_pu"])
            assert headroom_analytic_pu(spec) == pytest.approx(pf, abs=1e-3)


def test_guard_matches_readme_quotes_across_line_breaks(tmp_path):
    """Regression: README quotes were matched against raw text, so rewrapping a
    paragraph made a correct figure read as missing. Matching is now
    whitespace-normalised, as it already was for FINDINGS."""
    import os
    readme = (ROOT / "README.md").read_text()
    flat = " ".join(readme.split())
    assert "under 0.8% of voltage headroom" in flat
    rewrapped = tmp_path / "README.md"
    rewrapped.write_text(" ".join(readme.split(" ")).replace("under 0.8% of voltage",
                                                             "under 0.8% of\nvoltage"))
    script = tmp_path / "check_claims.py"
    src = (ROOT / "tools" / "check_claims.py").read_text()
    script.write_text(src.replace("ROOT = Path(__file__).resolve().parents[1]",
                                  f'ROOT = Path(r"{ROOT}")')
                         .replace('README = ROOT / "README.md"', f'README = Path(r"{rewrapped}")'))
    proc = subprocess.run([sys.executable, str(script)], capture_output=True, text=True,
                          env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert "cap_ce_headroom_max_pct" not in proc.stdout
