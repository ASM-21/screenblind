# tariff-explorer

When a home or business with solar sends power back to the grid, the tariff
decides what that exported energy is worth: full retail credit banked for a
year, credit that expires every month, or a lower "avoided cost" price paid
hour by hour.

**How much of rooftop solar's bill savings comes from the panels, and how much
from that rule? Mostly the rule.** The same customer with the same 8 kW array
pays between **\$192 and \$964** a year depending only on the compensation
regime, a **\$772/yr** spread on identical hardware. Matching annual net
metering through the export price alone would take **94% of retail**, against a
~4.5c/kWh avoided cost.

![Annual bill under four compensation regimes, same customer and array](figures/01_regime_bill_curves.png)

| Already established | What this repo adds |
|---|---|
| The export regime dominates solar value; California cut export rates ~75% (CPUC D.22-12-056) | A controlled isolation where only the rule changes, holding customer, array and tariff fixed |
| PV barely reduces commercial demand charges: Darghouth et al., *Energy Policy* 146:111766 (2020), 7% median | This **replicates** it (6% here) and shows why: all 12 billed peaks land when the array makes under 2% of nameplate |
| Netting period and export price are both levers (SEIA; state PUC records) | **A ranking, with a closed form.** Lengthening the netting period beats raising the export price in every case tested against California's export level and in **9 of 10** against Nevada's. It loses only once the array outgrows consumption |
| Inclining-block rates raise solar's value for heavy users (Darghouth et al. 2011; Borenstein 2017) | This **replicates** the mechanism (the first solar kWh is worth $0.244/kWh, the top-block rate, vs $0.166/kWh flat) and isolates when it lasts: against a revenue-neutral flat rate, net billing keeps the tier premium at full offset while netting erases it |

The full record is in [LITERATURE.md](LITERATURE.md). The tariffs are
synthetic in their numbers but real in their format, so the mechanisms
transfer and the dollar figures do not; see the open blocker below.

```bash
pip install -c ../constraints.txt -e . && pip install pytest
python -m pytest -q                                   # full test suite
PYTHONPATH=src python -m tarifflab.cli regimes        # the headline table
python tools/check_claims.py                          # recomputes every number here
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
| Same customer, same 8 kW array | $192 to $964 a year, depending only on the export rule |
| Netting period vs export price | netting wins against California-level export prices in every case; loses for an oversized array against Nevada's |
| Commercial demand charge cut by solar | 6.4%, replicating Darghouth et al. (7% median) |

The tariffs are synthetic in their numbers and real in their format. They are
not any specific utility's filed rates, so the mechanisms transfer and the
dollar figures do not.

## Read further

| File | What it is |
|---|---|
| [FINDINGS.md](FINDINGS.md) | Numbered claims, each depending only on those above, with scope conditions and what would falsify the argument |
| [LITERATURE.md](LITERATURE.md) | Prior art and the primary regulatory record, searched after the results existed, and what that search changed |
| [docs/METHODS.md](docs/METHODS.md) | The full method narrative: design decisions, robustness checks, and assumptions that were corrected along the way |

## Usage

```bash
PYTHONPATH=src python -m tarifflab.cli regimes --sector residential
PYTHONPATH=src python -m tarifflab.cli breakeven --offset 1.0
PYTHONPATH=src python -m tarifflab.cli decompose --sector commercial
PYTHONPATH=src python -m tarifflab.cli storage --offset 1.0
PYTHONPATH=src python -m tarifflab.cli revenue --sector commercial

PYTHONPATH=src python -m pytest tests -q     # full test suite
python tools/make_figures.py
```

## Open blocker

**The tariffs are synthetic in their numbers, real in their format.** Fixtures
are URDB-shaped records that run through the same parser a live API pull uses,
so the mechanisms transfer, but the dollar figures should not be quoted as
Pennsylvania results.

Replacing them needs the OpenEI URDB API, which is unreachable from the sandbox
this was built in (HTTP 403 at the egress proxy as of the last check). With a
free API key and network access it is a two-command swap:

```bash
export OPENEI_API_KEY=...
PYTHONPATH=src python -m tarifflab.cli fetch-rate --label <urdb-label>
```

Everything else the analysis needs is already implemented, including tiered
energy blocks and demand ratchets.

## Layout

```
src/tarifflab/
  profiles.py    8760 load + PV synthesis (real solar geometry, calibrated yield)
  rates.py       RateSchedule schema + OpenEI URDB JSON parser
  tiers.py       tiered energy blocks and demand ratchets
  tierdescent.py tier premium against a revenue-neutral flat rate
  levers.py      netting period vs export price, isolated
  billing.py     annual bill engine, four export compensation regimes
  storage.py     behind-the-meter battery dispatch
  scenarios.py   sweeps: regimes, break-even export price, decomposition
  urdb.py        live OpenEI API client (the production ingest path)
  cli.py         Typer CLI
tools/           make_fixtures.py, make_figures.py, check_claims.py
docs/           METHODS.md: full method narrative
tests/           test suite; counts in ../MANIFEST.md
figures/         every figure is regenerated by tools/, checked against the code in CI
```
