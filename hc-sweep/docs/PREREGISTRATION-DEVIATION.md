# Pre-registration: voltage-deviation criteria and the regulator finding

**Written and committed before any deviation hosting capacity was computed for
the sampled feeders.** The commit that adds this file precedes the commit that
adds `deviation_sweep.csv`; a test checks the ancestry with git.

## Why

Claims 1-8 count two violations, steady-state overvoltage and thermal
loading. The literature search after claim 8 found a Sandia, EPRI and NREL
study of 16 utility feeders (Rylander, Broderick, Reno et al., *Alternatives
to the 15% Rule*, 2015; OSTI 1226787) that counted nine, including primary and
regulator voltage deviation, and reported that "Feeders that have hosting
capacities lower than that determined from Screen M all have line
regulators." Claim 5 found no regulator counterexample under its two
violations, and was rescoped to say so. This test asks whether the difference
is the criteria: add them to this model and see whether it reproduces the
published finding.

The literature already predicts the direction, which is why this is
registered rather than explored: the risk is in how often, and in whether the
failures come from the regulator or from the feeders that happen to have one.

## The criteria, from the public record

New York Joint Utilities, *Hosting Capacity User Reference Materials*, Stage
3.0 (draft, 26 February 2020), which implements EPRI's DRIVE method:

- **Primary voltage deviation:** "3% voltage change", the change at any
  primary node between no generation and full generation.
- **Regulator voltage deviation:** "50% of bandwidth at regulators".

Both are evaluated with every regulating device held where it was before the
generation: the step a sudden change in output causes before any tap moves.

## Design, fixed in advance

- **Samples.** (a) Claim 5's 60 regulated feeders, replayed from seed 41 by
  draw index, with its regulator unchanged: mid-trunk, 1.025 pu setpoint,
  1.25% bandwidth, so the regulator-deviation limit is 0.625%. The tap is held
  at its pre-generation position, the lock point claim 5 already uses.
  (b) The 48 of those feeders that are feasible without a regulator, evaluated
  again with the regulator removed. (c) Claim 1's 300 feeders, replayed from
  seed 17, no regulator.
- **Placement and loading.** Generation spread uniformly along the trunk, at
  minimum daytime load, as in claims 1 and 5.
- **Deviation hosting capacity.** `hcsweep.deviation.deviation_hosting`:
  48 equal steps from zero up to the stored overvoltage and thermal hosting
  capacity, then bisection inside the first step that crosses, to 5 kW. It is
  the first violation by construction. A size that does not solve counts as a
  violation.
- **Combined test.** The smaller of the stored overvoltage and thermal hosting
  capacity (bidirectional regulator for sample a) and the deviation hosting
  capacity, over the 15% allowance. Below 1 is permissive.
- **Scoring.** `hcsweep.deviation.deviation_stats`, committed with this file.

## What the author knew

Before this commit the deviation code was run only on the default
`FeederSpec` and one hand-built 16 km feeder with a regulator. On the second,
the regulator-deviation limit bound at 0.68 MW against a 0.90 MW allowance.
The author had seen claims 1, 5 and 8, and the regulated sample's length
distribution (median 10.4 km, 2.1 to 21.1). The predictions follow from a
linear estimate: with generation spread uniformly and a mid-trunk regulator,
the step at the regulator is about P r (3L/8) / V^2, which puts the
regulator-deviation hosting capacity near 17 / (r L P_peak) times the 15%
allowance, around 1 for the longer half of the sample. The same estimate puts
the 3% primary-deviation limit near 62 / (r L P_peak) times the allowance,
which baseline feasibility keeps well above 1. The estimate is rough: on the
hand-built feeder the measured step was 18% larger, from discrete bus
positions (about 6%), the regulator's tap ratio (about 3%), and the drop in
line losses as generation offsets the load the feeder is still carrying (the
rest). It informed the ranges below and scores nothing.

## Predictions

1. **P9.** Counting regulator voltage deviation, the 15% screen is permissive
   on **between 25% and 75%** of the 60 regulated feeders.
2. **P10.** Counting primary voltage deviation, the screen stays conservative
   on **all 300** of claim 1's feeders.
3. **P11.** On the 48 regulated-sample feeders that are feasible without a
   regulator, with the regulator removed and primary deviation counted, the
   screen is conservative on **every one**: P9's failures come from the
   regulator's band, not from the feeders.

## What happens either way

Each prediction is reported as held or failed in FINDINGS claim 9. If P9
holds, claim 5's rescope gains the measured count and the README says the
regulator conclusion depends on the criteria, with numbers. If P9 fails low,
this model does not reproduce the published finding at scale and the
difference has to lie in what it leaves out (unbalance, laterals, real
regulator settings, line-drop compensation); FINDINGS says so. If P10 or P11
fails, the deviation criteria bite beyond regulators and claim 1's headline
gains a criteria qualifier. No threshold, sample, step count or scoring rule
will be changed after seeing the data.

## Outcome (added after scoring; everything above is unchanged)

The data were generated by the code committed with this file and committed on
their own in the next commit. Tests check the ancestry, that the scoring,
search and runner functions are character-for-character those registered, and
that nothing above this section has changed. Scored with `deviation_stats`,
unmodified.

| Prediction | Outcome | Detail |
|---|---|---|
| P9 | **Failed, low** | Regulator deviation made the screen permissive on 14 of 60 regulated feeders, 23%, under the registered 25% |
| P10 | **Held** | Primary deviation left claim 1's 300 feeders conservative; floor 2.30x |
| P11 | **Held** | With the regulator removed, all 48 stayed conservative under primary deviation; floor 3.01x |

**How to read P9.** It failed as stated, and no threshold was moved. As
registered, that means this model does not reproduce a high failure rate among
regulated feeders in general. What it does reproduce, found after scoring and
so exploratory: 11 of the 12 feeders that need their regulator to serve peak
load fall below the screen, against 3 of the 48 that could do without one.
Claim 5's sample put a regulator on every feeder, needed or not, and that is
what kept the overall rate under 25%. FINDINGS claim 9 reports both.

**Consequences applied, as registered.** P10 and P11 held, so claim 1 gains no
qualifier for primary deviation, and the failures P9 counts come from the
regulator's band rather than the feeders.
