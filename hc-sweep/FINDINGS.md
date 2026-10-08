# Findings

Numbered so each claim depends only on those above it. Scope conditions are
stated once, below, and apply to every claim.

## Scope conditions (apply to all claims)

Balanced three-phase radial 12.47 kV distribution feeders, 2-22 km trunk,
50-600 MVA source, 1.5-14 MW peak load, 336-477 ACSR-class mains, uniform to
head-weighted load distribution. DER spread along the trunk (claims 1-7) or
sited as one project at the feeder end (claim 8). Synthetic feeders, not
utility models. Hosting capacity evaluated at minimum daytime
load, which is the binding condition for overvoltage. ANSI C84.1 Range A
voltage limits, 100% conductor ampacity. Claims 1-8 count those two limits,
steady-state overvoltage and thermal loading; claim 9 adds the
voltage-deviation limits utility hosting-capacity maps use. Protection limits
are not counted anywhere. Reverse power flow is reported but
excluded from the headline, since on a radial feeder it collapses to minimum
daytime load and is a property of the load profile, not the feeder.

Outside this box the claims say nothing: not meshed networks, not single-phase
or unbalanced laterals, not several projects at different points.

## What would falsify the argument

A feeder inside the stated box whose physical hosting capacity is **below** the
15% allowance. The adversarial search in `hunt.py` exists specifically to find
one and did not. **One was then found under a device the original box did not
include** (claim 6): a fixed or time-clocked capacitor bank. Claim 1 is
rescoped in place accordingly rather than withdrawn, because every
counterexample shares one measurable condition. **A second route was found by
a pre-registered search** (claim 8): with the generation moved into one
project at the far end, no bank is needed. Both routes run through the same
quantity, light-load voltage headroom, which the screen never looks at.

---

**Claim 1. The screen is conservative across the whole sampled population,
without a fixed capacitor bank in service.** *Rescoped in place: this claim
previously had no device qualifier; claim 6 found the exception.*
Median hosting-capacity-to-allowance ratio 8.03x, minimum 2.30x, maximum
41.24x, across 300 feeders under two substation models. No feeder fell below 1.
*Rests on:* the parameter box above. *Reproduce:* `python tools/run_sweep.py
--tag regulated --target 150 --chunk 50`, then `tools/check_claims.py`.
*Prior art:* EPRI (2013), Sandia/EPRI 16-feeder study; this is the population
distribution, not the effect. See LITERATURE.md.

**Claim 2. Directed search does not find a counterexample either, with
generation spread along the trunk.** *Rescoped in place, as claim 8's
pre-registration required: with one project at the feeder end, the same search
found one.* Coordinate descent from adversarial corners reached 1.43x, well
below the random-sample minimum, and never below 1. It minimises by driving load *down*, not up.
*Rests on:* claim 1's box. *Reproduce:* `hunt.py`.

![Directed adversarial search reaches 1.43x, below the random-sample minimum, and never below 1](figures/04_hunt.png)

**Claim 3. The binding constraint is voltage, not thermal, in ~91% of cases.**
*Rests on:* claims 1-2. *Reproduce:* `trend_stats()` in `sweep.py`.
*Prior art:* Reno et al. establish the direction; the fraction is this repo's.

**Claim 4. Screen conservatism tracks line impedance, not source strength.**
With peak load partialled out, line impedance predicts the ratio at -0.54 and
source impedance at -0.07. Peak load itself is in the ratio's denominator by
construction, so its raw -0.34 correlation is mostly arithmetic.
*Rests on:* claim 3. *Reproduce:* `controlled.py`, `partial_correlation()`.
*Falsified by:* a controlled sweep where source strength matters more.

