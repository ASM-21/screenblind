"""Claim 10 on EPRI's test circuits (docs/PREREGISTRATION-EPRI.md).

Tests that need the circuits run once `tools/fetch_epri.py` has fetched them,
which CI and verify_all.sh do first; without them they skip and say why.
"""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

import pytest

from hcsweep import epri

ROOT = Path(__file__).resolve().parents[1]
needs_circuits = pytest.mark.skipif(not epri.available(),
                                    reason="EPRI circuits not fetched: python tools/fetch_epri.py")

# Structure recorded in the registration, before any result existed.
REGISTERED = {
    "ckt5": dict(three_phase_primary_buses=203, feeder_loads=1379, regulators=0, capacitors=4, capcontrols=4),
    "ckt7": dict(three_phase_primary_buses=200, feeder_loads=867, regulators=0, capacitors=2, capcontrols=2),
    "ckt24": dict(three_phase_primary_buses=379, feeder_loads=3890, regulators=1, capacitors=3, capcontrols=0),
    "J1": dict(three_phase_primary_buses=347, feeder_loads=1384, regulators=9, capacitors=5, capcontrols=3),
    "K1": dict(three_phase_primary_buses=204, feeder_loads=320, regulators=1, capacitors=1, capcontrols=0),
    "M1": dict(three_phase_primary_buses=261, feeder_loads=1469, regulators=1, capacitors=3, capcontrols=3),
}
REGISTERED_LIGHT_LOAD = {"ckt5": (6803, 0.2170), "ckt7": (6995, 0.4811), "ckt24": (6539, 0.2090)}


def test_six_circuits_with_pinned_provenance():
    assert [c.key for c in epri.CIRCUITS] == list(REGISTERED)
    assert len(epri.COMMIT) == 40
    lines = epri.MANIFEST.read_text().splitlines()
    assert lines[0].endswith("  License.txt")
    for c in epri.CIRCUITS:
        assert any(line.endswith(f"/{c.master}") for line in lines), c.key


def test_flat_levels_bracket_the_screens_design_assumption():
    assert epri.FLAT_MIN_LOAD_FRACS == (0.20, 0.30, 0.55)
    assert epri.REFERENCE_FLAT_FRAC == 0.30
    assert [epri.level_label(x) for x in epri.FLAT_MIN_LOAD_FRACS] == ["m20", "m30", "m55"]


@needs_circuits
def test_fetched_circuits_match_the_manifest_byte_for_byte():
    import importlib.util
    spec = importlib.util.spec_from_file_location("fetch_epri", ROOT / "tools" / "fetch_epri.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.verify() == []


@needs_circuits
@pytest.mark.parametrize("key", list(REGISTERED))
def test_structure_is_what_was_registered(key):
    c = epri.circuit(key)
    f = epri.load_feeder(c)
    inv = f.inventory()
    for k, v in REGISTERED[key].items():
        assert inv[k] == v, k
    # every customer load on the feeder found its primary attachment
    assert all(r.connection is not None for r in f.loads if r.in_feeder)
    # radial at the head, and nothing outside the feeder is checked
    assert f.head_up not in f.buses


@needs_circuits
@pytest.mark.parametrize("key", list(REGISTERED_LIGHT_LOAD))
def test_light_load_hours_are_what_was_registered(key):
    f = epri.load_feeder(epri.circuit(key))
    ll = f.light_load()
    hour, frac = REGISTERED_LIGHT_LOAD[key]
    assert ll["hour"] == hour and ll["hour"] % 24 in (10, 11, 12, 13)
    assert ll["min_frac"] == pytest.approx(frac, abs=5e-5)


@needs_circuits
def test_dpv_backbones_have_flat_shapes_and_get_three_levels():
    for key in ("J1", "K1", "M1"):
        c = epri.circuit(key)
        f = epri.load_feeder(c)
        assert [lab for lab, _, _ in epri.levels(c, f)] == ["m20", "m30", "m55"]
    for key in ("ckt5", "ckt7", "ckt24"):
        c = epri.circuit(key)
        assert epri.levels(c, epri.load_feeder(c)) == [("own", None, True)]


# --- Pre-registration discipline ----------------------------------------------

def _git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)


def _first_commit(path):
    return _git("log", "--diff-filter=A", "--format=%H", "--", path).stdout.split()


