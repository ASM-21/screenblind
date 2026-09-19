# Contributing

Every finding in these repos is scoped to synthetic or bundled data. **The
single most valuable contribution is testing a claim on data I could not
reach.** Each item below has a finish line and a file to start in.

## Most valuable first

**1. Run `tariff-explorer` on a real filed tariff.** One command, needs a free
OpenEI API key. Every dollar figure in that repo is from synthetic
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

**2. Run `hc-sweep` against one real feeder model.** The whole repo is
synthetic. A single OpenDSS or CYME feeder with real impedances would tell us
whether the 8x median multiple survives contact with a utility model.
*Finish line:* one real feeder's hosting-capacity-to-allowance ratio.
*Start in:* `src/hcsweep/feeder.py`, replacing `build_feeder` with a model
loader. The rest of the pipeline takes any pandapower net.

**3. Attack the three uncorroborated numbers.** The literature search found no
independent confirmation for: the 22% median hosting-capacity loss from a
unidirectional regulator (`hc-sweep`), the r = -0.91 signal-correlation
predictor (`carbon-signal-atlas`), and the netting-period-over-export-price
ranking (`tariff-explorer`). Each is flagged in its `FINDINGS.md` as the claim
to attack first. *Finish line:* a contradicting measurement, or a confirming
one, in an issue.

## Scoped and unblocked

**4. Add EIA-930 or ENTSO-E interchange to `carbon-signal-atlas`.** The largest
caveat in that repo is that total generation is used as a load proxy and is
therefore net of interchange. Import-heavy regions have understated marginal
factors. *Finish line:* marginal factors recomputed on net load for NL and DE.
*Start in:* `src/gridsignal/ingest.py`.

**5. Add switched capacitor banks to `hc-sweep`.** Mid-line regulators are
modeled; cap banks are not, and they are the other common voltage-control
device. *Finish line:* a `capbank.py` alongside `regulator.py` and a paired
sweep. *Start in:* `src/hcsweep/regulator.py` as the template.

**6. Add tiered-energy interaction with netting to `tariff-explorer`.** Tiers
and ratchets are now priced (`src/tarifflab/tiers.py`) but are not yet wired
into the regime comparison. Under monthly netting, PV pulls a customer down out
of expensive top tiers, which is a real and under-reported component of solar
bill savings. *Finish line:* a regime sweep on a tiered residential tariff.

**7. Re-run `carbon-signal-atlas` under a constrained dispatch model.** Its
+28.2% figure for PJM differs from an earlier constrained-MILP result of
+10.5%; the difference is attributed to the dispatch model but has never been
tested by swapping the model. *Finish line:* both dispatchers, same signal,
same panel.

## Ground rules

Run `./verify_all.sh` before opening a PR: it builds a clean venv, installs all
three repos, and runs every test and claim guard. If you change a number quoted
in a README, `tools/check_claims.py` will fail until you update both. That is
deliberate.

Claims are organized as numbered arguments in each repo's `FINDINGS.md`, with
scope conditions and a falsification criterion. If you break one, say which
number.
