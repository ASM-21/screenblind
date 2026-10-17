"""Tests for the OpenDSS harness (claim 10, docs/PREREGISTRATION-EPRI.md).

These run without EPRI's circuits: on synthetic feeders, where the harness must
reproduce pandapower exactly, and on small circuits written here, where every
quantity is known by construction.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from hcsweep import dssfeeder, hosting
from hcsweep.dssfeeder import Connection, DSSFeeder, synthetic_dss
from hcsweep.feeder import FeederSpec, baseline_feasible
from hcsweep.hosting import hosting_capacity
from hcsweep.sweep import sample_spec


def _write(tmp_path, text, name="c.dss"):
    p = tmp_path / name
    p.write_text(text)
    return p


# --- the two engines agree where they must -----------------------------------

def _specs(n=8, seed=2026):
    rng = np.random.default_rng(seed)
    out = []
    while len(out) < n:
        spec = sample_spec(rng, explicit_source_impedance=len(out) % 2 == 1)
        if baseline_feasible(spec)[0]:
            out.append(spec)
    return out


@pytest.mark.parametrize("spec", _specs(), ids=lambda s: f"{s.n_buses}b-{s.length_km:.1f}km-"
                         f"{'explicit' if s.explicit_source_impedance else 'regulated'}")
def test_opendss_reproduces_pandapower_on_synthetic_feeders(spec, tmp_path):
    """Same feeder, same limits, same search: OpenDSS through this harness and
    pandapower through hosting.py must land on the same hosting capacity and
    the same binding limit. Agreement is to the two searches' tolerances."""
    ref = hosting_capacity(spec, tol_mw=0.001)
    f = DSSFeeder(_write(tmp_path, synthetic_dss(spec, spec.min_daytime_load_frac)), "line.s0")
    f.settle()
    f.place_weighted({Connection(f"b{i}.1.2.3", 3, spec.vn_kv, "wye"): 1.0
                      for i in range(1, spec.n_buses)})
    got = f.hosting(max(20.0 * spec.peak_load_mw, 5.0) * 1000.0, 1.0)
    assert got.binding == ref.binding
    assert got.hosting_kw / 1000.0 == pytest.approx(ref.hosting_mw, abs=0.002)


def test_the_search_is_the_audited_one():
    """Not a second search: the harness calls the same first-violation scan."""
    assert dssfeeder.first_violation is hosting.first_violation


# --- a small circuit where everything is known --------------------------------

def _shape(path):
    """8,760 hours: 1.0 at the yearly peak, 0.31 at noon on day 100 (the
    daytime minimum), 0.12 at 03:00 every night (lower, but not daytime)."""
    h = np.arange(8760)
    m = 0.6 + 0.2 * np.sin(2 * np.pi * h / 8760)
    m[h % 24 == 3] = 0.12
    m[100 * 24 + 12] = 0.31
    m[200 * 24 + 17] = 1.0
    path.write_text("\n".join(f"{x:.6f}" for x in m))
    return m


CIRCUIT = """
clear
new circuit.t basekv=12.47 pu=1.02 bus1=src r1=0 x1=0.001 r0=0 x0=0.001
new loadshape.ls npts=8760 interval=1 mult=(file={shape})
new line.head bus1=src bus2=a phases=3 length=0.1 units=km r1=0.2 x1=0.4 r0=0.2 x0=0.4 normamps=400
new transformer.reg phases=3 windings=2 buses=(a, ar) kvs=(12.47, 12.47) kvas=(10000, 10000) xhl=0.01
new regcontrol.reg transformer=reg winding=2 vreg=122 band=2 ptratio=60
new line.trunk bus1=ar bus2=b phases=3 length=4 units=km r1=0.2 x1=0.4 r0=0.2 x0=0.4 normamps=400
new line.lat bus1=b.1 bus2=c.1 phases=1 length=1 units=km r1=0.4 x1=0.5 r0=0.4 x0=0.5 normamps=200
new transformer.svc phases=1 windings=2 buses=(c.1, s.1.0) kvs=(7.2, 0.24) kvas=(50, 50) xhl=2
new load.res bus1=s.1 phases=1 kV=0.24 kW=30 kvar=10 yearly=ls
new load.big bus1=b phases=3 kV=12.47 kW=900 kvar=300 yearly=ls
new transformer.lreg phases=1 windings=2 buses=(b.2, br.2) kvs=(7.2, 7.2) kvas=(5000, 5000) xhl=0.01
new regcontrol.lreg transformer=lreg winding=2 vreg=122 band=2 ptratio=60
new line.j1 bus1=b.1 bus2=br.1 phases=1 switch=yes
new line.j3 bus1=b.3 bus2=br.3 phases=1 switch=yes
new line.tail bus1=br bus2=d phases=3 length=1 units=km r1=0.2 x1=0.4 r0=0.2 x0=0.4 normamps=400
new capacitor.cap bus1=d phases=3 kvar=300 kV=12.47
new capcontrol.cap capacitor=cap element=line.tail terminal=1 type=voltage ptratio=60 on=118 off=124
set voltagebases=[12.47, 0.24]
calcvoltagebases
"""


