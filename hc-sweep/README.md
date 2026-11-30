# hc-sweep

Before a utility runs a detailed study on a small solar or storage project, it
applies quick screens. The best known lets a project skip study if total
generation on the feeder stays under **15% of that feeder's peak load**.

**How conservative is that screen? Very, except where voltage headroom is
thin, which the screen never looks at.** Across 300 randomly sampled feeders,
the feeder could physically host a median of **8.03x** what the screen allows,
and never less than **2.30x**. A directed search for the worst possible feeder
got that down to **1.43x**. Mid-line voltage regulators and IEEE 1547 volt-var
control never produced a feeder where the screen let through more than the
feeder could take, judged by overvoltage and thermal limits. Counting a
regulator's own deviation limit, as utility hosting-capacity maps do, changes
that for regulators: the screen fails on 11 of the 12 sampled feeders that need
their regulator to serve peak load (FINDINGS claim 9).

Two things did, by the same route. A fixed or time-clocked capacitor bank made
the screen permissive on **6 of 82** feeders, every one left with under 0.8% of
voltage headroom at light load before any solar connected; voltage-controlled
banks never did. And a single project at the far end of a feeder whose
substation runs at the top of the voltage band defeated it in a pre-registered
search, at **0.68x**, with none of Fast Track's other screens catching it.
Reading the screen per line section, as its text says, does (FINDINGS claim
8). The screen that larger projects face next, supplemental review's
100%-of-minimum-load test, is more fragile still to fixed banks (claim 7).

**On circuits derived from real utility feeders it held where it should, and
one shortcut did not.** EPRI publishes six test circuits derived from real
feeders, unbalanced and with laterals. With generation spread across each
feeder, the screen stayed conservative on all six, at **3.96x** to **24.52x**,
counting primary voltages only (claim 10, pre-registered). A published study of
one of the six that also counts customer secondaries finds the margin much
thinner, about 1.3x, so read these as upper bounds. A single project
beat the screen read feeder-wide at 27 of 1,594 buses, every one behind one
circuit's step-down transformers, where the screen's per-section wording and
Fast Track's eligibility table both catch it. Claim 8's power-flow-free check
did not survive unbalance.

![300 sampled feeders, every one above the line where the 15% screen would stop being conservative](figures/01_population.png)

**That the screen is conservative is not a new finding**, so here is exactly
what is and is not new:

| Already established | What this repo adds |
|---|---|
| The screen is conservative. EPRI (2013): one 12.47 kV feeder at ~4.7x. Sandia/EPRI: 16 feeders | The *distribution* across a controlled population, and a hunt for a counterexample that failed while generation was spread along the trunk |
| Voltage usually binds before thermal limits (Reno et al., Sandia) | The fraction, about 91% voltage |
| Regulators without reverse-power detection reduce hosting capacity | A magnitude, median 22%, which no published source corroborates |
| Feeders with line regulators fell below the screen once voltage-deviation limits are counted (Rylander, Broderick, Reno et al. 2015) | The mechanism, in a pre-registered test: the regulator's own band does it, and almost only on feeders that need the regulator; under overvoltage and thermal limits alone, no regulator counterexample |
| Hosting capacity depends on where generation connects (same study) | One end-sited project defeats the 15% screen while Fast Track's location-dependent screens (fault current, eligibility) let it through; a closed form says where |
| Hosting capacity on EPRI's J1, counting secondaries: 19.3% of a peak that includes its aggregate load (Dalal et al. 2025). A 12.5 kV feeder with line regulators below the screen once thresholds are adjusted at regulator nodes (Rylander and Smith 2012) | The screen tested on all six public EPRI circuits under a pre-registered design: what transfers from the synthetic results, what does not, and why |
| Fixed capacitors cause overvoltage on sunny, low-load afternoons; the remedy is switched control (EPRI; Qamar et al. 2023) | That this can make the 15% screen **permissive**, confined to feeders the bank leaves with under 1% light-load headroom |
| FERC set the supplemental-review screen at 100% of minimum load over utility objections that it was too permissive (Order No. 792) | That screen holds structurally without fixed capacitors, but with them fails on **16 of 82** feeders even read per line section: the utilities' concern, borne out where fixed banks exist |

The full record is in [LITERATURE.md](LITERATURE.md).

