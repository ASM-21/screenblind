# Pre-registration: the claims on EPRI's test circuits (claim 10)

**Written and committed before any hosting capacity, voltage, loading or fault
quantity was computed on the six circuits below.** The commit that adds this
file precedes the commits that add `epri_distributed.csv` and
`epri_nodal.csv`; tests check the ancestry with git, check that the scoring,
search and runner code is character-for-character what this commit holds, and
check that nothing above the outcome section is ever edited.

## Why

Every number in claims 1-9 is a statement about a synthetic parameter box:
balanced three-phase trunks, no laterals, one stylized device at a time. The
README names validation on real topology as the open item. Utility feeder
models are not public, but six circuits derived from real utility feeders
are: EPRI distributes them with OpenDSS under a BSD license. They are
unbalanced, have single-phase laterals and service transformers, and carry
regulators and capacitor banks with the controls their owners configured.
Three of them ship a year of hourly load shapes.

This study asks whether three results survive the move:

- **claim 1**, that the 15% screen is conservative with generation spread
  across the feeder and no fixed capacitor bank in service;
- **claim 6**, that a fixed bank makes the screen permissive only where it
  leaves under 1% of light-load voltage headroom;
- **claim 8**, that a single project defeats the screen only where light-load
  headroom is thin, and that a power-flow-free comparison of the rise a
  project causes against that headroom errs in the safe direction.

## The circuits

Structure only, read from the files before registration. Peak is coincident
over the feeder's own loads, losses excluded; minimum daytime load is the
smallest feeder total between 10:00 and 14:00 over the year.

| Circuit | Primary | Three-phase primary buses | Feeder loads | Regulation | Banks | Load shapes | Peak | Minimum daytime load |
|---|---|---|---|---|---|---|---|---|
| ckt5 | 12.47 kV | 203 | 1,379 | none; source at 1.05 pu on the 115 kV side | 4, current-controlled | 8,760 h, 3 classes | 7,014 kW | 21.7% (11 October, 11:00) |
| ckt7 | 12.47 kV | 200 | 867 | none; source at 1.05 pu on the 115 kV side | 2, voltage-controlled | 8,760 h, per load | 5,058 kW | 48.1% (19 October, 11:00) |
| ckt24 | 34.5 kV, some 13.2 kV | 379 | 3,890 | substation LTC, 123 V, 3 V band, line-drop compensation | 3, fixed | 8,760 h, per phase | 27,633 kW | 20.9% (30 September, 11:00) |
| J1 | 12.47 kV | 347 | 1,384 | substation LTC and eight single-phase line regulators, 124 V, 2 V band | 5: 2 fixed, 3 voltage-controlled | flat | 5,950 kW | assumed |
| K1 | 13.2 kV | 204 | 320 | substation LTC, 122 V, 3 V band | 1, fixed | flat | 4,770 kW | assumed |
| M1 | 12.47 kV | 261 | 1,469 | substation LTC, 122 V, 3 V band | 3, kvar-controlled | flat | 5,744 kW | assumed |

K1 and M1 each serve a second feeder modeled as one aggregate load, ckt7 serves
its other feeders the same way, and J1 has an aggregate load at its substation;
those loads stay in the circuit at light-load level but count toward no
feeder's peak and are not checked.

## Design, fixed in advance

**Source.** `tools/fetch_epri.py` takes the circuits from the DSS-Extensions
mirror of the OpenDSS repository at commit `3b208397`, and every file must
match `data/epri_manifest.sha256`. Each circuit is compiled from a scratch
copy, so nothing is ever written beside the fetched files.

**The feeder.** Everything downstream of the head element named in
`hcsweep.epri.CIRCUITS`; the head must be radial.

**Light load.** For ckt5, ckt7 and ckt24, every load (aggregates included) is
set to its own yearly shape at the hour in the table. For J1, K1 and M1, whose
shapes are flat, every load is set to a stated fraction of its allocated kW:
**20%, 30% and 55%**, the synthetic sample's extremes and the screen's own
design assumption between them. **30% is the reference level**; the other two
are reported, and enter P12 and P13 as written below.

