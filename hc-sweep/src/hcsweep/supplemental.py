"""The supplemental review's minimum-load screen, audited the same way.

Modeled, not measured: synthetic feeders. See the scope conditions in
FINDINGS.md.

A project that fails the Fast Track 15% screen is not rejected. Under FERC
Order No. 792 it may request supplemental review, whose quantitative screen
(SGIP section 2.4.4.1) allows aggregate generation up to **100% of the line
section's minimum load**, daytime minimum for solar without storage. In this
population daytime minimum load runs 20-55% of peak, so this screen allows
1.3 to 3.7 times what Fast Track allows. Everything else in this repository
asks whether the first screen is conservative. This asks about the one behind
it, which approves the larger projects.

Why it should usually hold. At exactly 100% of minimum load, total generation
equals total load, so the feeder exports nothing net. Voltage rise then needs
*spatial mismatch*: generation spread along the feeder while load concentrates
near the substation, so the far end exports locally. Breaking the screen should
therefore need both mismatch and little light-load headroom, which is what a
fixed capacitor bank removes.

Line sections. The rule applies to "all line sections bounded by automatic
sectionalizing devices upstream" of the project, not to the feeder as a
whole. With load concentrated near the substation, a downstream section holds
proportionally less load, so a per-section reading allows less. Both readings
are computed: the feeder-level one, which is what applies when the trunk has no
automatic sectionalizer, and a per-section one with a single sectionalizer at
the midpoint.
"""

from __future__ import annotations

import numpy as np

from .feeder import FeederSpec


def minimum_load_allowance(spec: FeederSpec) -> float:
    """Feeder-level screen: aggregate generation up to 100% of daytime minimum load, MW."""
    return spec.min_daytime_load_frac * spec.peak_load_mw


def sectioned_factor(spec: FeederSpec, cuts: list[float]) -> float:
    """Binding multiplier for automatic sectionalizers at fractions `cuts`.

    Each line section must keep its own share of generation under its own
    minimum load. With generation spread uniformly, section j carries a
    fraction of generation equal to its share of load buses, so the feeder
    total is capped at minimum_load * min_j(load share_j / bus share_j). With
    load concentrated near the substation the tail section always binds, which
    is why the position of the last device matters and the count does not.

    A cut that leaves no load bus downstream (possible with 6-16 bus feeders
    when a device sits very near the end) creates an empty section, which
    constrains nothing; such configurations are degenerate, not generous.
    """
    load = spec.load_profile()
    n = len(load)
    edges = sorted({0, n, *(int(round(c * n)) for c in cuts)})
    ratios = [
        (load[a:b].sum() / load.sum()) / ((b - a) / n)
        for a, b in zip(edges[:-1], edges[1:])
        if b > a
    ]
    return float(min(1.0, min(ratios)))


def section_factor(spec: FeederSpec, split: float = 0.5) -> float:
    """How much a midpoint sectionalizer tightens the screen, as a multiplier <= 1.

    With generation spread uniformly over the load buses, the downstream section
    carries a fraction `f_d` of it but only `share_d` of the load. Keeping that
    section's generation under its own minimum load caps the feeder total at
    minimum_load * share_d / f_d. The upstream reading (the whole feeder) caps
    it at minimum_load, so the binding cap is the smaller of the two.
    """
    load = spec.load_profile()
    n = len(load)
    k = int(round(split * n))
    f_d = (n - k) / n
    share_d = load[k:].sum() / load.sum()
    return float(min(1.0, share_d / f_d))


def minimum_load_allowance_sectioned(spec: FeederSpec, split: float = 0.5) -> float:
    return minimum_load_allowance(spec) * section_factor(spec, split)


def fast_track_to_minimum_load(ratio_fast_track: float, spec_min_frac: float) -> float:
    """Convert a hosting-capacity ratio against Fast Track into one against this screen.

    Fast Track allows 15% of peak; this screen allows min_frac of peak. The
    hosting capacity is the same physical quantity, so the ratio rescales.
    """
    return ratio_fast_track * 0.15 / spec_min_frac


__all__ = [
    "minimum_load_allowance",
    "sectioned_factor",
    "section_factor",
    "minimum_load_allowance_sectioned",
    "fast_track_to_minimum_load",
]


def _self_check() -> None:  # pragma: no cover - documentation aid
    s = FeederSpec(taper=0.0)
    assert np.isclose(section_factor(s), 1.0)
