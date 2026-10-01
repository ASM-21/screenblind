# Methods

Moved here from the README so the README can be read in thirty seconds. The content is unchanged; the numbers in it are checked by `tools/check_claims.py` exactly as they were when they lived in the README.

## Findings

**1. The average signal backfires in 11 of 13 grids. Not all of them.**

| Grid | Mix | Average signal | Marginal signal |
|---|---|---|---|
| ISNE | gas | **+33.0%** | -40.4% |
| BPAT † | hydro | +30.9% | -179.7% |
| PJM | coal/gas/nuclear | **+28.2%** | -27.5% |
| AUS_QLD | coal | +21.1% | -30.7% |
| ERCO | wind | +17.5% | -3.4% |
| CISO | solar | +15.5% | -4.5% |
| DE | high-renewable | +15.1% | **+4.9%** |
| FPL | gas | +14.6% | -13.1% |
| PL | coal | +14.0% | **+11.2%** |
| NL | gas | +12.3% | -0.2% |
| NYISO | gas/hydro/nuclear | **+1.9%** | -18.9% |
| ES | hydro/nuclear/wind | **-2.9%** | -58.2% |
| SE † | hydro/nuclear | -19.1% | -165.0% |

† MEF not identified (see the gate below); reported but excluded from ranges.

**2. There are two distinct failure modes, and conflating them was the error in
the original framing.**

- **Inversion** (9 of 13): the average signal picks actively wrong hours. The
  scheduler moves load *into* higher-marginal hours, so the captured spread is
  negative. PJM, ISNE, AUS_QLD, CISO, ERCO, FPL, DE, PL, BPAT.
- **Loss floor** (NYISO, NL): the signal picks the *right* hours, but the gain
  is too small to pay for the battery's round-trip losses. NYISO captures a
  +10.4% marginal spread against a 13.6% loss floor, so it still ends up
  slightly worse.

Only ES and SE clear both bars under the headline dispatcher; ES stops
clearing them once the battery must charge before it discharges (FINDINGS
claim 7).

**3. Optimizing on the correct signal is not sufficient either.** In DE (+4.9%)
and PL (+11.2%), a perfectly-informed scheduler following the marginal signal
*still* raises emissions. PL's marginal profile is nearly flat: its block
spread is **2.3%** of the mean against a **13.6%** loss floor. There is simply
no carbon arbitrage in a grid that burns coal around the clock, and a battery
that shifts load there just burns the round-trip losses.

This is the same mechanism behind track 6's negative result, but stated as a
condition you can check before building anything (see the criterion below).

**4. The resource mix does not predict the penalty. Signal shape does.**

| Predictor | Correlation with penalty |
|---|---|
| Zero-carbon share | -0.40 |
| Mean carbon intensity | +0.30 |
| Fuel concentration (HHI) | +0.32 |
| Fossil-fleet concentration | +0.02 |
| **Hourly correlation of the two signals** | **-0.91** |

I expected fleet heterogeneity to explain this: a grid burning one fuel around
the clock should have average ≈ marginal. It does not hold. Fossil-fleet
concentration correlates at +0.02, essentially nothing. What predicts the
penalty is how the two hourly profiles line up, which ranges from **-0.57**
(PJM, ISNE) to **+0.64** (SE), passing through zero in CISO and FPL.

The operational version: you can screen a grid with two 24-hour profiles and no
dispatch model at all.

**5. The renewable-ramp control is load-bearing, and DE is the sharpest case.**
Dropping it takes DE's regression from R² **0.007** to 0.975 and its MEF from
27 to 617 kg/MWh, a **23x** error. CISO moves 0.074 → 0.961 (3.7x on the MEF),
PJM only 0.878 → 0.937. The control's importance scales with the renewable
share it controls for, now across 13 grids rather than one before/after.

## A closed-form criterion

The whole dispatch outcome reduces to accounting. With round-trip efficiency
`eta`, mean signal `mu`, and mean yardstick values `lo` and `hi` at the charge
and discharge hours:

```
pct change = 100 * (lo/eta - hi) / mu
```

Dispatch helps iff `hi > lo/eta`. Since `lo < mu`, a block spread below
`1/eta - 1` (13.6% at eta = 0.88) cannot pay under any hour selection.

**This is an identity, not a discovery, and the distinction matters.** For the
marginal-signal case it is fully circular: `marginal_series` broadcasts one
24-hour profile, so the scheduler picks the same hours every day and the answer
falls out of the profile. `test_closed_form_reproduces_the_simulation_exactly`
checks agreement to 1e-6 in both directions, and what that verifies is the
**dispatch implementation**, not anything about grids. The empirical content is
elsewhere: *which* hours the average signal selects, and whether the resulting
`hi` and `lo` clear the bar.

