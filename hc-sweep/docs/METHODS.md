# Methods

Moved here from the README so the README can be read in thirty seconds. The content is unchanged; the numbers in it are checked by `tools/check_claims.py` exactly as they were when they lived in the README.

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

- **regulated** (default): ideal slack. Defensible, since an LTC genuinely does
  absorb source strength, but source strength then has *zero* effect.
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

**6. Directed search beat random sampling and still found nothing, with
generation spread along the trunk.** Coordinate descent from adversarial
corners drove the ratio down to **1.43x**, well below the random-sample minimum
of 2.30x, but never below 1. (With one project at the feeder end the same
search does go below 1; see "Generation at the feeder end" below.) The search also
corrected an intuition of mine: it minimizes the ratio by driving load *down*,
not up. Low load shrinks the 15% allowance, but it shrinks minimum daytime load
faster, so overvoltage binds sooner and capacity falls quicker than the
allowance does.

**No counterexample was found within the sampled ranges** with generation
spread along the trunk. That is a bounded negative result, not a general one.
See the scope section.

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
- several projects at different points (one project at the feeder end is
  covered by claim 8; capacitor banks by claims 6-7; regulators and volt-var
  by claim 5)
- volt-watt control
- protection criteria; claims 1-8 count steady-state overvoltage and thermal
  loading, and claim 9 adds voltage deviation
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

## Capacitor banks

One shunt bank per feeder, sized at 30-100% of peak reactive load (drawn per
feeder from its own seed) and placed two-thirds of the way down the trunk, the
loss-minimising position for uniformly distributed load. In pandapower a shunt
with negative `q_mvar` is a capacitor; that sign was verified against the
solver before anything was built on it.

Two modes. **Fixed** is always in service and also stands in for a
time-clocked bank, which is in service throughout the solar window. **Voltage**
switches out when its local voltage exceeds 1.04 pu, a one-step controller
with no time delay or hysteresis.

The validity gate is the part that matters. A configuration is scored only if
the bank does not overvolt the feeder at minimum daytime load with no solar
connected; otherwise it is a misapplied capacitor and is counted separately.
Each scored feeder also records its remaining light-load headroom, so the
counterexample count can be reported across planning margins rather than at a
single threshold chosen after the fact.


## Supplemental review's minimum-load screen

No new power-flow runs are needed for the per-feeder results. Hosting capacity
is the same physical quantity whichever screen it is compared against, so the
ratio against the minimum-load allowance is the Fast Track ratio rescaled by
0.15 / minimum-load fraction. `tools/run_supplemental.py` replays the
capacitor-bank sweep's specs from their seed to recover each feeder's load
taper, which the per-section reading needs.

Per-section reading: one automatic sectionalizer at the trunk midpoint. With
generation spread uniformly, the downstream section carries a share of it
equal to its share of load buses, but a smaller share of the load when load is
concentrated near the substation. Keeping that section under its own minimum
load caps the feeder total at minimum load times (load share / generation
share); the binding cap is the smaller of that and the whole-feeder cap.

The directed search attacks the screen with no bank at all, by coordinate
descent from the corner the structural argument predicts is most hostile, and
writes its result to `supplemental_hunt.csv`. A test re-solves the stored best
feeder and confirms the stored ratio.


## Sectionalizer arrangements (claim 7's falsifier)

`supplemental.sectioned_factor(spec, cuts)` generalizes the midpoint reading to
any set of device positions. Each line section must keep its own share of
generation under its own minimum load; with generation spread uniformly that
caps the feeder total at minimum load times the smallest ratio of a section's
load share to its bus share. Load concentrated near the substation makes the
tail section's ratio the smallest, so the last device's position decides the
result and upstream devices change nothing, which a test pins.

`tools/run_supplemental.py` evaluates nine arrangements, from none to three
devices, on both the original sample and the pre-registered holdout, and writes
`supplemental_sectionalizers.csv`. Positions beyond 90% of the trunk are
excluded for a model reason, not a convenient one: with 6 to 16 load buses a
device that close to the end can leave no bus downstream, an empty section that
constrains nothing and silently reverts the screen to the feeder-level reading.


## Generation at the feeder end (claim 8)