**Limits.** Every primary node (1 to 35 kV line to line), phase to neutral,
against 1.05 pu; every primary line except declared switches, and every
transformer on the feeder or its path to the source except service
transformers, against its normal rating. Secondaries are out, as in the
synthetic model, which has none. Two circuits leave lines unrated, and
OpenDSS then assumes 400 A, which is not data: every line of M1 (its files
give impedances and no ampacities), and ckt5's zero-impedance substation
connector. Those are not thermally checked, so M1's hosting capacities are
voltage and transformer limits only. ckt24 has two closed underground primary
loops (25 and 52 buses); the power flow solves them as modeled, and the
estimate below walks a spanning tree through them.

**Controls.** OpenDSS static control mode: regulators tap and switched banks
switch. Each evaluation starts from the device state the light-load case
settled to, so no answer depends on the order in which sizes were tried.

**Bank configurations.** *Modeled*: as EPRI ships them. *Fixed*: every bank in
service, controls disabled, the claim-6 case. *None*: every bank out.

**Distributed generation**, the analogue of claims 1-7: unity power factor,
in proportion to each feeder load's allocated kW, attached at the primary
terminals of its service transformer (or at the load, if the load is on the
primary). Searched from zero to 10 times peak, to 0.5% of the allowance, by
bisection and then the first-violation scan claims 1-9 use
(`hosting.first_violation`). All three configurations at every level.

**Nodal generation**, the analogue of claim 8: one balanced three-phase
project at unity power factor, at each three-phase primary bus, searched from
zero to 20 times the allowance. Configurations *none* and *modeled* at the
reference level; for J1, K1 and M1, also *none* at 20% and 55%, reported as
sensitivity and scored by nothing.

**Validity.** A circuit, configuration and level whose light-load case already
violates a limit with no generation is excluded and counted, as claim 6
excluded a bank that overvolts the feeder by itself.

**Non-convergence.** A size at which the power flow or the control loop does
not settle counts as a violation, as in claims 1-9. The counts are reported;
if any verdict below would differ without those results, FINDINGS says so.

**Claim 8's estimate, generalized from a trunk to a tree**
(`epri.headroom_estimate`). A project at bus *b* exporting *P* raises every
bus that shares its path to the source. Walking up from *b*, each bus *a* on
that path carries a region (its own nodes and every branch hanging off it away
from *b*), which rises by about *P R(a) / V^2*, with *R(a)* the
positive-sequence series resistance from the source to *a*, taken from a fault
study with every load and bank disabled. Every regulating device is held where
it sat at light load, as claim 9 holds them. The estimate is the smallest *P*
that takes any region to 1.05 pu. It needs the light-load case and a fault
study, both of which a planner already has, and no further power flow.

**Scoring.** `hcsweep.epri.epri_stats`, committed with this file.

## What the author knew

Claims 1-9 and their numbers, and the table above, which comes from compiling
each circuit, walking its topology, and reading its load shapes. Compiling a
master file runs whatever solve commands it contains, at the file's own
default load, and each circuit was solved ten more times at that load to time
it (0.3 to 8.9 ms per solve). No voltage, power, loading, fault or hosting
quantity from any EPRI circuit was printed or recorded.

The harness was developed on two things only:

- **Synthetic feeders**, where it must agree with pandapower: on the 8 sampled
  feeders the test suite checks, both substation models, it reproduces
  pandapower's hosting capacity to within 2 kW and the binding limit exactly.
- **IEEE's 13, 34 and 123 node test feeders**, which are not in the sample.
  The dry run on them changed the design twice before this commit. The first
  version of the estimate stopped at the nearest regulator and exceeded the
  power flow on 70% and 82% of voltage-limited buses on the 34 and 123 node
  feeders (both bank configurations pooled), because export through a
  regulator raises the buses upstream of it. The registered version holds
  every device and walks to the source. With banks out it exceeded the power
  flow on none of the 43 voltage-limited buses, running 44% and 37% low on
  average; with the 123 node feeder's fixed banks in service it exceeded it
  on 4 of 18, by up to 6%. That is why P15 is scored with banks out, and the
  looseness, the price of holding devices, is why P15b is scored only on the
  two circuits that have none. And a bank that its control had
  switched off stayed off when the device state was restored, because the
  control opens the bank's terminal rather than changing its step; restoring
  now closes the terminal too, and a test checks it. On the 34 node feeder,
  whose source holds its substation at 1.05 pu, one three-phase bus failed the
  15% screen, at 0.97x: claim 8's mechanism, on a circuit outside the sample.

## Predictions