![Peak load looks predictive only because it is in the ratio's denominator](figures/02_confound.png)

![One factor at a time: line length moves the ratio, source strength barely does](figures/03_controlled.png)

**Claim 5. Neither volt-var nor a mid-line regulator produces a
counterexample, judged by overvoltage and thermal limits.** *Rescoped in place
after the literature search: a Sandia, EPRI and NREL study of 16 utility
feeders, which also counts voltage deviation at regulators, found that every
feeder below the screen had a line regulator (LITERATURE.md). The two results
count different violations; claim 9 adds the deviation limits and measures
the difference.*
Volt-var raises hosting capacity on voltage-limited feeders
(median 1.485x) and slightly lowers it on thermally-limited ones (max 0.997x).
A regulator rescues 20% of otherwise-infeasible feeders, all longer than
median, and the minimum ratio stays at 3.34x bidirectional and 1.92x locked.
*Rests on:* claims 1-4. *Reproduce:* `run_voltvar.py`, `run_regulator.py`.
*Vulnerable:* the 22% median hosting-capacity loss from a unidirectional
regulator is uncorroborated in the literature. Attack this one first.

![Volt-var helps every voltage-limited feeder and slightly hurts every thermally limited one](figures/05_voltvar_conditional.png)

![Volt-var uplift is exactly zero at unity inverter sizing and saturates past S/P 1.09](figures/06_voltvar_oversizing.png)

![With a mid-line regulator in either mode the screen stays conservative](figures/07_regulator_survives.png)

![Regulators add back longer feeders; a unidirectional one costs a median 22% of hosting capacity](figures/08_regulator_sample_bias.png)


**Claim 6. A fixed or time-clocked capacitor bank can make the screen
permissive, but only where it leaves almost no light-load voltage headroom.**
Capacitors raise voltage, and a bank sized for peak load can still be in
service at midday, when load is light and solar is pushing voltage up. Each of
90 feeders was evaluated three ways on the same spec: no bank, a fixed bank
(which also stands in for a time-clocked one, in service through the solar
window), and a voltage-controlled bank, sized at 30-100% of peak reactive load
and placed by the two-thirds rule.

- **Voltage control removes the effect.** Hosting capacity moves by **under
  1%**, and no voltage-controlled bank produced a counterexample.
- **A fixed bank costs a median 39% of hosting capacity.**
- **It produced 6 counterexamples among 82 validly configured feeders.** A
  further **8 of 90** were excluded, not scored: their bank overvolts the
  feeder at light load with no solar connected, which is a misapplied
  capacitor, and a hosting capacity of zero there would say nothing about
  solar.
- **Every counterexample had under 0.8% voltage headroom at light load before
  any solar connected.** Requiring a planning margin removes them:

| Light-load headroom required | Feeders scored | Counterexamples |
|---|---|---|
| none | 82 | 6 |
| 0.25% | 77 | 3 |
| 0.5% | 67 | 1 |
| 1% | 54 | 0 |

**Tested out of sample.** The 1% threshold was read off these 82 feeders, so it
was pre-registered (docs/PREREGISTRATION.md, committed before any new data) and
tested on 55 fresh feeders from a different seed. It held: no Fast Track
counterexample among the 39 holdout feeders with at least 1% headroom, the
worst holdout counterexample sitting at 0.442%. The rate replicated too, 5
of 55 against 6 of 82.

The screen compares nameplate with peak load and never looks at voltage
headroom. A fixed bank consumes that headroom silently, so the screen's
conservatism rests on a margin it cannot see. Counterexamples sit at
substation setpoints of 1.038 pu and above, near the top of the ANSI band.

![A fixed bank makes the screen permissive only where it leaves under 1% light-load headroom](figures/09_capbank.png)

*Rests on:* claims 1-4; a stylized single bank with a one-step voltage
controller. *Reproduce:* `python tools/run_capbank.py`. *Prior art:* that fixed
banks cause overvoltage on sunny, low-load afternoons, and that the remedy is
switched control, is established practice (see LITERATURE.md). The link to the
15% screen, and the headroom condition, were not found in one targeted search.
*Falsified by:* a feeder with at least 1% light-load headroom where a fixed
bank still makes the screen permissive. *Not modeled:* time delays and
hysteresis in real capacitor controllers, multiple banks, and unbalanced
switching.


**Claim 7. The screen behind Fast Track holds structurally without fixed
capacitors, and is markedly more fragile than Fast Track with them.** A
project that fails Fast Track can request supplemental review (FERC Order No.
792), whose quantitative screen, SGIP section 2.4.4.1, allows generation up to
**100% of daytime minimum load**. Here that is 1.3 to 3.7 times the Fast Track
allowance, so this screen approves the larger projects.

- **Without a fixed bank it held in all 300 sampled feeders**, floor
  **1.231x**, median 3.480x. A directed search aimed at this screen, starting
  from the corner the physics says is most hostile, reached **1.025x** and no
  lower. The reason is structural: at 100% of minimum load generation equals
  load, nothing exports net, and voltage rise needs generation spread along
  the feeder while load sits near the substation. The search drove straight to
  that corner, substation at the top of the ANSI band and load concentrated at
  the head.
- **With a fixed bank it became permissive on 23 of 82 feeders**, nearly four
  times as many as Fast Track (claim 6), and failures reach feeders the
  bank leaves with up to 1.57% light-load headroom.
- **The rule's line-section wording reduces this but does not remove it.** The
  screen applies to every line section bounded by automatic sectionalizing
  devices. With one sectionalizer at the midpoint, the downstream section's
  smaller load share tightens the allowance (median multiplier 0.774), and
  failures fall to **16 of 82**:

| Light-load headroom required | Feeders scored | Permissive, per section |
|---|---|---|
| none | 82 | 16 |
| 0.5% | 67 | 5 |
| 1% | 54 | 2 |
| 1.5% | 39 | 0 |

**Tested out of sample, and held narrowly.** The 1.5% threshold was
pre-registered with claim 6's and tested on the same 55 holdout feeders. No
holdout feeder with at least 1.5% headroom made the screen permissive, but the
worst counterexample sat at **1.459%**, within 0.05 points of the cutoff. Read
1.5% as a boundary two samples happen not to cross, not as a line with
demonstrated margin. The rate replicated: 10 of 55 holdout feeders against 16
of 82.

- **No sectionalizer arrangement rescues it.** This claim originally named, as
  its own falsifier, a per-section reading with realistic device placement
  that removes the fixed-bank failures. Tested on both samples: more devices
  and later devices tighten the screen, but the original sample never drops
  below **10 of 82** and the holdout never below **8 of 55**, across one to
  three devices placed anywhere up to 90% of the way down the trunk.

| Sectionalizers | Original (82) | Holdout (55) |
|---|---|---|
| none | 23 | 10 |
| one at 1/2 | 16 | 10 |
| one at 2/3 | 12 | 8 |
| two at 1/3 and 2/3 | 12 | 8 |
| three at 1/4, 1/2, 3/4 | 11 | 8 |
| one at 0.90 | 10 | 8 |

  Two devices at 1/3 and 2/3 give exactly the count of one at 2/3, and that
  is the structural point: with load concentrated near the substation the
  **tail section always binds**, so the last device's position matters and
  the number of devices does not.
- **Voltage-controlled banks leave it conservative** in every feeder, under
  either reading.

This bears on a disagreement in the regulatory record. When FERC adopted the
100% screen in Order No. 792, NRECA, EEI and APPA argued it was too permissive
and proposed 33% or 67% instead; FERC chose 100%, with the voltage and power
quality screen (section 2.4.4.2) as the backstop. On this evidence FERC's
choice holds on feeders without fixed capacitors, and the utilities' concern is
borne out on feeders with them, where only that feeder-specific voltage screen
stands between the quantitative screen and an overvoltage.

![The minimum-load screen holds without fixed banks and fails on many feeders with them](figures/10_supplemental.png)

*Rests on:* claims 1-6; the same 82 validly configured feeders as claim 6.
*Reproduce:* `python tools/run_supplemental.py --hunt`. *Prior art:* the
screen's design and the debate over its level are in the Order No. 792 record
(see LITERATURE.md); an evaluation of the screen under fixed capacitor banks
was not found. *Falsified by:* a feeder without any fixed bank where the
screen is permissive. The second falsifier this claim originally listed, a
sectionalizer arrangement that removes the fixed-bank failures, has been
tested and did not occur (table above). *Not modeled:* generation concentrated
toward the feeder end rather than spread uniformly, which would load the tail
section harder still; sectionalizers placed by coordination studies rather
than at fixed fractions; and the voltage and power quality screen itself,
which is an engineering judgement rather than a formula.

**Claim 8. One project at the feeder end can defeat the 15% screen, and none
of Fast Track's other screens catches it; reading the screen per line section,
as its text says, does.** *Pre-registered: the design and five predictions
were committed before any end-siting data existed
(docs/PREREGISTRATION-SITING.md). Tests check that the registration precedes
the data and that the scoring code has not changed since.*

Claims 1-7 spread generation along the trunk. Here the same 300 feeders host it
as one project at the far end, the placement the uniform model is kindest to,
and the result faces Fast Track's full screen set: the 15% screen (section
2.2.1.2), the limit of 10% of maximum fault current at the point of
interconnection (2.2.1.4), and the eligibility table (section 2.1: 2 MW
anywhere at 5-15 kV, 3 MW near the substation on a mainline).

