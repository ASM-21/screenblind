# Pre-registration: generation sited at the feeder end

**Written and committed before any end-siting hosting capacity was computed for
the sampled feeders.** The commit that adds this file precedes the commit that
adds `siting_sweep.csv`; a test checks the ancestry with git.

## Why

Every claim so far spreads generation evenly along the trunk, and the scope
conditions exclude single-point DER. A single project at the far end of a
feeder is the case the uniform model is kindest to, because voltage rise from
an injection grows with its electrical distance from the substation. If the
screen breaks anywhere without a capacitor bank, it should break there.

Testing that against screen 2.2.1.2 alone would attack a straw man. Fast Track
is a set of screens plus an eligibility table, and two parts of the set do
depend on where the project connects. The question is whether they catch what
the 15% screen, which is location-blind, lets through.

## The rule, from the primary record

FERC pro forma SGIP as posted after Order No. 2023-A; the eligibility table
dates from Order No. 792 (Docket RM13-2-000):

- **Section 2.1, eligibility** for certified inverter-based facilities at a
  line voltage of at least 5 kV and below 15 kV: **2 MW regardless of
  location, 3 MW on a mainline within 2.5 electrical circuit miles of the
  substation.** A mainline is "the three-phase backbone of a circuit",
  typically 4/0 AWG to 795 kcmil, which the modeled trunk is. State
  adaptations vary; Minnesota's, for one, allows 1 MW generally in the same
  voltage band.
- **Screen 2.2.1.2:** aggregated generation "shall not exceed 15 % of the line
  section annual peak load as most recently measured at the substation."
- **Screen 2.2.1.4:** aggregated generation "shall not contribute more than 10
  % to the distribution circuit's maximum fault current at the point on the
  high voltage (primary) level nearest the proposed point of change of
  ownership." Fault current falls with distance, so this screen tightens
  toward the feeder end.

## Design, fixed in advance

- **Feeders.** Claim 1's 300 feeders (150 per substation model), replayed from
  seed 17 by draw index. No new sampling, no change to the validity gate.
- **Placements.** Uniform (claim 1, read from `sweep_<tag>.csv`); tail quarter
  (equal shares on the last ceil(n/4) load buses, a subdivision); end (one
  project at the last bus).
- **Hosting capacity.** The same bisection, limits and minimum-daytime-load
  condition as claim 1, `tol_mw=0.01`.
- **Screens for an end project.** 15% of feeder peak; the section 2.1
  eligibility limit at the trunk length; screen 2.2.1.4 with the bolted
  three-phase fault at the end bus, 1.0 pu prefault (the strictest reading),
  and inverter fault contribution `k` x rated current for k in {1.1, 1.2,
  1.5, 2.0, 5.0}. 2.0 is the literature's rule of thumb (Keller and Kroposki,
  NREL/TP-550-46698); 5.0 is a sub-cycle peak, reported as an extreme bound.
  Fast Track admits the tightest of the three.
- **Per-section reading,** reported, not predicted: 15% of the tail section's
  own peak with one sectionalizer at 1/2 or 2/3.
- **Directed search.** Claim 2's coordinate descent (3 rounds, 7-point grid)
  from its three adversarial corners, regulated substation model, generation
  at the end. The six random restarts are omitted to fit the compute; the
  corners are the adversarial starts.
- **Scoring.** `hcsweep.siting.siting_stats`, committed with this file.

## What the author knew

Before this commit the implementation was run only on the default
`FeederSpec` and hand-built specs in `tests/test_siting.py`. Claim 1's specs
were replayed to confirm the replay, with no hosting capacity computed. The
author had seen claim 1's results (uniform floor 2.30x, directed-search
minimum 1.43x), and the predictions are derived from them: on a
voltage-limited trunk, one project at the end hosts about (n+1)/2n of the
uniform amount, so the floor should drop to roughly 1.2-1.3x and the hunt
minimum to roughly 0.8x. The fault-screen prediction follows from baseline
feasibility, which caps peak load relative to feeder-end fault level.