1. **P12 (claim 1).** With every bank out and generation distributed, the 15%
   screen is conservative, hosting capacity above the allowance, on **every**
   circuit at every level evaluated where the light-load case is valid.
   Scored only if at least four circuits are valid at the reference level.
2. **P12b.** The median ratio across the circuits, banks out at the reference
   level, is **below claim 1's 8.03x**. Single-phase laterals carry their
   share of generation on one conductor, which raises voltage faster per kW
   than a balanced trunk.
3. **P13 (claim 6).** In every configuration and at every level, every case in
   which the distributed screen is permissive has **under 1%** light-load
   headroom: 1.05 pu less the highest light-load primary voltage, no
   generation connected.
4. **P13b (claim 6, voltage control).** On ckt7, whose two banks are both
   voltage-controlled, hosting capacity as modeled is **within 1%** of banks
   out, at its own minimum daytime load.
5. **P14 (claim 8).** With every bank out at the reference level, a single
   three-phase project at the feeder-wide 15% allowance is hostable at
   **every** three-phase primary bus of every circuit: claim 8's 300 sampled
   feeders never failed, even at the far end. Scored only if at least four
   circuits are valid.
6. **P15 (claim 8's estimate).** Banks out at the reference level, on every
   circuit with at least ten voltage-limited three-phase buses, the estimate
   exceeds the power-flow hosting capacity by more than the search tolerance
   at **no more than 5%** of them.
7. **P15b.** On ckt5 and ckt7, which have no regulating device, so holding
   devices costs the estimate nothing, its median error on voltage-limited
   buses lies **between -20% and 0** (synthetic, claim 8: -6.8%).

**An expectation, stated so it can be checked, and scored by nothing.** If P14
fails, the author expects ckt5 to be where: it is the one circuit that
combines an unregulated substation with its source at 1.05 pu and a minimum
daytime load near 20% of peak, which are claim 8's counterexample conditions.
ckt24 has a similar light load, but an LTC holding its bus near 1.025 pu, and
line-drop compensation that lowers it further when load is light.

## What happens either way

Each prediction is reported as held or failed in FINDINGS claim 10, and no
level, threshold, configuration, tolerance or scoring rule will be changed
after seeing the data. If P12 holds, claim 1's headline gains its first
real-topology support and the README says how far it reaches; if it fails,
claim 1 is rescoped in place to the synthetic box, with the circuit that broke
it. If P13 fails, claim 6's 1% threshold does not transfer and is rescoped to
the synthetic sample. If P14 fails, claim 8's sampled result does not
transfer, and the circuits and buses where it fails are reported with their
headroom; P15 then says whether the power-flow-free test would have caught
them. If P15 fails, the estimate is not safe on real topology and the README
stops describing it as erring in the safe direction.

## Not modeled

Customer secondaries and service transformers' own limits; single-phase
projects on laterals; several projects at once; protection; the voltage
deviation criteria of claim 9; time series of load and solar output (one
light-load hour stands for the year, as in claims 1-9); and the full load
shapes of J1, K1 and M1, which EPRI published outside the repository and which
are therefore an assumption here, evaluated at three levels.

## Amendment before the data were committed (everything above is unchanged)

**What happened.** The nodal run for J1 with its banks and regulators as
modeled, at the 30% reference level, stopped with an error at bus `b18902`:
OpenDSS reported "Max Control Iterations Exceeded" at the search's upper bound,
20 times the allowance. The registered rule counts a control loop that does
not settle as a violation, and the registered `DSSFeeder.check` meant to apply
it, by comparing the control iteration count against the cap. But
DSS-Extensions raises an exception when the cap is reached instead of
returning, so that comparison never ran and the run stopped instead.

**The change.** `check` now catches that one error number (485) and returns
non-convergence; any other OpenDSS error still stops the run. A test pins the
registered source with exactly this edit applied and nothing else, and another
checks that a different error number still raises.

**What was known when it was made.** This is not blind. The distributed
results, the nodal results for ckt5, ckt7, ckt24, K1 and M1, and two of J1's
four nodal runs had been computed and summarized. None of those can change: the
error was never raised while they were computed, or the run would have stopped,
so the new branch never executes for them, and tests reproduce stored rows
from the amended code. It applies to the 267 buses of J1's modeled run not yet
computed and to J1's banks-out run at 55%, which were computed after this
commit, one run per process; a row does not depend on what was computed before
it (the design above, and tested).

**At the bus that stopped the run**, the only size that failed to settle was
the upper bound itself, where voltage already binds far below it, so the
hosting capacity there is the voltage limit, 2.5 times the allowance. Raising
the cap from 200 to 2,000 iterations did not let that size settle either: the
controls hunt rather than converge slowly. The non-convergence counts are
reported in FINDINGS claim 10, as registered.

## Outcome (added after scoring; everything above is unchanged)

The data were generated by the code committed with this file, as amended
above, and committed on their own in the next commit. Tests check that this
file is an ancestor of both data files, that the scoring, search and runner
code is character-for-character what was registered apart from the one
recorded amendment, and that nothing above this section has changed. Scored
with `epri_stats`, unmodified.

| Prediction | Outcome | Detail |
|---|---|---|
| P12 | **Held** | Banks out, generation spread with load: conservative in 12 of 12 cases on six circuits, floor 3.96x (ckt5) |
| P12b | **Held** | Median 7.20x at the reference level, below claim 1's 8.03x |
| P13 | **Held, untested** | No case in any configuration or level was permissive, so the 1% condition was never exercised; 4 cases with every bank fixed were excluded as invalid, ckt5 and J1 at all three levels |
| P13b | **Held, weakly** | ckt7 hosts the same 5,844 kW with and without its banks, thermal-limited both ways, so voltage control was never at issue |
| P14 | **Failed** | 27 of 1,594 buses fall below the feeder-wide allowance, all on ckt24, all thermal, all behind two 2,500 kVA step-down transformers; lowest 0.70x |
| P15 | **Failed** | On ckt5 the estimate exceeds the power flow at 43 of 176 voltage-limited buses, 24.4%; on the four other scored circuits at none |
| P15b | **Held** | Median error -16.4% on ckt5 and ckt7 |

**The expectation was wrong.** P14 did not fail on ckt5, which came closest
among voltage-limited circuits, at 1.20x, and held. It failed on ckt24, by a
thermal route the registration did not anticipate.

**Non-convergence decided one result, and no verdict.** One nodal hosting
capacity of 4,812 has non-convergence as its binding limit: J1, banks out at
55% minimum load, a sensitivity run no prediction scores, at 18.18 times the
allowance. No distributed result does. So no verdict above depends on how
non-convergence is counted.

**Consequences applied, as registered.** P12 held: the README says claim 1
holds on six EPRI circuits, on primary voltages only. P13 held only because
nothing was permissive, so claim 6's threshold stays a statement about the
synthetic sample, and FINDINGS says so. P14 failed: claim 8 is rescoped in
place to a single-voltage trunk, and FINDINGS claim 10 reports the failing
buses with their headroom (0.72% to 0.85%) and whether the estimate caught
them (it did, through voltage rather than the transformer limit that binds).
P15 failed: the README no longer describes the estimate as erring in the safe
direction, and claim 8's statement of it is rescoped in place to balanced
feeders. Everything found after scoring, including why the estimate misses on
ckt5 and which of Fast Track's other screens catch ckt24's failures, is
labelled exploratory in FINDINGS claim 10.

## Correction (added after the audit; everything above is unchanged)

An audit of every result a skipped violation could have hidden behind
(`tools/audit_epri.py`, 618 results re-walked at 48 sizes, and 1,626 walked
from zero to their allowance) found 12 that the registered search had
skipped past. The worst was ckt24 with its fixed banks in, as modeled and with
every bank fixed, which are the same circuit: voltage crosses 1.05 pu at
10.4 MW and falls back when the substation tap changer steps, and the
registered search stored 24.3 MW. It now holds 10.4 MW, 2.51 times the
allowance. The other ten are on J1, where nine regulating devices make the
same saw-tooth. Each was searched again below the violation the audit found,
audited again, and patched in place (hosting capacity, binding limit, ratio),
logged in `epri_corrections.csv`; a test checks that the results differ from
the committed data in exactly those cells.

No verdict changes. None of the twelve is a banks-out distributed result at
the reference level, so P12b's median is untouched; P12's floor stays on
ckt5; no corrected result falls below its allowance, so P13 and P14 are
unchanged; and P15's misses stay at 43, all on ckt5, because every corrected
J1 hosting capacity still sits far above its estimate. Every number in the
outcome above holds on the corrected results, and the guard checks it there.
