# carbon-signal-atlas

Services like Electricity Maps, and many grid operators, publish an hourly
carbon intensity: the **average** emissions of everything generating that hour.
Software that shifts flexible load (a battery, EV charging, a batch job) often
schedules against it. But the emissions a shifted load actually causes are set
by the **marginal** generator, the one that ramps in response, and the two
signals can disagree badly.

**Does scheduling on the published average signal actually cut emissions? In
11 of 13 grid regions, it raises them.**

![Penalty from scheduling on the average signal, by grid region](figures/01_signal_penalty.png)

**This mechanism is published prior art**, so here is exactly what is and is
not new:

| Already established | What this repo adds |
|---|---|
| Average-signal load shifting can be counterproductive: Jiang et al. (arXiv:2504.07248, ACM e-Energy 2025); ACM e-Energy 2024 (DOI 10.1145/3632775.3661953) | An empirical measurement across 13 named grid regions on four continents (balancing authorities and bidding zones), and an adversarial re-run under four dispatch assumptions: the count holds (11 to 12 of 13), and no identified region survives as a counterexample |
| Average and marginal signals often fail to align (same sources) | **A predictor not found in the literature:** the damage tracks how the two hourly signals line up (r = -0.91), not how clean the grid is (r = -0.40), so a grid can be screened from two 24-hour profiles with no dispatch model |
| Marginal-emissions regressions need a renewable-generation control (WattTime 2022; Beltrami et al. 2020) | A worked demonstration of how large the bias gets without it |

The full record is in [LITERATURE.md](LITERATURE.md).

**A retraction, kept on purpose.** The first version of this analysis covered
only the seven US regions and reported that the inversion held everywhere.
Adding six more regions falsified that. The universal claim was an artifact of
which grids were sampled.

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
| Grid regions | 13: 7 NERC balancing authorities, 5 ENTSO-E bidding zones, 1 NEM region |
| Average signal raises marginal CO2 in | 11 of 13 |
| Robust counterexamples | None among identified regions. ES flips once charging must precede discharging; SE helps under every dispatcher, but SE's marginal fit is not identified (R2 0.29, below the 0.5 gate) |
| Damage vs grid clean share | r = -0.40 |
| Damage vs hourly average-marginal correlation | r = -0.91 |

The inversion is published prior art. The predictor in the last row is the part
the literature search did not find, and the claim most worth attacking.

## Read further

| File | What it is |
|---|---|
| [FINDINGS.md](FINDINGS.md) | Numbered claims, each depending only on those above, with scope conditions and what would falsify the argument |
| [LITERATURE.md](LITERATURE.md) | Prior art and the primary regulatory record, searched after the results existed, and what that search changed |
| [docs/METHODS.md](docs/METHODS.md) | The full method narrative: design decisions, robustness checks, and assumptions that were corrected along the way |

## Usage

```bash
PYTHONPATH=src python -m pytest tests -q       # full test suite
PYTHONPATH=src python tools/run_robustness.py   # dispatch re-run -> results/
PYTHONPATH=src python tools/make_figures.py
PYTHONPATH=src python tools/check_claims.py
```

```python
from gridsignal.report import headline, summarize
tables = headline()
print(tables["penalty"])
print(summarize(tables))
```

## Open blocker

**One caveat is load-bearing and cannot be fixed here.** CarbonCast ships
generation by fuel but no demand column, so total generation is used as a load
proxy and is therefore net of interchange. Import-heavy grids (NL, DE) will
have understated marginal emission factors as a result.

Fixing it needs EIA-930 (US) and ENTSO-E (Europe) interchange data. Both are
unreachable from the sandbox this was built in, returning HTTP 403 at the
egress proxy as of the last check. The same applies to the price
co-optimization the analysis was originally scoped to include, which needs
nodal LMPs; a search for a mirrored public LMP dataset found scrapers but no
data. Nothing else is blocked, and the 13-grid result stands on its own.

## Layout

```
src/gridsignal/
  ingest.py     CarbonCast per-region hourly generation + carbon intensity
  marginal.py   MEF regression with renewable-ramp control; hourly profiles
  dispatch.py   flexible-load dispatch against a signal, scored on a yardstick
  breakeven.py  closed-form criterion for whether dispatch pays at all
  report.py     cross-region tables, gated on regression fit quality
  robustness.py the headline re-run under three alternative dispatchers
tools/          run_robustness.py, make_figures.py, check_claims.py
results/        robustness_table.csv, robustness_per_region.csv
docs/           METHODS.md: full method narrative
tests/          test suite; counts in ../MANIFEST.md
figures/        every figure is regenerated by tools/, checked against the code in CI
data/           13 region files from CarbonCast (Apache-2.0)
```