**Why it is conservative by design.** The 15% figure is two rules of thumb
multiplied together: minimum load on a radial circuit is typically ~30% of
peak, and backfeed concern begins near 50% of minimum load, so 50% x 30% = 15%
(PG&E DIH #094680; NREL/TP-5500-56790, pp. 22-24). Both approximations err
cautious, and they compound.

**Scope, because the name is now ambiguous.** This is the **SGIP Fast Track
screen, section 2.2.1.2**, for small generator interconnection. It is **not**
the 2025-2026 FERC large-load expedited interconnection tracks (show-cause
orders of 18 June 2026), which are transmission-level and unrelated.

**A trap found along the way.** Two pandapower parameters, `s_sc_max_mva` and a
transformer's `tap_changer_type`, are silently ignored by the power flow, so a
model can appear to vary source strength or tap position while varying nothing.
Both are pinned by tests.

```bash
pip install -c ../constraints.txt -e . && pip install pytest
python -m pytest -q            # full test suite
python tools/check_claims.py   # recomputes every number in this README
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

## The result

| | |
|---|---|
| Feeders | 360 synthetic radial 12.47 kV feeders, plus a directed adversarial search; six EPRI test circuits derived from real feeders |
| Screen conservative in | 300 of 300 sampled feeders |
| Median physical hosting capacity / 15% allowance | 8.03x |
| Lowest, random sampling | 2.30x |
| Lowest, adversarial search | 1.43x |
| Binding limit | voltage in about 91% of feeders, thermal in the rest |
| Screen permissive with a fixed capacitor bank | 6 of 82 feeders, none with at least 1% light-load headroom |
| Screen permissive for one project at the feeder end | none of 300 sampled feeders; one found by directed search, caught by the per-section reading |
| Screen permissive counting regulator voltage deviation | 11 of 12 feeders that need their regulator; 3 of 48 that do not |
| EPRI circuits, generation spread across the feeder | conservative on 6 of 6; median 7.20x at the reference load level |
| EPRI circuits, one project at each three-phase bus | 27 of 1,594 buses below the feeder-wide allowance, all behind ckt24's step-down transformers |

With generation spread along the trunk and no fixed capacitor bank, no
counterexample was found within the sampled ranges: not under random sampling,
directed search, IEEE 1547 volt-var control, or mid-line voltage regulators in
either reverse-flow mode. That is a bounded negative result, not a general
one, and it counts only overvoltage and thermal limits. Two conditions break
it, and both consume light-load voltage headroom: a fixed or time-clocked bank
(FINDINGS claim 6), and one project at the far end of a feeder whose
substation sits at the top of the band (claim 8). Both were tested the hard
way. The capacitor-bank headroom thresholds were read off the sample they
describe, so they were [pre-registered](docs/PREREGISTRATION.md) and tested on
fresh feeders; all three predictions held, one narrowly. The end-siting test
was [pre-registered](docs/PREREGISTRATION-SITING.md) before any of its data
existed; four of five predictions held, and the one that failed is reported
with its reason. So was the voltage-deviation test
([registration](docs/PREREGISTRATION-DEVIATION.md)); two of three held, and the
miss is explained in the open as found after scoring. The test on EPRI's
circuits was [pre-registered](docs/PREREGISTRATION-EPRI.md) too; five of
seven predictions held, and the two failures moved claim 8's scope rather than
its direction. The scope conditions are stated once, at the top of
[FINDINGS.md](FINDINGS.md).

**Every hosting capacity here was audited for a trap in its own method.**
Bisection assumes that once a project size violates a limit, every larger size
does too, and voltage does not always behave that way.
`tools/audit_bisection.py` re-walked every stored result from zero output to
its reported size and found one of 1,640 that skipped a violation. The searches
now return the first violation by construction, and the flagged result was
regenerated with the fixed code (docs/METHODS.md). On EPRI's circuits a denser
audit found 12 more, all where a substation tap changer lets voltage overshoot
in a window narrower than the search's scan; they were corrected, no verdict
moved, and `tools/audit_epri.py --check` keeps it that way.


## Read further

| File | What it is |
|---|---|
| [FINDINGS.md](FINDINGS.md) | Numbered claims, each depending only on those above, with scope conditions and what would falsify the argument |
| [LITERATURE.md](LITERATURE.md) | Prior art and the primary regulatory record, searched after the results existed, and what that search changed |
| [docs/METHODS.md](docs/METHODS.md) | The full method narrative: design decisions, robustness checks, and assumptions that were corrected along the way |

## Usage

```bash
python tools/run_sweep.py --tag regulated --target 150 --chunk 50
python tools/run_sweep.py --tag explicit --target 150 --chunk 50 --explicit
python -m pytest -q                   # full test suite
python tools/run_voltvar.py --chunk 12        # ~20 s per feeder
python tools/run_regulator.py --chunk 20     # ~11 s per feeder
python tools/make_figures.py
python tools/make_voltvar_figures.py
python tools/make_regulator_figures.py
python tools/run_siting.py --tag regulated --chunk 25   # claim 8, ~7 s per feeder
python tools/run_siting.py --tag explicit --chunk 25
python tools/run_siting.py --hunt
python tools/run_siting_explore.py              # exploratory parts of claim 8
python tools/run_deviation.py --sample regulated  # claim 9, ~12 min each
python tools/run_deviation.py --sample claim1
python tools/audit_bisection.py --target sweep  # also siting, hunt, capbank, voltvar, regulator
python tools/apply_audit.py --check             # fails if any stored result skips a violation
python tools/fetch_epri.py                      # claim 10: EPRI's circuits, pinned and verified
python tools/run_epri.py --part distributed     # ~2 min
python tools/run_epri.py --part nodal           # about an hour; resumable, splits by --circuit
python tools/run_epri.py --part merge
python tools/run_epri_explore.py --pockets --phase-rise   # exploratory parts of claim 10
python tools/audit_epri.py --check              # fails if any EPRI result skips a violation
python tools/check_claims.py
```

`run_sweep.py` is resumable: each call appends a chunk and exits, and the RNG is
advanced by the number of draws already consumed so results do not depend on
chunk size. A full 150-feeder sweep takes roughly 11 minutes.

## Open blocker

**None for the simulation.** The synthetic results run offline. EPRI's
circuits are fetched once by `tools/fetch_epri.py` from a pinned commit of the
DSS-Extensions mirror and checked byte for byte; on 18 October 2026 that
commit was still the mirror's head.

What remains is data this environment cannot reach or that is not public.
Customer secondaries are the largest gap: the one published study of a shared
circuit counts them and finds the screen's margin on J1 far thinner than
claim 10 does (LITERATURE.md). The DPV circuits' own load shapes were
published on EPRI's site, outside the repository, so their light load is an
assumption evaluated at three levels. Utility feeder models are not public.
LBNL, PJM Data Miner, EIA, OpenEI URDB, OEDI and ENTSO-E were refused at the
egress proxy on 18 October 2026. Every number here is a statement about a
synthetic parameter space or about six public test circuits, never about a
specific utility's feeders, and FINDINGS says which for every claim.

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
  capbank.py    shunt capacitor bank, fixed or voltage-controlled, with a validity gate
  supplemental.py supplemental review's 100%-of-minimum-load screen, per feeder and per section
  siting.py     one project at the feeder end against Fast Track's full screen set
  headroom.py   light-load headroom at a point, and the closed form it implies (exploratory)
  deviation.py  voltage-deviation criteria with regulating devices held, first-crossing search
  dssfeeder.py  the same search on OpenDSS circuits, unbalanced and with laterals
  epri.py       EPRI's six test circuits: provenance, the registered study and its scoring
tools/          run_sweep.py, run_voltvar.py, run_regulator.py, run_capbank.py, run_supplemental.py,
                run_siting.py, run_siting_explore.py, run_deviation.py, add_headroom.py,
                fetch_epri.py, run_epri.py, run_epri_explore.py,
                audit_bisection.py, apply_audit.py, audit_epri.py,
                make_*_figures.py, check_claims.py
docs/           METHODS.md: full method narrative
                PREREGISTRATION.md: predictions committed before the holdout, and outcome
                PREREGISTRATION-SITING.md: predictions committed before the end-siting data, and outcome
                PREREGISTRATION-DEVIATION.md: the same for the voltage-deviation criteria
                PREREGISTRATION-EPRI.md: the same for EPRI's test circuits, with one amendment
tests/          test suite; counts in ../MANIFEST.md
figures/        every figure is regenerated by tools/, checked against the code in CI
data/           epri_manifest.sha256 pins the fetched circuits; the circuits themselves are not committed
```
