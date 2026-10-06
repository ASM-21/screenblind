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