def _git_ok():
    return _git("rev-parse", "--git-dir").returncode == 0


def test_epri_predictions_were_committed_before_the_data():
    if not _git_ok():
        pytest.skip("not a git checkout")
    prereg = _first_commit("docs/PREREGISTRATION-EPRI.md")
    data = [_first_commit(p) for p in ("epri_distributed.csv", "epri_nodal.csv")]
    if not prereg or not all(data):
        pytest.skip("not committed yet, or history not available")
    for d in data:
        assert prereg[-1] != d[-1]
        assert _git("merge-base", "--is-ancestor", prereg[-1], d[-1]).returncode == 0


def _source(text, dotted):
    """Source of a top-level function or assignment, or of Class.method."""
    tree = ast.parse(text)
    head, _, rest = dotted.partition(".")
    for n in tree.body:
        if rest and isinstance(n, ast.ClassDef) and n.name == head:
            for m in n.body:
                if isinstance(m, ast.FunctionDef) and m.name == rest:
                    return ast.get_source_segment(text, m)
        if not rest and isinstance(n, ast.FunctionDef) and n.name == head:
            return ast.get_source_segment(text, n)
        if not rest and isinstance(n, (ast.Assign, ast.AnnAssign)):
            targets = n.targets if isinstance(n, ast.Assign) else [n.target]
            if any(getattr(t, "id", None) == head for t in targets):
                return ast.get_source_segment(text, n)
    raise KeyError(dotted)


PINNED = [
    ("src/hcsweep/epri.py", [
        "epri_stats", "distributed_row", "nodal_rows", "headroom_estimate", "subtree_vmax",
        "path_resistance_pu", "prepare", "levels", "level_label", "CIRCUITS", "COMMIT",
        "FLAT_MIN_LOAD_FRACS", "REFERENCE_FLAT_FRAC", "SEARCH_HI_PEAKS", "NODAL_HI_ALLOWANCES",
        "TOL_ALLOWANCE", "NODAL_CONFIGS", "HEADROOM_THRESHOLD", "CLAIM1_MEDIAN_RATIO",
        "P13B_CIRCUIT", "P13B_TOL", "UNSAFE_SHARE_MAX", "MIN_VOLTAGE_LIMITED",
        "MIN_SCORABLE_CIRCUITS", "NO_REGULATOR_CIRCUITS", "P15B_RANGE"]),
    ("src/hcsweep/dssfeeder.py", [
        "V_LIMIT_PU", "THERMAL_LIMIT_PCT", "PRIMARY_KV_LL", "UNBOUNDED_AMPS", "DAY_HOURS",
        "CAP_CONFIGS", "DSSFeeder.compile", "DSSFeeder._index", "DSSFeeder._index_nodes",
        "DSSFeeder._index_monitored", "DSSFeeder._index_loads", "DSSFeeder._primary_connection",
        "DSSFeeder._index_regulators_and_caps", "DSSFeeder.three_phase_primary_buses",
        "DSSFeeder.light_load", "DSSFeeder.apply_load_level", "DSSFeeder.apply_cap_config",
        "DSSFeeder.settle", "DSSFeeder.restore", "DSSFeeder.vmax_pu", "DSSFeeder.node_voltages_pu",
        "DSSFeeder.max_loading_pct", "DSSFeeder.check", "DSSFeeder._new_generator",
        "DSSFeeder.place_weighted", "DSSFeeder.distributed_weights", "DSSFeeder.place_nodal",
        "DSSFeeder.set_generation_kw", "DSSFeeder.evaluate", "DSSFeeder.hosting",
        "DSSFeeder.positive_sequence_r1", "DSSFeeder.ancestors", "DSSFeeder.subtree"]),
    ("tools/run_epri.py", ["nodal_plan", "rows_distributed", "rows_nodal", "NODAL_SENSITIVITY"]),
    ("src/hcsweep/hosting.py", ["first_violation", "PATH_SCAN_STEPS", "FAST_TRACK_FRACTION"]),
]