@pytest.fixture()
def small(tmp_path):
    m = _shape(tmp_path / "ls.txt")
    f = DSSFeeder(_write(tmp_path, CIRCUIT.format(shape=tmp_path / "ls.txt")), "line.head")
    return f, m


def test_light_load_is_the_daytime_minimum_not_the_nightly_one(small):
    f, m = small
    ll = f.light_load()
    assert ll["hour"] == 100 * 24 + 12
    assert ll["peak_kw"] == pytest.approx(930.0)
    assert ll["min_frac"] == pytest.approx(0.31)
    assert not ll["flat"]
    assert all(v == pytest.approx(0.31) for v in ll["mult"].values())


def test_flat_shapes_need_a_stated_fraction(tmp_path):
    spec = FeederSpec()
    f = DSSFeeder(_write(tmp_path, synthetic_dss(spec, 1.0)), "line.s0")
    with pytest.raises(ValueError):
        f.light_load()
    ll = f.light_load(min_load_frac=0.3)
    assert ll["flat"] and ll["min_frac"] == 0.3 and ll["hour"] == -1
    assert ll["peak_kw"] == pytest.approx(1000 * spec.peak_load_mw)


def test_generation_attaches_at_the_primary_of_each_service_transformer(small):
    f, _ = small
    conns = {r.name: r.connection for r in f.loads}
    assert conns["res"] == Connection("c.1", 1, 7.2, "wye")      # behind its transformer
    assert conns["big"].bus.split(".")[0] == "b" and conns["big"].phases == 3
    w = f.distributed_weights()
    assert sum(w.values()) == pytest.approx(930.0)
    assert w[conns["res"]] == pytest.approx(30.0)


def test_only_fully_regulated_buses_are_references(small):
    """A three-phase LTC-style regulator holds its bus; a single-phase regulator
    on one phase of a three-phase bus does not, so that bus is not a reference."""
    f, _ = small
    assert f.regulated_buses == {"ar"}
    assert f.partially_regulated_buses == {"br"}
    assert f.regulating_bus("d") == "ar"


def test_checks_cover_the_primary_only(small):
    f, _ = small
    watched = {f.node_bus[i] for i in f.primary_node_idx}
    assert "s" not in watched and {"a", "ar", "b", "c", "br", "d"} <= watched
    names = {f.pd_names[i] for i in f.monitored_idx}
    assert "transformer.svc" not in names           # service transformer
    assert "line.j1" not in names                   # a switch: its rating is a default
    assert {"line.head", "line.trunk", "line.lat", "line.tail", "transformer.reg"} <= names


def test_every_evaluation_starts_from_the_same_device_state(small):
    """Regulators tap and banks switch during a solve; restoring the settled
    light-load state first makes each answer independent of what was tried
    before it."""
    f, _ = small
    ll = f.light_load()
    f.apply_load_level(ll["mult"])
    f.settle()
    f.place_distributed()
    fresh = (f.evaluate(400.0), f.vmax_pu())
    f.evaluate(4000.0)                      # taps the line regulator, opens the bank
    again = (f.evaluate(400.0), f.vmax_pu())
    assert again[0] == fresh[0]
    assert again[1] == pytest.approx(fresh[1], abs=1e-7)   # to the solver's tolerance


