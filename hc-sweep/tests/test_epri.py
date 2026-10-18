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