# The one edit made to registered code, recorded in the registration's
# amendment section before the data were committed: (path, name) -> (registered
# text, replacement). The pinning test applies exactly this and nothing else.
AMENDED = {
    ("src/hcsweep/dssfeeder.py", "DSSFeeder.check"): (
        "        dss.Solution.Solve()\n",
        "        try:\n"
        "            dss.Solution.Solve()\n"
        "        except Exception as exc:\n"
        "            # DSS-Extensions raises, rather than returning, when the control\n"
        "            # loop hits its iteration cap; the registered rule counts that as\n"
        "            # non-convergence (docs/PREREGISTRATION-EPRI.md, amendment).\n"
        "            if exc.args[:1] != (MAX_CONTROL_ITERATIONS_ERROR,):\n"
        "                raise\n"
        "            return False, \"nonconvergence\"\n",
    ),
}


@pytest.mark.parametrize("path,names", PINNED, ids=[p for p, _ in PINNED])
def test_epri_scoring_and_search_are_unchanged_since_registration(path, names):
    if not _git_ok():
        pytest.skip("not a git checkout")
    added = _first_commit("docs/PREREGISTRATION-EPRI.md")
    if not added:
        pytest.skip("not registered yet, or history not available")
    old = _git("show", f"{added[-1]}:hc-sweep/{path}")
    if old.returncode != 0:
        pytest.skip("history not available")
    now = (ROOT / path).read_text()
    for name in names:
        registered = _source(old.stdout, name)
        if (path, name) in AMENDED:
            before, after = AMENDED[(path, name)]
            assert registered.count(before) == 1, name
            registered = registered.replace(before, after)
        assert _source(now, name) == registered, name


def test_the_amendment_is_recorded_in_the_registration():
    text = (ROOT / "docs" / "PREREGISTRATION-EPRI.md").read_text()
    assert "## Amendment" in text and "Max Control Iterations Exceeded" in text
    assert len(AMENDED) == 1


class _FakeSolution:
    """Stands in for opendssdirect.Solution so the error path runs without a circuit."""
    def __init__(self, number):
        self.number = number

    def Solve(self):
        from dss import DSSException
        raise DSSException(self.number, "raised by the test")


@pytest.mark.parametrize("number,expect", [(485, (False, "nonconvergence")), (302, None)])
def test_only_the_control_iteration_error_counts_as_nonconvergence(monkeypatch, number, expect):
    import opendssdirect
    from hcsweep.dssfeeder import MAX_CONTROL_ITERATIONS_ERROR, DSSFeeder
    assert MAX_CONTROL_ITERATIONS_ERROR == 485
    monkeypatch.setattr(opendssdirect, "Solution", _FakeSolution(number))
    if expect is None:
        with pytest.raises(Exception, match="raised by the test"):
            DSSFeeder.check(object())
    else:
        assert DSSFeeder.check(object()) == expect


@needs_circuits
def test_the_bus_that_stopped_the_run_now_counts_its_unsettled_size_as_a_violation():
    """J1 as modeled, 30%: at bus b18902 the control loop does not settle at the
    search's upper bound. That size is a violation (voltage already binds far
    below it), and the bus gets a hosting capacity instead of an exception."""
    c = epri.circuit("J1")
    f, ll = epri.prepare(c, "modeled", epri.REFERENCE_FLAT_FRAC)
    allowance = 0.15 * ll["peak_kw"]
    f.place_nodal("b18902")
    assert f.evaluate(epri.NODAL_HI_ALLOWANCES * allowance) == (False, "nonconvergence")
    res = f.hosting(epri.NODAL_HI_ALLOWANCES * allowance, epri.TOL_ALLOWANCE * allowance)
    assert res.binding == "voltage" and 1.0 < res.hosting_kw / allowance < 5.0


def test_epri_registration_is_append_only():
    if not _git_ok():
        pytest.skip("not a git checkout")
    added = _first_commit("docs/PREREGISTRATION-EPRI.md")
    if not added:
        pytest.skip("not registered yet")
    original = _git("show", f"{added[-1]}:hc-sweep/docs/PREREGISTRATION-EPRI.md").stdout
    assert (ROOT / "docs" / "PREREGISTRATION-EPRI.md").read_text().startswith(original)


# --- Results: the registered verdicts, and rows reproduced from code ----------