Pre-registered in `docs/PREREGISTRATION-SITING.md`, committed with the code
that would score it and before any end-siting hosting capacity existed. The
data were then committed alone, so the registration is a strict ancestor of
the data with no analysis in between, and tests pin the ordering, the scoring
and design functions character for character, and the registration text above
its appended outcome.

**Design.** Claim 1's 300 feeders, replayed from seed 17 by draw index, host
the generation three ways: spread uniformly (claim 1's own column, which a
test reproduces), shared equally by the last quarter of load buses, and as one
project at the last bus. Hosting capacity uses claim 1's bisection, limits and
minimum-load condition unchanged. The directed search is claim 2's coordinate
descent from its three adversarial corners with the generation at the end.

**The screen set, not one screen.** Testing the 15% screen alone at the feeder
end would attack a straw man, since Fast Track also has an eligibility table
(section 2.1) and a fault-current screen (2.2.1.4) measured at the point of
interconnection, the two parts of the set that depend on location. The fault
level is the bolted three-phase fault from the complex sum of source and line
impedance with a 1.0 pu prefault, the strictest reading; a test matches it to
pandapower's IEC 60909 module to 1e-9 once IEC's voltage factor is aligned.
Inverter fault contribution is k times rated current, for k from 1.1
(sustained) through 2.0 (the literature's rule of thumb) to 5.0 (a sub-cycle
peak, an extreme bound).

**What was exploratory.** Three analyses were added after the data existed
and are labelled so wherever they are quoted: the one-parameter-at-a-time scan
around the search's minimum (`siting_neighborhood.csv`), the closed form
(`src/hcsweep/headroom.py`, `siting_explore.csv`), and the search for claim
8's own falsifier (`siting_section_hunt.csv`).

**The closed form.** Injecting P at unity power factor where the series
resistance back to the regulated bus is R raises voltage there by about
P R / V^2. A project is voltage-feasible while that rise stays under the
point's light-load headroom, which gives a hosting capacity of headroom x V^2
/ R. At the feeder end the headroom is the substation's margin below 1.05 pu
plus the light-load drop to the end, sum of P_i R_i + Q_i X_i over the loads,
over V^2. When the substation sits at 1.05 the margin is zero and the line's
resistance appears in both the drop and the rise, so it cancels and leaves
(m / 0.15) c (1 + X/R tan phi): length, conductor size and source strength
drop out. The linearization ignores the line's reactive consumption I^2 X,
which only ever pulls voltage down, so on a balanced feeder the estimate errs
low. On an unbalanced one it need not: claim 10 found one phase rising up to
23% faster than positive-sequence resistance predicts, enough to overshoot.

**Why a concentrated injection can host more than a spread one.** On three
feeders the end project hosts more than uniform generation, and binds
thermally rather than on voltage. That looked like a bug and is physics: on a
line with high X/R, concentrated injection raises end voltage at first, then
the reactive consumption of the full current over the whole line pulls it back
down, so voltage peaks below 1.05 and never violates; spread generation sends
less current through the far segments and keeps rising.

## Voltage-deviation criteria (claim 9)

Pre-registered in `docs/PREREGISTRATION-DEVIATION.md`, with the same
discipline as claim 8: code, design and scoring committed first, data committed
alone next, tests pinning the order, the code and the registration text.

**What is measured.** The voltage step a sudden change in output causes before
any regulating device responds, with the substation bus at its setpoint and
the mid-line regulator at its pre-generation tap. Primary deviation is the
largest step at any bus (limit 3%); regulator deviation is the step at the
regulator's controlled bus (limit half of its 1.25% band, 0.625%). Thresholds
are the New York Joint Utilities' DRIVE values.

**How hosting capacity is found.** Not by bisection. `first_crossing` steps up
from zero in 48 equal increments to the overvoltage and thermal hosting
capacity, then bisects inside the first increment that crosses, so it returns
the first violation by construction. A size that does not solve counts as a
violation.

**Two bugs caught before registration, by writing the tests first.** The
scoring function filtered on `df.sample`, which in pandas is the frame's
sampling method rather than the column of that name; it would have selected
nothing. And the linear estimate the predictions were reasoned from ran 18%
low on a hand-built feeder; the registration states that, and why (discrete
bus positions, the regulator's tap ratio, and the reduction in line losses as
generation offsets load the feeder is still carrying).


## Auditing the bisection