def test_bank_configurations(small):
    import opendssdirect as dss
    f, _ = small
    f.apply_cap_config("fixed")
    dss.Capacitors.Name("cap")
    assert list(dss.Capacitors.States()) == [1]
    dss.CapControls.Name("cap")
    dss.Circuit.SetActiveElement("capcontrol.cap")
    assert not dss.CktElement.Enabled()
    f.compile()
    f.apply_cap_config("none")
    dss.Circuit.SetActiveElement("capacitor.cap")
    assert not dss.CktElement.Enabled()
    with pytest.raises(ValueError):
        f.apply_cap_config("switched")


def test_the_search_stops_at_the_first_violation(small, monkeypatch):
    """A violation that clears again at larger sizes is still the answer."""
    f, _ = small
    window = (300.0, 380.0)
    monkeypatch.setattr(f, "evaluate", lambda p: (False, "voltage") if window[0] < p < window[1]
                        else (True, "none"))
    res = f.hosting(2000.0, 1.0)
    assert res.hosting_kw == pytest.approx(window[0], abs=1.0)


# --- claim 8's estimate, generalized to a tree --------------------------------

def test_estimate_reduces_to_claim_8s_closed_form_on_a_trunk(tmp_path):
    """On a single trunk with an ideal substation, every region is one bus,
    and the estimate is min over the path of headroom V^2 / R: never above the
    POI-only form claim 8 used, and equal to it where the POI binds."""
    from hcsweep import epri
    spec = FeederSpec(length_km=14, ltc_setpoint_pu=1.05, taper=1.2, min_daytime_load_frac=0.2)
    path = _write(tmp_path, synthetic_dss(spec, spec.min_daytime_load_frac))
    f = DSSFeeder(path, "line.s0")
    r1 = f.positive_sequence_r1(sorted(f.buses | set(f.source_path_buses)))
    rpu = {b: r / f.kv_base_ll[b] ** 2 for b, r in r1.items()}
    f.compile()
    f.settle()
    base_v = f.node_voltages_pu()
    smax = epri.subtree_vmax(f, base_v)
    end = f"b{spec.n_buses - 1}"
    est, where = epri.headroom_estimate(f, end, base_v, smax, rpu)
    poi_only = 1000.0 * (1.05 - base_v[end]) / rpu[end]
    assert est <= poi_only + 1e-9
    seg = spec.length_km / (spec.n_buses - 1)
    assert rpu[end] * spec.vn_kv**2 == pytest.approx(spec.r_ohm_per_km * seg * (spec.n_buses - 1),
                                                      rel=1e-6)
    if where == end:
        assert est == pytest.approx(poi_only)


def test_estimate_errs_safe_against_the_power_flow_on_a_trunk(tmp_path):
    from hcsweep import epri
    for spec in _specs(4, seed=7):
        path = _write(tmp_path, synthetic_dss(spec, spec.min_daytime_load_frac))
        f = DSSFeeder(path, "line.s0")
        r1 = f.positive_sequence_r1(sorted(f.buses | set(f.source_path_buses)))
        rpu = {b: r / f.kv_base_ll[b] ** 2 for b, r in r1.items()}
        f.compile()
        f.settle()
        base_v = f.node_voltages_pu()
        smax = epri.subtree_vmax(f, base_v)
        end = f"b{spec.n_buses - 1}"
        est, _ = epri.headroom_estimate(f, end, base_v, smax, rpu)
        f.place_nodal(end)
        res = f.hosting(20000.0, 1.0)
        if res.binding == "voltage":
            assert est <= res.hosting_kw + 1.0


def test_headroom_estimate_units():
    # 1% headroom, 1 ohm, 12.47 kV: P = 0.01 * 12.47^2 / 1 MW
    assert dssfeeder.headroom_estimate_kw(0.01, 1.0, 12.47) == pytest.approx(1000 * 0.01 * 12.47**2)
    assert dssfeeder.headroom_estimate_kw(-0.01, 1.0, 12.47) == 0.0
    assert math.isinf(dssfeeder.headroom_estimate_kw(0.01, 0.0, 12.47))
