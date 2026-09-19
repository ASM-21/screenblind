# hc-sweep

**How conservative is the 15%-of-peak interconnection screen? Measured across
360 simulated feeders: median 8x, never below 1.4x, no counterexample.**

Scope, because the name is now ambiguous: this is the **SGIP Fast Track screen,
section 2.2.1.2**, the 15%-of-peak-load eligibility screen for small generator
interconnection. It is **not** the 2025-2026 FERC large-load expedited
interconnection tracks (show-cause orders of 18 June 2026), which are
transmission-level and unrelated.

**That the screen is conservative is not a new finding.** EPRI showed a 12.47 kV
feeder hosting PV to 70% of peak (~4.7x the allowance) in 2013; Sandia/EPRI
documented it across 16 feeders; California replaced the screen operationally
with Integration Capacity Analysis (CPUC Resolution E-5172). See
[LITERATURE.md](LITERATURE.md) for the full record and citations.

What was missing was the *distribution*. Published multiples are single-feeder
or small-sample. This measures the screen against a controlled population of
360 synthetic feeders and then actively hunts for a counterexample.

The screen's conservatism is structural, not accidental. It derives from a chain
of rules of thumb: minimum load on a radial circuit is typically ~30% of annual
peak, backfeed concern begins near 50% of minimum load, so 50% x 30% = 15% of
peak (PG&E DIH #094680; NREL/TP-5500-56790, pp. 22-24). Two conservative
approximations compound.

**Sharpest result:** the screen was conservative in every one of 360 feeders,
by a median factor of **8x** and never less than **1.4x**, and it stays
conservative after adding mid-line voltage regulators, volt-var control, and a
directed adversarial search. Along the way the audit found that two pandapower
parameters (`s_sc_max_mva` and a transformer's `tap_changer_type`) are silently
ignored by the power flow, so a model can appear to vary source strength or
tap position while varying nothing at all.

```bash
pip install -e . && pip install pytest
python -m pytest -q            # 56 tests
python tools/check_claims.py   # verifies every number in this README
```

> **Personal project, not employer work.** This repository is written and
> maintained by Andrew Morrissey in a personal capacity. It is not affiliated
> with, reviewed by, endorsed by, or a work product of any employer, and it
> does not represent any employer's position.
>
> It uses only public data and synthetic models. **No non-public, proprietary,
> customer, or utility-internal data is used anywhere in this repository**, and
> none of it was produced using employer time, equipment, or systems. Where a
> tariff, feeder or grid is described, it is either published public data or a
> synthetic construct, and every module says which at the top of the file.

## Layout

```
src/hcsweep/
  feeder.py     parameterized radial feeder; stiffness as a continuous variable
  hosting.py    hosting-capacity bisection vs. the Fast Track screen
  sweep.py      randomized population sampling with baseline-validity rejection
  controlled.py one-factor-at-a-time experiments
  hunt.py       adversarial counterexample search
  voltvar.py    IEEE 1547-2018 volt-var droop, fixed-point solve, uplift
  regulator.py  32-step mid-line voltage regulator, two reverse-flow modes
tools/          run_sweep.py, run_voltvar.py, run_regulator.py (all resumable),
                make_*_figures.py, check_claims.py
tests/          56 tests
figures/        8 figures
```

## Findings

**1. The Fast Track screen was conservative in every feeder tested: 300 of 300.**
The ratio of physical hosting capacity to the 15% allowance ranged from
**2.30x** to **41.24x**, median **8.03x**. Track 2's three archetypes spanned
4.9x to 9.7x, so **three feeders understated the real spread by roughly a
factor of four.** The direction was right; the magnitude was not.

**2. The stiffness claim survived, and got stronger under control.** Screen
conservatism against feeder-end impedance correlates at **-0.39** raw, rising
to **-0.53** once peak load is partialled out. Load was *masking* the stiffness
effect, not manufacturing it. This is the opposite of what happened in the
atlas, and worth stating plainly: the claim I set out to falsify held up.

**3. But one of its two mechanisms does nothing.** Splitting stiffness into its
parts, with load controlled:

| Component | Partial correlation with ratio |
|---|---|
| Line impedance (length × per-km Z) | **-0.54** |
| Source impedance (short-circuit strength) | **-0.07** |

"Stiffer feeder" is almost entirely a line-length story. An archetype that
distinguished rural from urban partly through short-circuit MVA was varying a
parameter with essentially no effect on the outcome.

**4. The reason is a modeling trap worth propagating.** pandapower's `ext_grid`
is an ideal slack bus at fixed voltage, and **`s_sc_max_mva` is consumed only
by short-circuit calculations, never by `runpp`.** Sweeping it from 60 to 600
MVA moved hosting capacity by exactly 1.000x. A hosting-capacity model that
sets `sc_mva` and expects source strength to matter is silently varying
nothing.

This repo therefore models the substation two ways, as an explicit switch:

- **regulated** (default): ideal slack. Defensible — an LTC genuinely does
  absorb source strength — but source strength then has *zero* effect.
- **explicit source impedance**: the impedance implied by `sc_mva` becomes a
  real branch. Source strength recovers a modest effect (1.23x over the full
  range), still well short of line length (1.8x).

Both sweeps (150 feeders each) reach the same conclusions, so the finding is
not an artifact of either choice.
Pinned by `test_sc_mva_does_nothing_in_power_flow`.

**5. A confound the archetypes could not have separated.** Peak load appears to
predict the ratio at **-0.34**, close to stiffness's -0.39. But peak load is in
the ratio's denominator by construction, since Fast Track allows 15% of peak.
Holding the electrical feeder fixed and sweeping load, hosting capacity *rises*
(more load absorbs more DER) while the ratio *falls*. Most of the load
"effect" is arithmetic. The archetypes bundled stiffness and load together
("urban" meant stiff **and** heavily loaded), so no amount of staring at three
points would have untangled them.

**6. Directed search beat random sampling and still found nothing.** Coordinate
descent from adversarial corners drove the ratio down to **1.43x**, well below
the random-sample minimum of 2.30x, but never below 1. The search also
corrected an intuition of mine: it minimizes the ratio by driving load *down*,
not up. Low load shrinks the 15% allowance, but it shrinks minimum daytime load
faster, so overvoltage binds sooner and capacity falls quicker than the
allowance does.

**No counterexample was found within the sampled ranges.** That is a bounded
negative result, not a general one. See the scope section.

## The volt-var audit

Track 2 also reported a **2.41x** hosting-capacity uplift from volt-var on its
voltage-limited archetype and **0.99x** on its thermally-limited one, from one
feeder each. Tested against 90 feeders, paired row-for-row with the unity-power-
factor population:

**7. The conditional structure held perfectly.** All 80 voltage-limited feeders
gained (minimum 1.021x); all 10 thermally-limited feeders lost (maximum
**0.997x**, median 0.987x). No exceptions in either direction. The mechanism
predicts exactly this: absorbed vars are still current in the conductor, so
where the thermal limit binds first, volt-var adds loading and buys nothing.
Track 2's 0.99x reproduces closely.

**8. But 2.41x is a tail value, not a typical one.** The voltage-limited
population runs 1.021x to 6.974x with a median of **1.485x**. Track 2's figure
sits at the **95th percentile**: only 5% of voltage-limited feeders do that
well. Same failure as the stiffness claim, one archetype's number reported as
though representative.

**9. Any volt-var benefit is contingent on an inverter sizing assumption that
is easy to leave unstated.** Reactive capability is bounded by the inverter's
apparent-power circle, so at S/P = 1.00 an inverter at full real output has
**exactly zero** var headroom and the uplift is **exactly 1.0000**. Delivering
IEEE 1547's 44% reactive requirement at full output needs
S/P >= 1/sqrt(1 - 0.44^2) = **1.1136**. A model that reports a volt-var benefit
without stating inverter sizing has not reported enough to reproduce its own
number.

**10. The useful oversizing range is narrow, because the binding constraint
moves.** Uplift climbs 1.000 -> 1.331 -> 1.565 across S/P 1.00 to 1.06, then
saturates and edges down. Past S/P 1.09 the constraint switches to thermal and
further inverter headroom buys nothing. Across the population, **30 of 90**
feeders switched from voltage-bound to thermally-bound under volt-var. The
switch is one-directional, since volt-var trades voltage headroom for conductor
current.

**11. The droop does not always settle.** On 2 of 90 feeders, both the longest
and highest-impedance in the sample, the volt-var fixed-point loop oscillates
rather than converging: Q moves V, which moves Q, and on a weak feeder that
gain can exceed one. These are reported as `nonconvergence` and counted as
infeasible, so they understate capacity rather than inflating it.

## The regulator robustness check

The population sweep rejected 58% of drawn feeders as infeasible at peak, most
for undervoltage on long runs. But a real long feeder does not sit undervolted:
it gets a mid-line regulator. Excluding those feeders biased the sample toward
short ones, which is the exact error this repo exists to catch, so the audit
had to be run against itself.

Sixty feeders, gated on feasibility *with* a regulator, each evaluated under
both control modes on the same spec.

**12. The null result survives, and the added feeders are not close calls.**
Minimum ratio **3.34x** with a bidirectional regulator and **1.92x** with a
locked one, against 2.30x unregulated. Nothing fell below 1 in either mode.
Regulators rescue **20% of the sample**, and those feeders are longer (13.8 km
median vs 10.4 km), so the earlier population really was biased short, just not
in a way that concealed a counterexample. Even the adversarial minimum feeder
moves *away* from the screen once regulated, 1.43x to 1.56x.

**13. Losing reverse-flow detection costs a median 22% of hosting capacity**,
up to 59% on the worst feeder. A unidirectional regulator freezes its tap when
DER reverses power flow through it, and every feeder in the sample was worse
off for it. That is a concrete argument for reverse-power-aware controls on any
feeder taking DER, and it is invisible to a screen that looks only at nameplate
against peak load.

**14. A second pandapower trap, same class as the first.** In pandapower 3.x a
transformer's `tap_changer_type` defaults to NaN, and with it unset **every tap
position is silently ignored**. The regulator is electrically present and
completely inert. Like `s_sc_max_mva`, it fails by doing nothing rather than by
raising. Pinned by `test_tap_changer_type_must_be_set`.

### An assumption that produced a false headline

The first version of the locked mode froze the tap at its **peak-load**
position and reported **31 of 60 feeders below the screen**, which would have
been the counterexample the entire adversarial search had failed to find.

It was wrong. A unidirectional regulator still regulates perfectly well under
forward flow, so by midday it has already tapped down as load fell. Freezing at
the peak tap models a regulator with no control at all, not one without
reverse-power detection. Locking at the correct point, the tap held at minimum
daytime load just before DER reverses flow, moved one test feeder from tap -11
to -3 and its ratio from 0.00 to 3.55.

The dramatic result was an artifact of the assumption. It is documented here
rather than deleted because the failure mode is the repo's whole subject, and
because a reader has no other way to know the choice was load-bearing.
Pinned by `test_lock_point_is_pre_der_not_peak`.

## Scope of the null result

The search covers the parameter box in `sweep.RANGES`: 12.47 kV radial feeders,
2-22 km, 50-600 MVA source, 1.5-14 MW peak, 336-477 ACSR-class mains, uniform
to strongly head-weighted load. Outside that box the result says nothing. In
particular it does not cover:

- meshed or networked secondary systems
- switched capacitor banks (mid-line regulators are now covered)
- DER concentrated at a single point rather than distributed along the trunk
- inverter volt-var or volt-watt control, which track 2 found gives 2.41x
  uplift on voltage-limited feeders and ~1.0x on thermally-limited ones
- unbalanced or single-phase laterals; everything here is balanced three-phase

**58% of randomly drawn parameter combinations fail baseline feasibility** and
are discarded before scoring. The realizable feeder space is much narrower than
the stated ranges, which is itself a caveat on any sweep of this kind.

## Method notes

**Feeders are rejected before scoring if they violate ANSI C84.1 Range A at
peak with no DER.** A spec that is already infeasible is not a conservative
test case, it is an invalid one, and letting it through would put meaningless
hosting-capacity numbers in the sample.

**Hosting capacity is evaluated at minimum daytime load**, since overvoltage
binds when DER output is high and load is low. Evaluating at peak overstates
capacity, and a test pins the direction.

**Reverse power flow is reported but excluded from the headline number**, the
same call track 2 made. On a radial feeder the substation reverse-power
criterion collapses to minimum daytime load, which is a property of the load
profile rather than the feeder's electrical capability.

**Sampling is independent per parameter**, deliberately breaking the
correlations real archetypes have. That is what makes attribution possible and
produces combinations no archetype covers.

**Voltage binds in 91% of feeders**, thermal in 9%, so most of the screen's
conservatism is a voltage-headroom story.

## Guarding the prose

The claim being audited here lived in a README, where nothing tested it.
`tools/check_claims.py` pairs each quoted figure with the code that recomputes
it, and additionally fails if the prose ever overstates the null result into a
proof, or drops the scoping language:

```bash
python tools/check_claims.py          # verify prose vs code
python tools/check_claims.py --emit   # dump current values
```

## Usage

```bash
python tools/run_sweep.py --tag regulated --target 150 --chunk 50
python tools/run_sweep.py --tag explicit --target 150 --chunk 50 --explicit
python -m pytest -q                   # 56 passed
python tools/run_voltvar.py --chunk 12        # ~20 s per feeder
python tools/run_regulator.py --chunk 20     # ~11 s per feeder
python tools/make_figures.py
python tools/make_voltvar_figures.py
python tools/make_regulator_figures.py
python tools/check_claims.py
```

`run_sweep.py` is resumable: each call appends a chunk and exits, and the RNG is
advanced by the number of draws already consumed so results do not depend on
chunk size. A full 150-feeder sweep takes roughly 11 minutes.

## Open blocker

**None for the simulation.** Everything here runs offline from synthetic
feeders, so the results are fully reproducible with the two commands above.

What is *not* possible in this environment is validation against real feeder
models. Utility GIS and impedance data is not public, and the public
alternatives (LBNL, PJM Data Miner, EIA, OpenEI URDB) are all unreachable from
the sandbox this was built in, returning HTTP 403 at the egress proxy as of the
last check. So every number here is a statement about a realistic *parameter
space*, not about any specific utility's feeders, and the README says so
wherever a figure is quoted. Pointing this at real feeder models is the single
highest-value next step and needs nothing but network access.

## Next

- Re-run against track 2's actual archetype definitions to confirm whether its
  rural/urban split used `sc_mva`, which would make its stiffness finding a
  mislabeled length finding.
- Diagnose the two nonconvergent volt-var cases properly. A damped fixed point
  is the crude fix; the real question is whether the droop is unstable on those
  feeders in a way a real inverter would also exhibit.
- Volt-var uplift under var-priority (curtailing real power for vars), which
  should raise uplift on voltage-limited feeders and lower delivered energy.