| Prediction | Registered | Result | Verdict |
|---|---|---|---|
| P4. Median share of uniform hosting capacity an end project gets (voltage-limited feeders) | 0.50 to 0.65 | 0.589 | held |
| P5. 15% screen conservative for an end project on all 300 feeders; floor | 1.0x to 1.6x | 300 of 300; floor 1.237x | held |
| P6. A directed search finds a feeder where it is permissive | below 1 | 0.684x | held |
| P7. Fault-current screen never tighter than the 15% screen, k = 1.1 to 2.0 | 0 of 300 | 2 of 300, at k = 2.0 | **failed** |
| P8. Neither eligibility nor the fault screen at k up to 2.0 removes P6's counterexample | neither | neither, even at k = 5.0 | held |

- **The counterexample.** The far end of the search's feeder can host
  **154 kW**. The 15% screen admits 225 kW, the fault-current screen 250 to
  1,135 kW depending on the inverter's fault multiple, the eligibility table
  2 MW. Its substation is held at 1.05 pu, the top of the ANSI band; minimum
  daytime load is 20% of peak; load is weighted toward the substation.
- **Reading the screen per line section catches it.** Section 2.2.1.2 caps
  generation at 15% of "the line section annual peak load". With one
  sectionalizer at mid-feeder the end section's own allowance is 69 kW and
  the screen holds at 2.22x; with one at two thirds, at 3.53x. On the 300
  sampled feeders the per-section reading never fell below 3.29x.
