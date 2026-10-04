# Pre-registration: out-of-sample test of the headroom thresholds

**Written and committed before any holdout data was generated.** The commit
that adds this file precedes the commit that adds `capbank_holdout.csv`; `git
log --follow` on both files shows the order.

## Why

FINDINGS claims 6 and 7 report that the capacitor-bank counterexamples
disappear above a light-load voltage headroom threshold: 1% for the Fast Track
screen, 1.5% for the supplemental minimum-load screen read per line section.
Both thresholds were read off the same 82 feeders they describe. That is a
description of a sample, not a tested rule. This is the test.

## Design, fixed in advance

- **Sample.** 60 new feeders, drawn by `tools/run_capbank.py` with
  `--seed 61` (the original sweep used seed 59), written to
  `capbank_holdout.csv`. Same parameter box, same validity gate, same bank
  sizing rule (30-100% of peak reactive load at the two-thirds point).
- **Screens.** Fast Track (15% of peak) and the supplemental minimum-load
  screen read per line section with a midpoint sectionalizer, computed by the
  same code as claims 6 and 7.
- **Only fixed banks are tested.** Voltage-controlled banks produced no
  counterexample under either screen in the original sample.

## Predictions

1. **P1.** No validly configured holdout feeder with at least **1.0%**
   light-load headroom makes the Fast Track screen permissive.
2. **P2.** No validly configured holdout feeder with at least **1.5%**
   light-load headroom makes the per-section minimum-load screen permissive.
3. **P3.** Counterexamples to the minimum-load screen will outnumber
   counterexamples to Fast Track in the holdout, as they did in the original
   sample (16 versus 6).

## What happens either way

Each prediction is reported as held or failed in FINDINGS. If P1 or P2 fails,
the threshold in the corresponding claim is withdrawn and the claim rescoped
in place to say the headroom condition is necessary but not a usable cutoff.
No threshold will be adjusted after seeing the holdout.


## Outcome (added after scoring; everything above is unchanged)

Generated in the commit after the one that added this file. 60 feeders drawn
with seed 61; 5 excluded by the misapplied-bank gate, as pre-specified; 55
scored. Headroom was computed by `tools/add_headroom.py`, which a test confirms
reproduces the original sample's headroom column to machine precision, so the
holdout was scored by the same code as the sample it tests.

| Prediction | Outcome | Detail |
|---|---|---|
| P1 | **Held** | 0 Fast Track counterexamples among 39 feeders with at least 1.0% headroom; the worst counterexample had 0.442% |
| P2 | **Held, narrowly** | 0 per-section minimum-load counterexamples among 31 feeders with at least 1.5% headroom; the worst counterexample had **1.459%**, within 0.05 points of the cutoff |
| P3 | **Held** | 10 minimum-load counterexamples against 5 for Fast Track |

The counterexample rates also replicated: Fast Track permissive on 5 of 55
holdout feeders against 6 of 82 originally, the per-section minimum-load screen
on 10 of 55 against 16 of 82. Voltage-controlled banks again produced none.

**How to read P2.** It held as stated, and no threshold was adjusted. But a
counterexample within 0.05 points of the cutoff means 1.5% is a boundary these
two samples happen not to cross, not a line with demonstrated margin. FINDINGS
claim 7 says so.
