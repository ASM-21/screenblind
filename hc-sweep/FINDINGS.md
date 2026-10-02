# Findings

Numbered so each claim depends only on those above it. Scope conditions are
stated once, below, and apply to every claim.

## Scope conditions (apply to all claims)

Balanced three-phase radial 12.47 kV distribution feeders, 2-22 km trunk,
50-600 MVA source, 1.5-14 MW peak load, 336-477 ACSR-class mains, uniform to
head-weighted load distribution, DER distributed along the trunk. Synthetic
feeders, not utility models. Hosting capacity evaluated at minimum daytime
load, which is the binding condition for overvoltage. ANSI C84.1 Range A
voltage limits, 100% conductor ampacity. Reverse power flow is reported but
excluded from the headline, since on a radial feeder it collapses to minimum
daytime load and is a property of the load profile, not the feeder.

Outside this box the claims say nothing: not meshed networks, not switched
capacitor banks, not single-point DER, not unbalanced laterals.

## What would falsify the argument

A feeder inside the stated box whose physical hosting capacity is **below** the
15% allowance. The adversarial search in `hunt.py` exists specifically to find
one and did not. **One was then found under a device the original box did not
include** (claim 6): a fixed or time-clocked capacitor bank. Claim 1 is
rescoped in place accordingly rather than withdrawn, because every
counterexample shares one measurable condition.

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

**Claim 2. Directed search does not find a counterexample either.** Coordinate
descent from adversarial corners reached 1.43x, well below the random-sample
minimum, and never below 1. It minimises by driving load *down*, not up.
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
counterexample.** Volt-var raises hosting capacity on voltage-limited feeders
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

---

## Provenance

Every number above is recomputed from the results CSVs by
`tools/check_claims.py`, which fails the build on drift. Results files,
commit and environment are recorded in the repo; `verify_all.sh` at the bundle
root reruns everything from a clean venv.