- **Length and source strength do not matter; headroom does.** Moving one
  parameter at a time from the counterexample (exploratory, not registered):
  every trunk length from 2 to 22 km, every source strength and every
  conductor ampacity leaves it at 0.684x. A substation setpoint of 1.044 pu
  instead of 1.05 restores the screen to 1.24x; minimum load at 32% of peak
  instead of 20% restores it to 1.07x.
- **Why, in closed form (exploratory).** With the substation at the top of the
  band, the far end's headroom is exactly the light-load voltage drop to it,
  and that drop and the project's voltage rise run through the same
  resistance, which cancels. The ratio becomes about (m / 0.15) c (1 + X/R
  tan phi), where m is minimum load as a fraction of peak, c is the load's
  average position along the trunk (0 at the substation, 1 at the end), and
  X/R is the line's. At the screen's own design assumption, minimum load 30%
  of peak, uniform load (c just over 0.5) keeps the ratio above 1 whatever the
  length or conductor. It fails where load is lighter, or sits nearer the
  substation, than the rule assumed.
- **A test that needs no power flow (exploratory).** In general, an end project
  at the 15% allowance overvolts where the rise it causes, 0.15 P_peak R /
  V^2 with R the resistance back to the substation, exceeds the light-load
  headroom at its point of interconnection. That comparison sorts all 300
  sampled feeders and the counterexample correctly, and the hosting capacity
  it implies was never above the power flow's in 283 voltage-limited cases
  (median 6.8% below, worst 30.0% below), so it errs in the safe direction.
- **P7 failed, and why.** At k = 2.0 the fault-current screen is tighter than
  the 15% screen on 2 of 300 feeders, both under the regulated substation
  model. The registered arithmetic assumed that serving peak load within ANSI
  limits ties fault level to load. That holds when source impedance is in the
  voltage path (explicit-source model: never tighter, floor 1.45x at k = 2.0),
  but a substation regulator hides a weak source from voltage and not from
  fault current. Neither feeder was at risk: each hosts 2.80x its 15%
  allowance at the end.

![One end project: the sampled feeders all stay above the line, the directed search does not, and only the per-section reading catches it](figures/11_siting.png)

![Exploratory: the rise a 15% project causes against the headroom it has sorts every case, and the closed form errs low](figures/12_siting_headroom.png)

*Rests on:* claims 1-2, and the same search, limits and minimum-load
condition as claim 1, audited for skipped violations. *Reproduce:*
`python tools/run_siting.py --tag regulated --chunk 25`, the same with
`--tag explicit`, then `--hunt`; exploratory parts with
`python tools/run_siting_explore.py` and its `--neighborhood` and
`--section-hunt` options. *Prior art:* that hosting capacity depends on
location is established (Rylander, Broderick, Reno et al. 2015), and the
closed form may duplicate EPRI's shorthand equations, which were not available
to review (LITERATURE.md). *Falsified by:* a feeder inside the box where even
the per-section reading, with a sectionalizer at mid-feeder, admits an end
project the feeder cannot host. A directed search for one (exploratory), from
claim 2's corners and from the counterexample itself, bottomed out at 1.76x
from every start. It drives load toward uniform, which gives the end section
the largest possible share, half; the box's load profiles never put more than
half of the load beyond the midpoint. *Not modeled:* several projects at
different points; laterals; load concentrated toward the feeder end, outside
this box, which would weaken the per-section reading; substation line-drop
compensation, which lowers the setpoint at light load and so adds headroom;
the voltage-deviation criteria of claim 5's rescope.