@pytest.fixture(scope="module")
def results():
    import pandas as pd
    dist, nodal = ROOT / "epri_distributed.csv", ROOT / "epri_nodal.csv"
    if not (dist.exists() and nodal.exists()):
        pytest.skip("results not generated yet")
    return pd.read_csv(dist), pd.read_csv(nodal)


def test_every_planned_run_is_in_the_results(results):
    dist, nodal = results
    assert len(dist) == 3 * (3 + 3 * 3)        # three configs; one level or three
    planned = {"ckt5": 2, "ckt7": 2, "ckt24": 2, "J1": 4, "K1": 4, "M1": 4}
    for key, runs in planned.items():
        n = REGISTERED[key]["three_phase_primary_buses"]
        assert len(nodal[nodal.circuit == key]) == runs * n, key
    assert not nodal.duplicated(["circuit", "config", "level", "bus"]).any()


def test_verdicts_are_what_findings_reports(results):
    s = epri.epri_stats(*results)
    assert (s["p12_held"], s["p12b_held"], s["p13_held"], s["p13b_held"]) == (True, True, True, True)
    assert (s["p14_held"], s["p15_held"], s["p15b_held"]) == (False, False, True)
    assert s["dist_nonconvergence"] == 0 and s["nodal_nonconvergence"] == 1


def test_the_one_unsettled_result_is_in_a_run_no_prediction_scores(results):
    """Non-convergence decided one hosting capacity, in J1's 55% sensitivity run
    with banks out; P12-P15 score the reference level only, P12 and P13 the
    distributed results, so no verdict depends on how it is counted."""
    _, nodal = results
    nc = nodal[nodal.binding == "nonconvergence"]
    assert len(nc) == 1
    row = nc.iloc[0]
    assert (row.circuit, row.config, row.level, bool(row.reference)) == ("J1", "none", "m55", False)
    assert row.ratio > 1


def test_p14_fails_only_behind_ckt24s_step_down_transformers(results):
    import pandas as pd
    _, nodal = results
    nv = nodal[(nodal.config == "none") & nodal.reference]
    fails = nv[nv.ratio < 1]
    assert set(fails.circuit) == {"ckt24"} and set(fails.binding) == {"thermal"}
    pockets = pd.read_csv(ROOT / "epri_pockets.csv")
    assert set(pockets.kva) == {2500.0}
    assert pockets.failing_buses_inside.sum() == len(fails)
    # read per line section, with the step-down transformer as the boundary,
    # every one of those buses hosts far more than its section's allowance
    assert fails.hosting_kw.min() > 10 * pockets.section_allowance_kw.max()


def test_p15_misses_are_the_worst_phase_rising_faster(results):
    """Exploratory: on ckt5 the worst phase rises more than positive-sequence
    resistance predicts; dividing the estimate by that factor removes every
    miss, on every circuit."""
    import pandas as pd
    pr = pd.read_csv(ROOT / "epri_phase_rise.csv")
    assert (pr.corrected_error <= 0).all()
    c5 = pr[pr.circuit == "ckt5"]
    assert c5.mean_phase_over_positive.median() == pytest.approx(1.0, abs=0.02)
    assert c5.max_phase_over_positive.min() > 1.0


@needs_circuits
def test_distributed_row_reproduces_from_code(results):
    dist, _ = results
    c = epri.circuit("K1")
    row = epri.distributed_row(c, "none", "m30", 0.30, True)
    stored = dist[(dist.circuit == "K1") & (dist.config == "none") & (dist.level == "m30")].iloc[0]
    assert row["hosting_kw"] == pytest.approx(stored.hosting_kw, rel=1e-9)
    assert row["binding"] == stored.binding


@needs_circuits
@pytest.mark.parametrize("key,bus", [("ckt24", "n1325371"), ("ckt5", None)])
def test_nodal_rows_reproduce_from_code(results, key, bus):
    _, nodal = results
    c = epri.circuit(key)
    stored = nodal[(nodal.circuit == key) & (nodal.config == "none") & nodal.reference]
    if bus is None:  # the bus where the estimate overshoots the power flow most
        s = stored[stored.binding == "voltage"]
        bus = s.loc[(s.estimate_kw / s.hosting_kw).idxmax(), "bus"]
    f = epri.load_feeder(c)
    skip = set(f.three_phase_primary_buses()) - {bus}
    level = stored.level.iloc[0]
    frac = None if level == "own" else epri.REFERENCE_FLAT_FRAC
    rows = list(epri.nodal_rows(c, "none", level, frac, True, epri.path_resistance_pu(c), skip=skip))
    assert len(rows) == 1
    want = stored[stored.bus == bus].iloc[0]
    assert rows[0]["hosting_kw"] == pytest.approx(want.hosting_kw, rel=1e-9)
    assert rows[0]["estimate_kw"] == pytest.approx(want.estimate_kw, rel=1e-9)
    assert rows[0]["binding"] == want.binding