Every hosting capacity in claims 1-8 was found by bisection, which assumes
that once a project size violates a limit, every larger size does too. Voltage
does not always behave that way. On a line with high X/R, concentrated
injection raises voltage at first and then, as the line's reactive consumption
grows with the square of the current, pulls it back down (claim 8 found this
first, as end-sited projects that bind thermally); a capacitor bank that trips
on its own bus, or a regulator stepping its taps, makes the path saw-toothed.
If voltage crosses 1.05 pu at a moderate size and falls back under it at a
larger one, bisection can land on the larger size. That overstates hosting
capacity, the unsafe direction for a study of whether a screen is
conservative, and a real project passes through every output from zero to
nameplate in a day, so the first violation is what counts.

**The audit.** `tools/audit_bisection.py` re-walks every stored result. For
each, it evaluates 24 evenly spaced sizes from zero to the reported hosting
capacity, asking both the module's own pass/fail evaluator and its own solve
routine, and requires the two to agree; then it refines around the highest
voltage found with a golden-section search, to catch a violation narrower than
the grid. Thermal loading needs no scan: it is convex in injection, so its
maximum on the path is at an endpoint, and the bisection already checked both.

**What it found.** The audit covered 1,640 stored results: claims 1-3 (300),
claim 8 and its directed search (603), claims 6-7 (437), and claim 5's
volt-var (180) and regulator (120) sweeps. One skipped a violation:
explicit-source feeder 214 with its generation shared by the last two buses,
claim 8's tail-quarter placement. Bisection stored 13.41 MW, thermal-limited;
voltage first crosses 1.05 pu at 6.65 MW. No prediction or quoted figure used
it. Every capacitor-bank result passed, including all voltage-controlled
banks, where switching made a saw-toothed path most likely, and so did every
regulator result.

**The fix is in the method, not the number.** Every search now ends with
`hosting.first_violation`, which scans the path below the bisected answer and,
if a smaller size fails, bisects inside the first failing step instead. On
every result the audit passed, it returns the same value to the last digit,
which tests check. `tools/apply_audit.py` regenerated the flagged result with
the fixed code, patching only its two cells and logging the change in
`audit_corrections.csv`, and a second audit pass found nothing.
`tools/apply_audit.py --check` runs in CI, so a result that skips a violation
cannot be committed. The scan's extra evaluations are paid for by memoizing
`build_feeder`, which now hands each caller a deep copy of a cached network,
about ten times cheaper than building one.

Claim 9 needed no audit: its deviation searches step up from zero and stop at
the first crossing, so they cannot skip one.



## EPRI's test circuits (claim 10)

Pre-registered in `docs/PREREGISTRATION-EPRI.md` with the same discipline as
claims 8 and 9, plus one thing they did not need: a pinned external source.
`tools/fetch_epri.py` clones the DSS-Extensions mirror of the OpenDSS
repository at one commit and checks every file against
`data/epri_manifest.sha256`; CI and `verify_all.sh` run it before the tests.

**The harness** (`dssfeeder.py`) is a second power-flow engine, not a second
search. OpenDSS solves the circuit through OpenDSSDirect.py; the search is the
same bisection and first-violation scan as claims 1-9. Before it touched an
EPRI circuit it had to reproduce pandapower on synthetic feeders written as
OpenDSS circuits: on the 8 sampled feeders the tests check, under both
substation models, hosting capacity agrees to 2 kW and the binding limit
exactly. Regulators and switched banks act in OpenDSS's static control mode,
and every evaluation first restores the device state the light-load case
settled to, so a result never depends on which sizes were tried before it.
The power flow itself starts from the previous solution, so a size at the
boundary can read a few millionths of a per unit differently depending on
what was solved before it; that is well under the search's tolerance and
never changes a binding limit. Each circuit is compiled from a scratch copy,
because OpenDSS writes files beside the circuit it reads (ckt24's regulator
logs to a CSV), which would break the byte-for-byte manifest.

**What the dry runs changed, before registration.** The harness was developed
on IEEE's 13, 34 and 123 node feeders, which are not in the study. The first
version of claim 8's estimate stopped walking toward the source at the
nearest regulator and overshot the power flow on most voltage-limited buses
of the 34 and 123 node feeders, because export through a regulator raises the
buses upstream of it; the registered version holds every device and walks to
the source. A test also caught a bank its control had switched off staying
off after the device state was restored: the control opens the bank's
terminal rather than changing its step, so restoring now closes the terminal
too.