**Claim 9. Counted the way utility hosting-capacity maps count it, a
regulator's own band makes the 15% screen permissive, and almost only on
feeders that need the regulator.** *Pre-registered
(docs/PREREGISTRATION-DEVIATION.md); one of three predictions failed,
narrowly.*

Claims 1-8 count steady-state overvoltage and thermal loading. Hosting-capacity
maps built on EPRI's DRIVE method also count voltage deviation: the step a
sudden change in output causes before any device responds, limited in New York
to 3% at any primary node and to half the bandwidth at a regulator. Claim 5's
60 regulated feeders and claim 1's 300 were scored again with those limits
added, every regulating device held where it sat before the generation.

| Prediction | Registered | Result | Verdict |
|---|---|---|---|
| P9. Share of the 60 regulated feeders where regulator deviation makes the screen permissive | 25% to 75% | 14 of 60 (23%) | **failed**, low |
| P10. Claim 1's 300 feeders stay conservative under 3% primary deviation | all 300 | 300 of 300; floor 2.30x | held |
| P11. The 48 that can do without a regulator, with it removed, stay conservative under primary deviation | all 48 | 48 of 48; floor 3.01x | held |

- **Regulator deviation binds on every regulated feeder.** Half of a 1.25%
  band allows a 0.625% step. The hosting capacity that permits is a median
  19% of what overvoltage and thermal limits allow, and on 14 feeders it falls
  below the 15% allowance, down to 0.47x.
- **The failures are the feeders that need their regulator (exploratory).**
  11 of the 12 feeders that cannot serve peak load within ANSI limits without
  a regulator fall below the screen; 3 of the 48 that could do without one
  do. That is the 2015 study's own explanation, "Line regulators are commonly
  an indication that there are voltage regulation issues already on the
  feeder," reproduced as a mechanism. It also explains why P9 missed low:
  claim 5 put a regulator on every sampled feeder, including 48 that do not
  need one, and utilities install regulators where they are needed. Twelve is
  a small sample; read 11 of 12 as a strong pattern, not a rate.
- **Primary deviation tightens the screen's margin without breaking it.** The
  3% limit is tighter than overvoltage on 148 of claim 1's 300 feeders and
  moves the median ratio to 6.60x, but the floor does not move: the
  least-conservative feeder is overvoltage-limited either way.

![Regulator deviation makes the screen permissive almost only where the feeder needs its regulator](figures/13_deviation.png)

*Consequences, as registered.* P9 failed low, so this model does not reproduce
a high failure rate among regulated feeders in general; it does reproduce the
association the study reported, failures only where a regulator is present,
and their concentration on feeders that need one. P10 and P11 held, so claim
1 needs no qualifier for primary deviation.

*Rests on:* claims 1 and 5; the New York Joint Utilities' thresholds; a
snapshot criterion, which stands in for the tap-operation burden a
quasi-static time-series study would count directly. *Reproduce:*
`python tools/run_deviation.py --sample regulated`, then `--sample claim1`.
*Prior art:* the association is Rylander, Broderick, Reno et al. (2015); the
thresholds are DRIVE's as New York applies them (LITERATURE.md). *Falsified
by:* a larger sample of feeders that need their regulator, inside the box,
where regulator deviation leaves the screen conservative on most of them.
*Not modeled:* regulator bands other than 1.25% (the limit scales with the
band); several regulators; line-drop compensation; time delays; unbalance.

---

## Provenance

Every number above is recomputed from the results CSVs by
`tools/check_claims.py`, which fails the build on drift. Every stored hosting
capacity was re-walked from zero output for a violation the bisection skipped
(`tools/audit_bisection.py`); the one found was corrected by fixing the method,
and CI fails if any stored result still skips one (docs/METHODS.md). Results files,
commit and environment are recorded in the repo; `verify_all.sh` at the bundle
root reruns everything from a clean venv.