def test_every_failing_bus_is_caught_by_the_section_reading_and_eligibility():
    """Exploratory (FINDINGS claim 10): read per line section, or capped by the
    section 2.1 eligibility table, no Fast Track project at ckt24's failing
    buses exceeds what they host; the fault-current screen needs a fault
    multiple of 1.5."""
    import pandas as pd
    sc = pd.read_csv(ROOT / "epri_pocket_screens.csv")
    assert len(sc) == 27 and set(sc.circuit) == {"ckt24"}
    assert (sc.section_allowance_kw < sc.hosting_kw).all()
    assert (sc.miles_from_substation > 2.5).all()
    assert (sc.eligibility_mainline_near_kw == 2000.0).all()
    assert (sc.eligibility_mainline_near_kw < sc.hosting_kw).all()
    assert (sc["fault_screen_kw_k1.5"] < sc.hosting_kw).all()
    assert (sc["fault_screen_kw_k1.1"] > sc.hosting_kw).all()


@needs_circuits
@pytest.mark.parametrize("bus", ["b18884", "b18902"])
def test_j1_modeled_rows_reproduce_either_side_of_the_amendment(results, bus):
    """b18884 was the first bus computed after the amendment, b18902 the one that
    stopped the run; the first row of the run was computed before it. All
    three reproduce from the amended code."""
    _, nodal = results
    stored = nodal[(nodal.circuit == "J1") & (nodal.config == "modeled")]
    c = epri.circuit("J1")
    f = epri.load_feeder(c)
    for b in (stored.bus.iloc[0], bus):
        skip = set(f.three_phase_primary_buses()) - {b}
        rows = list(epri.nodal_rows(c, "modeled", "m30", epri.REFERENCE_FLAT_FRAC, True,
                                    epri.path_resistance_pu(c), skip=skip))
        want = stored[stored.bus == b].iloc[0]
        assert rows[0]["hosting_kw"] == pytest.approx(want.hosting_kw, rel=1e-9)
        assert rows[0]["binding"] == want.binding


# --- The audit (exploratory): no result skips a violation ----------------------