**One amendment, after the runs began and before the data were committed.**
DSS-Extensions raises an exception when a control loop reaches its iteration
cap, where the registered code expected to read the iteration count, so J1's
run with its banks and regulators as modeled stopped at one bus. The fix
counts that as non-convergence, the registered rule, and catches no other
error. The registration records what had been computed by then and why none
of it could change; a test pins the edit. In the event it decided one result
of 4,848, in a sensitivity run no prediction scores; everywhere else, every
size that failed to settle was above one that had already violated a
limit.

**Running it.** About an hour on two processes. J1's last two runs were split
across two processes by bus, which changes nothing a row depends on.

**Auditing it.** The harness ends every search with the first-violation scan
the claim 1-8 audit motivated, so re-walking the scan's own 24 points would
find nothing by construction. `tools/audit_epri.py` walks 48, half of them
between the scan's, plus the golden-section refinement, on every result a
skipped violation could hide a failure behind: every valid distributed
result, and every banks-out bus at the reference level that is
voltage-limited or within 2x of its allowance, 618 in all. It also walks
every distributed result and every banks-out bus from zero to its allowance,
1,626 in all, because a grid that scales with hosting capacity steps past the
allowance in two on a circuit hosting 20 times it. It found 12 skipped
violations, every one on a circuit with a substation tap changer that acts
only once its own bus leaves its band: ckt24 with its fixed banks, where the
far end overshoots for 0.7 MW before the tap changer steps, and J1. The scan's
24 points are too coarse for a saw-tooth that narrow, and no fixed grid is
sure to resolve one; what protects the verdicts is the walk to the
allowance, which found nothing the results did not already report. Each
skipped result was searched again with the registered search, its ceiling at
the first violation the audit found, then audited again until it passed, and
patched in place, three cells each, logged in `epri_corrections.csv`.
`tools/audit_epri.py --check` runs in CI. Another 20 flags sat at the stored
capacity itself, within one search tolerance of it and at most 0.00007 pu over
1.05: the boundary the search converged to, inside OpenDSS's own convergence
tolerance of 0.0001 pu, not a skipped violation.

**Exploratory parts, all after scoring.** `tools/run_epri_explore.py
--pockets` finds every step-down transformer on a feeder, the load behind
it, and the line-section allowance it implies, then tests every failing bus
against the section 2.1 eligibility table (circuit miles from the substation's
low side, primary lines only) and screen 2.2.1.4 (fault current from an
OpenDSS fault study with loads and banks disabled). `--phase-rise` connects a
200 kW balanced project at each voltage-limited bus and compares each phase's
rise there with the positive-sequence prediction the estimate uses.
`--tap-path` traces ckt24's highest voltage and tap position every 50 kW, with
its banks in and out, to show the window the registered search skipped.

## Next

- **Customer secondaries on EPRI's circuits.** The one published study of a
  shared circuit (Dalal et al., J1) counts them and finds the screen's margin
  far thinner than claim 10 does. The circuits model service transformers,
  with most loads on their low side; the harness leaves those buses
  unchecked to stay comparable with the synthetic model.
  Checking them is the largest remaining gap between this repo and practice.
- **Claim 9's deviation criteria on EPRI's regulated circuits.** J1 has an LTC
  and eight line regulators; a 2012 EPRI study of a feeder with three
  regulator sets found it below the screen once thresholds were adjusted at
  regulator nodes. Pre-register it like claim 9.
- **A power-flow-free estimate that survives unbalance.** Claim 8's estimate
  misses on ckt5 because one phase rises faster than positive-sequence
  resistance predicts. The phase impedances along the path would give the
  worst phase's rise without a power flow; whether that is enough is testable
  on all six circuits.
- **Regulators placed where they are needed.** Claim 9's sharpest result,
  11 of 12 feeders that need their regulator falling below the screen, rests
  on twelve feeders and was found after scoring. A sample built the way
  utilities build feeders, a regulator only where peak-load voltage requires
  one, would test it properly, and should be pre-registered.
- Volt-var under var priority (curtailing real power for vars), and a proper
  diagnosis of the two volt-var cases that needed damping to converge.