## Cross-check against track 6

Same source data, independently written pipeline. PJM:

| Quantity | Track 6 | Here |
|---|---|---|
| Pooled MEF | 437.8 kg/MWh | 437.8 |
| Renewable coefficient | -472 kg/MWh | -471.9 |
| R² with control | 0.937 | 0.937 |
| R² without control | 0.878 | 0.878 |

Pinned by `test_pjm_reproduces_track6`.

Track 6 measured a +10.5% marginal increase from the average signal; this
measures +28.2%. That is a dispatch-model difference, not a data difference:
track 6 ran a PuLP MILP over a home battery plus an EV with state-of-charge and
power constraints, while this uses an unconstrained daily 4-hour block shift,
a more aggressive scheduler that digs deeper when pointed at the wrong signal.
Sign is the shared result; magnitude is model-dependent.

## Decisions that drive the results

**Signal and yardstick are separate arguments.** `evaluate(region, signal,
yardstick, ...)` takes both. Collapsing them makes the inversion unmeasurable,
since every scheduler trivially wins on the signal it optimized against.

**Results are gated on whether the MEF is identified.** BPAT and SE are
hydro-dominated, so their marginal unit is itself near-zero-carbon and the
first-difference regression has almost nothing to explain (BPAT R² = 0.076).
Percentages against a near-zero baseline produce BPAT's -179.7%, which is
arithmetic, not insight. Anything below R² = 0.5 is flagged and excluded from
reported ranges.

**Fuel columns are discovered from the header, never hardcoded.** BPAT has no
coal, FPL no wind or hydro, SE only four fuels, DE ten including geothermal.
A fixed list reads zeros instead of failing. This is why all six non-US regions
loaded through the loader unchanged.

**The default region set is all 13.** It was the seven US regions, and that
choice alone produced the false universal in the first version. Restricting to
`US_REGIONS` still reproduces the old unanimous result, which
`test_us_only_subset_reproduces_the_earlier_false_universal` documents
deliberately.

## Guarding the prose

The retracted claim lived in the README, so nothing failed when it stopped
being true. `tools/check_claims.py` now pairs every quoted figure with the code
that recomputes it and exits non-zero on drift:

```bash
PYTHONPATH=src python tools/check_claims.py          # verify prose vs code
PYTHONPATH=src python tools/check_claims.py --emit   # dump current values
```

It also fails if the README ever reasserts a universal result, or drops mention
of a counterexample.

## Limits

- **Generation is a load proxy, not demand.** These files carry generation by
  fuel and no demand column, so total generation is net of interchange. Every
  result is a within-BA-generation result, and import-heavy grids (NL, DE) will
  have understated MEFs. This is the largest caveat and EIA-930 / ENTSO-E
  interchange data would fix it.
- **The marginal signal is an hour-of-day profile**, not an hour-specific
  estimate. Real-time marginal dispatch would beat the numbers here.
- **2020-2021 data**, which includes pandemic load patterns. CISO, ERCO and DE
  have all added substantial storage and renewables since. Rankings are more
  durable than levels.
- Direct emissions only, no lifecycle. CarbonCast ships lifecycle factors; the
  swap is one line in `ingest.py`.
- The 13 grids are not a random sample of world grids, which is precisely the
  failure mode documented above. Treat "11 of 13" as a description of this
  sample, not an estimate of a population rate.

## Next

- Merge into `grid-lab/` as a track 6 sibling; promote the CarbonCast loader
  into `shared/` so this and `cader/` cannot drift.
- ENTSO-E interchange for the European BAs, to retire the load-proxy caveat
  where it bites hardest.
- Re-run the marginal-signal scheduler under track 6's constrained MILP to
  separate the dispatch-model effect from the signal effect cleanly.
- Price co-optimization (the A4 brief's full scope) still unbuilt: it needs
  LMPs, which remain blocked on egress.


## Adversarial re-run under alternative dispatchers

The headline dispatcher picks each day's cheapest and dearest hours regardless
of order, and cycles daily whether or not it pays. `robustness.py` re-runs the
full analysis three more ways: charging must precede discharging; the scheduler
idles when its own signal says a cycle cannot cover losses; and both together.
Results are written once to `results/` by `tools/run_robustness.py`, read by the
claim guard, and checked for freshness by a test, so the roughly 40-second
re-run is paid once rather than on every guard invocation. What survived and
what did not is FINDINGS claim 7.
