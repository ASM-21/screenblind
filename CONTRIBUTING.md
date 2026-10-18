# Contributing

Every finding in these studies is scoped to synthetic or bundled data. **The
single most valuable contribution is testing a claim on data I could not
reach.** Each item below has a finish line and a file to start in.

## Most valuable first

**1. Run `tariff-explorer` on a real filed tariff.** One command, needs a free
OpenEI API key. Every dollar figure in that study is from synthetic
URDB-format fixtures; nobody knows yet whether the $772/yr export-regime spread
holds on a real rate.
```bash
export OPENEI_API_KEY=...            # openei.org/services/api/signup/
cd tariff-explorer
python -m tarifflab.cli search-rates --utility "<your utility>"
python -m tarifflab.cli fetch-rate --label <urdb-label> --price-to-compare <PTC>
```
*Finish line:* post the regime table for one real tariff in an issue. *Start
in:* `src/tarifflab/urdb.py` (the client already exists and is untested against
the live API).

**2. Run `hc-sweep` against a real utility feeder model you may publish
results from.** Claim 10 ran on EPRI's six public test circuits; a model
beyond those, with real impedances, real capacitor-bank controls and its own
load shapes, would test claims 1, 6 and 8 where they matter. An OpenDSS model
drops straight in. *Finish line:* the claim 10 table's row for one more
feeder. *Start in:* `src/hcsweep/epri.py`: add a `CircuitDef` naming the
master file and the feeder's head element, and `tools/run_epri.py` does the
rest.

**2b. Count customer secondaries on EPRI's circuits.** The one published
study of a shared circuit (Dalal et al., on J1) counts secondary voltage and
finds the screen's margin far thinner than claim 10 does. *Finish line:* claim
10's distributed results with every service-transformer secondary checked
against 1.05 pu. *Start in:* `DSSFeeder._index_nodes` in
`src/hcsweep/dssfeeder.py`, which selects the watched nodes by voltage base.

**3. Attack the uncorroborated numbers.** The literature search found no
independent confirmation for: the 22% median hosting-capacity loss from a
unidirectional regulator (`hc-sweep`), the r = -0.91 signal-correlation
predictor (`carbon-signal-atlas`), and the netting-period-over-export-price
ranking (`tariff-explorer`). Each is flagged in its `FINDINGS.md` as the claim
to attack first. *Finish line:* a contradicting measurement, or a confirming
one, in an issue.

**4. Compare `hc-sweep`'s closed form with EPRI's.** Claim 8 derives an
end-sited hosting capacity from light-load headroom and resistance at the point
of interconnection. EPRI derived "shorthand equations" from similar inputs in
report 3002005791, which was not available to review here. *Finish line:* a
note saying whether the two agree, and where not. *Start in:*
`src/hcsweep/headroom.py`.

## Scoped and unblocked

**5. Add EIA-930 or ENTSO-E interchange to `carbon-signal-atlas`.** The largest
caveat in that study is that total generation is used as a load proxy and is
therefore net of interchange. Import-heavy regions have understated marginal
factors. *Finish line:* marginal factors recomputed on net load for NL and DE.
*Start in:* `src/gridsignal/ingest.py`.

**6. Several projects at once in `hc-sweep`.** Claim 8 sites one project at the
feeder end; real queues hold several at different points, and the 15% screen
counts their aggregate. *Finish line:* a sweep where two to four projects land
at random trunk positions, scored against the aggregate allowance. *Start in:*
`src/hcsweep/siting.py`, whose `der_buses` already takes an arbitrary bus list.

**7. Substation line-drop compensation in `hc-sweep`.** The substation is
modeled as a fixed setpoint. Line-drop compensation lowers it at light load,
which adds the headroom claims 6 and 8 turn on. *Finish line:* the claim 8
counterexample re-evaluated with a compensated setpoint. *Start in:*
`src/hcsweep/feeder.py`.

## Ground rules

Run `./verify_all.sh` before opening a PR: it builds a clean venv, installs all
three studies, and runs every test and claim guard. If you change a number quoted
in a README, `tools/check_claims.py` will fail until you update both. That is
deliberate.

Claims are organized as numbered arguments in each study's `FINDINGS.md`, with
scope conditions and a falsification criterion. If you break one, say which
number.