## Predictions

1. **P4.** Among feeders whose uniform hosting capacity is voltage-limited,
   end siting hosts a median of **0.50 to 0.65** of the uniform amount.
2. **P5.** With one project at the end, the 15% screen alone stays
   conservative on **all 300** feeders, with the floor between **1.0x and
   1.6x**.
3. **P6.** The directed search finds a feeder inside the box where the 15%
   screen alone is **permissive** for an end project (ratio below 1).
4. **P7.** At every fault multiple from 1.1 to 2.0, screen 2.2.1.4 allows
   **more** than the 15% screen for an end project on every one of the 300
   feeders, so it never binds. This one is arithmetic on claim 1's stored
   columns rather than a simulation outcome; it is registered because it is
   the argument, not because it is risky.
5. **P8.** If P6 finds a counterexample, neither the eligibility limit nor
   screen 2.2.1.4 at k up to 2.0 removes it.

## What happens either way

Each prediction is reported as held or failed in FINDINGS claim 8. If P5
fails, every README statement of claim 1's floor gains a placement qualifier.
If P6 holds, claim 2's "never below 1" is scoped to uniform placement wherever
it is quoted. If P7 or P8 fails, claim 8 reports which feeders the fault screen
protects and at which multiple. No placement, multiple, tolerance or scoring
rule will be changed after seeing the data.

## Outcome (added after scoring; everything above is unchanged)

The data were generated by the code committed with this file and committed on
their own, with nothing else, in the next commit. A test checks that this file
is an ancestor of both data files, that the scoring and design functions are
character-for-character those registered, and that nothing above this section
has changed. Scored with `siting_stats`, unmodified.

| Prediction | Outcome | Detail |
|---|---|---|
| P4 | **Held** | End siting hosts a median 0.589 of the uniform amount on the 272 voltage-limited feeders |
| P5 | **Held** | The 15% screen alone stayed conservative for an end project on 300 of 300 feeders; floor 1.237x |
| P6 | **Held** | All three corners descended to the same feeder, at 0.684x |
| P7 | **Failed** | At k = 2.0 the fault-current screen was tighter than the 15% screen on 2 of 300 feeders |
| P8 | **Held** | At P6's feeder the eligibility limit allows 2,000 kW and the fault-current screen 624 kW at k = 2.0 (250 kW even at k = 5.0), against 154 kW of hosting capacity |

**How to read P7.** The prediction was stated as arithmetic, and the
arithmetic was wrong for one of the two substation models. Both feeders where
the fault screen binds use the regulated model, in which the substation
regulator holds voltage whatever the source strength, so a weak source passes
the peak-load voltage check while still limiting fault current. Under the
explicit-source model the fault screen was never tighter (floor 1.45x at
k = 2.0). As registered, FINDINGS claim 8 reports which feeders and why. It
changes no safety conclusion: on both feeders the 15% screen was already
conservative, at 2.80x.

**Consequences applied, as registered.** P6 held, so claim 2's "never below 1"
is scoped to generation spread along the trunk wherever it is quoted. P5 held,
so claim 1's floor stands without a placement qualifier.

## Correction (added after the bisection audit; everything above is unchanged)

An audit of every bisected hosting capacity in the repository
(`tools/audit_bisection.py`, docs/METHODS.md) found one result in this test's
data that skipped a violation: explicit-source feeder 214, generation shared by
the last quarter of load buses. Bisection stored 13.41 MW, thermal-limited;
voltage first crosses 1.05 pu at 6.65 MW. The search routines now return the
first violation, and that one row of `siting_sweep.csv` was regenerated with
the fixed code, two cells changed, logged in `audit_corrections.csv`. No
prediction above uses tail-quarter hosting capacity, so P4-P8 and every number
in the outcome are unchanged; a test checks that the rest of the file is
reproduced exactly.