def _audit_tool():
    import importlib.util
    spec = importlib.util.spec_from_file_location("audit_epri", ROOT / "tools" / "audit_epri.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_no_stored_epri_result_skips_a_violation():
    import pandas as pd
    tool = _audit_tool()
    audit = pd.read_csv(ROOT / "epri_audit.csv", **tool.READ)
    assert len(tool.skipped(audit)) == 0
    # every result the audit is meant to cover was covered
    want = tool.audit_targets(tool.results())
    have = set(map(tuple, audit[tool.KEY].astype(str).values))
    assert set(map(tuple, want[tool.KEY].astype(str).values)) <= have


def test_the_walk_found_no_failure_the_results_do_not_already_report():
    import pandas as pd
    tool = _audit_tool()
    walk = pd.read_csv(ROOT / "epri_walk.csv", **tool.READ)
    failed = walk[walk.walk_binding != "none"]
    assert (pd.to_numeric(failed.ratio) < 1).all()
    assert len(walk) == len(tool.walk_targets(tool.results()))


def test_the_correction_changed_only_the_logged_cells():
    """Against the results as first committed: only the cells
    epri_corrections.csv names differ, and each holds the logged value."""
    import io
    import pandas as pd
    if not _git_ok():
        pytest.skip("not a git checkout")
    log = pd.read_csv(ROOT / "epri_corrections.csv", dtype=str, keep_default_na=False)
    for name in ("epri_distributed.csv", "epri_nodal.csv"):
        first = _first_commit(name)
        if not first:
            pytest.skip("history not available")
        old = pd.read_csv(io.StringIO(_git("show", f"{first[-1]}:hc-sweep/{name}").stdout),
                          dtype=str, keep_default_na=False)
        now = pd.read_csv(ROOT / name, dtype=str, keep_default_na=False)
        assert old.shape == now.shape
        diff = {(i, col) for col in old.columns for i in old.index[old[col] != now[col]]}
        mine = log[log.file == name]
        # a logged cell whose value did not change (a binding limit that stayed
        # voltage) is still logged, so the log is a superset of the diff
        assert len(diff) == int((mine.old != mine.new).sum())
        for r in mine.itertuples():
            sel = (now.circuit == r.circuit) & (now.config == r.config) & (now.level == r.level)
            if "bus" in now.columns:
                sel &= now.bus == r.bus
            (i,) = now.index[sel]
            assert ((i, r.column) in diff) == (r.old != r.new)
            assert now.loc[i, r.column] == r.new and old.loc[i, r.column] == r.old


@needs_circuits
def test_every_correction_is_what_the_correction_search_produces():
    import pandas as pd
    from hcsweep.hosting import FAST_TRACK_FRACTION
    tool = _audit_tool()
    log = pd.read_csv(ROOT / "epri_corrections.csv", dtype=str, keep_default_na=False)
    audit = pd.read_csv(ROOT / "epri_audit.csv", **tool.READ)
    for (circuit, config, level, bus), g in log.groupby(["circuit", "config", "level", "bus"]):
        f, ll = epri.prepare(epri.circuit(circuit), config, tool._frac(level))
        allowance = FAST_TRACK_FRACTION * ll["peak_kw"]
        if bus:
            f.place_nodal(bus)
        else:
            f.place_distributed()
        new = float(g[g.column == "hosting_kw"].new.iloc[0])
        # the corrected size passes, and the audit of it found nothing to skip
        assert f.evaluate(new) == (True, "none")
        assert f.evaluate(new + epri.TOL_ALLOWANCE * allowance)[0] is False
        row = audit[(audit.circuit == circuit) & (audit.config == config)
                    & (audit.level == level) & (audit.bus == bus)]
        assert float(row.hosting_kw.iloc[0]) == pytest.approx(new, rel=1e-12)


# --- The guard: claim 10's tables and verdicts cannot drift silently ---------

@pytest.fixture(scope="module")
def guard():
    import importlib.util
    spec = importlib.util.spec_from_file_location("cc_epri", ROOT / "tools" / "check_claims.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, mod.compute()


def _tree(tmp_path, edits):
    """A copy of the three documents the structure check reads, with `edits`
    applied; each edit must change the text, or the test proves nothing."""
    (tmp_path / "docs").mkdir()
    for rel in ("FINDINGS.md", "README.md", "docs/PREREGISTRATION-EPRI.md"):
        text = (ROOT / rel).read_text()
        for path, old, new in edits:
            if path == rel:
                assert text.count(old) == 1, old
                text = text.replace(old, new)
        (tmp_path / rel).write_text(text)
    return tmp_path


def test_guard_passes_the_documents_as_committed(guard):
    mod, vals = guard
    assert mod.check_epri_structure(vals) == []


@pytest.mark.parametrize("edit,expect", [
    (("FINDINGS.md", "| ckt24 | 0.56% | 5.80x | 2.51x |", "| ckt24 | 0.56% | 5.80x | 5.87x |"),
     "table, ckt24"),
    (("FINDINGS.md", "among 32 | held, untested |", "among 32 | held |"), "P13's verdict"),
    (("docs/PREREGISTRATION-EPRI.md", "| P14 | **Failed** |", "| P14 | **Held** |"),
     "P14 must read"),
    (("README.md", "five of\nseven predictions held", "six of\nseven predictions held"),
     "README must say"),
])
def test_guard_catches_a_drifted_table_cell_or_verdict(guard, tmp_path, monkeypatch, edit, expect):
    """The first case is the correction reverted in prose: the guard must
    notice that ckt24's banks-in figure went back to the skipped value."""
    mod, vals = guard
    root = _tree(tmp_path, [edit])
    monkeypatch.setattr(mod, "ROOT", root)
    monkeypatch.setattr(mod, "README", root / "README.md")
    failures = mod.check_epri_structure(vals)
    assert any(expect in f for f in failures), failures
