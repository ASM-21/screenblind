# tariff-explorer

**How much of rooftop solar's bill savings comes from the panels, and how much
from the tariff's export compensation rule?**

A bill engine over 8760-hour load and PV profiles, with four export
compensation regimes and a parser for real OpenEI URDB tariff records.

**Sharpest result:** the same customer with the same 8 kW array sees an annual
bill between **\$192 and \$964** depending only on the compensation rule, a
\$772/yr spread on identical hardware. Matching annual net metering through a
net-billing export price would take **94% of retail**, against a ~4.5c/kWh
avoided cost. Separately, solar cuts a commercial customer's energy charge by
96% and its demand charge by **6%**, because all twelve billed peaks land in
hours when the array delivers under 2% of nameplate. That second result
**replicates** Darghouth et al., *Energy Policy* 146:111766 (2020), who report a
7% median across real commercial tariffs; it is offered as independent
confirmation, not as a new finding. See [LITERATURE.md](LITERATURE.md).

```bash
pip install -e . && pip install pytest
python -m pytest -q                                   # 48 tests
PYTHONPATH=src python -m tarifflab.cli regimes        # the headline table
python tools/check_claims.py                          # verifies every number here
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

## Layout

```
src/tarifflab/
  profiles.py    8760 load + PV synthesis (real solar geometry, calibrated yield)
  rates.py       RateSchedule schema + OpenEI URDB JSON parser
  tiers.py       tiered energy blocks and demand ratchets
  levers.py      netting period vs export price, isolated
  billing.py     annual bill engine, four export compensation regimes
  storage.py     behind-the-meter battery dispatch
  scenarios.py   sweeps: regimes, break-even export price, decomposition
  urdb.py        live OpenEI API client (the production ingest path)
  cli.py         Typer CLI
tools/           make_fixtures.py, make_figures.py, check_claims.py
tests/           48 tests
figures/         5 figures
```

## Findings

**1. The export compensation rule dominates array sizing.** Same customer,
same 8 kW array, same 100% energy offset, four compensation regimes:

| Regime | Annual bill | Savings |
|---|---|---|
| Net billing @ $0.045/kWh export | $964 | 50.3% |
| Monthly netting, credits expire | $438 | 77.4% |
| Annual true-up @ price to compare | $249 | 87.2% |
| Annual true-up @ full retail | $192 | 90.1% |

A **$772/yr spread** on identical hardware. Nothing about the customer, the
site, or the equipment changed; only the tariff language did. Above ~100%
offset the annual-true-up regimes drive the bill negative, so the sizing
incentive under PA-style Chapter 75 netting keeps pushing past the point where
the customer's own consumption justifies it.

**2. Matching annual net metering requires an export price near full retail.**
The break-even export rate under interval net billing (the price that leaves
the customer exactly as well off as annual true-up) is $0.165/kWh at 100%
offset against a $0.175/kWh blended retail rate: **94% of retail**, versus a
~$0.045/kWh avoided energy cost. There is roughly a 3.7x gap between what
netting is worth to the customer and what the exported energy is plausibly
worth to the system. That gap is the entire net-metering policy debate,
expressed as one number the engine will recompute for any tariff you load.

The gap narrows as arrays get larger (74% of retail at 125% offset), because
more of the surplus falls outside what the bank can absorb.

**3. Solar erases the energy charge and does not touch the demand charge.**
For the small-commercial demand-metered customer at 100% offset:

| | Reduction |
|---|---|
| Energy charge | 95.6% |
| Demand charge | **6.4%** |
| Total bill | 75.8% |

Pushing the array to 150% of consumption still only moves demand by 7.1%. The
reason is in figure 5: **all 12 monthly billed peaks fall in hours where the
96 kW array is producing under 2% of nameplate** (mostly 18:00). A demand
charge is a physical measurement at the meter, and PV cannot reach the hour it
is measured in.

This independently reproduces track 3's finding by a different route. Track 3
found solar offsetting 83.3% of annual energy but only 4.9% of peak, with the
net peak landing at 20:00. Different rate fixtures, different load synthesis,
same mechanism.

**4. A small battery does what a large array cannot.** Adding storage to the
same 96 kW array:

| Battery | Demand charges | Cut |
|---|---|---|
| none | $3,605 | 6.4% |
| 10 kW / 40 kWh | $2,145 | 44.3% |
| 20 kW / 80 kWh | $1,077 | 72.0% |
| 50 kW / 200 kWh | $519 | 86.5% |

A 10 kW battery, roughly a tenth of the array's nameplate, cuts seven times
more demand charge than the entire 96 kW array does. For a demand-metered
customer the marginal dollar goes into storage, not more panels.

**5. Utility revenue view.** For that commercial customer, revenue falls
56% (net billing) to 77% (annual true-up at retail) while delivered kWh is
identical across all four regimes, since compensation rules cannot change
physical flows. Revenue per delivered kWh drops from $0.146 to $0.076.

**This is a revenue view, not a cost shift.** Calling it a cost shift requires
an embedded cost-of-service study allocating fixed network costs across
customer classes, and that is not in public data. The A5 brief flags this as
the blocker and it is real. What the engine bounds honestly is the revenue
side; the allocation side is out of scope.

## Two design decisions that drive the results

Both are pinned by regression tests, because both are easy to get wrong in a
way that silently flatters solar economics.

**Demand charges are computed on interval net import, never on netted energy.**
Netting is an accounting rule applied to kWh over a billing period; billed
demand is a physical maximum measured at the meter. Applying monthly netting
to demand collapses billed demand toward zero for any customer with meaningful
PV. That single error would turn finding 3 from "6.4%" into something near
"95%" and invert the storage conclusion.
Pinned by `test_demand_billed_on_interval_import` and `test_demand_unchanged_by_regime`.

**Surplus is banked in kWh per TOU period, not as a pooled dollar balance.**
A kWh exported on-peak offsets an on-peak kWh later. Pooling the bank in
dollars lets on-peak exports subsidize off-peak consumption and overstates TOU
export value. Pinned by `test_bank_is_per_tou_period`, built as a minimal
two-period case where a pooled bank would zero the bill and a per-period bank
correctly leaves off-peak energy owed.

A third, smaller one found during testing: a `min_monthly` default of 0.0 was
silently flooring every monthly bill at zero, which made the net-billing bill
nonlinear in the export price and quietly confiscated credits in high-export
months. The minimum now applies only when the tariff states one. This is why
`breakeven_export_rate` can be solved in closed form instead of searched.

## Data

**Fixtures are synthetic in their numbers and real in their format.** The
three tariffs in `fixtures/` are URDB-shaped records that go through
`rates.parse_urdb`, the same function a live API pull uses. Values sit in the
range of eastern-PA bundled residential and small-commercial tariffs circa
2025 but are not any specific utility's filed rates.

The PV profile shape is physical: solar declination and equation of time,
Haurwitz clear-sky GHI, Erbs beam/diffuse split, isotropic transposition onto
a fixed tilt, cell-temperature derate. Annual energy is then rescaled to a
stated 1,250 kWh/kW-yr specific yield so it is anchored to a PVWatts benchmark
a reader can check rather than being an artifact of the synthetic cloud model.
Load profiles are synthetic but temperature-responsive, so cooling-driven
coincidence between load and PV is preserved.

**Live ingest**, blocked in this sandbox (no egress to api.openei.org), works
unchanged with a key:

```bash
export OPENEI_API_KEY=...          # https://openei.org/services/api/signup/
tarifflab search-rates --utility "<your utility>"
tarifflab fetch-rate --label <urdb-label> --price-to-compare 0.095
```

Anything the parser cannot price lands on `RateSchedule.unsupported` rather
than being dropped, so a bill computed from a partially-understood tariff
announces itself. Currently unmodeled: multi-tier energy and demand blocks
(only tier 1 is priced), demand ratchets, coincident-peak demand.

## What is synthetic and what that means

The four regime *rankings* and the *mechanisms* (demand charges survive PV,
storage beats panels for demand-metered customers, break-even export sits near
retail) are structural and will hold on real tariffs. The specific dollar
figures are fixture-dependent and should not be quoted as PA results. Load
real URDB records and a measured 8760 to get numbers worth citing.

`price_to_compare` is not a URDB field. It is supplied separately and carried
explicitly on the schedule so the Chapter 75 true-up is never inferred from
the bundled rate. The default (50% of blended retail) is a stated placeholder,
not a derived value.

## Usage

```bash
PYTHONPATH=src python -m tarifflab.cli regimes --sector residential
PYTHONPATH=src python -m tarifflab.cli breakeven --offset 1.0
PYTHONPATH=src python -m tarifflab.cli decompose --sector commercial
PYTHONPATH=src python -m tarifflab.cli storage --offset 1.0
PYTHONPATH=src python -m tarifflab.cli revenue --sector commercial

PYTHONPATH=src python -m pytest tests -q     # 48 passed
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

## Next

- Merge into `grid-lab/tarifflab/` alongside track 3; promote the load shapes
  into `shared/loadshapes.py` so this and track 3 cannot drift, the same way
  tracks 3 and 6 were pinned.
- Real residential and general-service tariffs from URDB, with a filed price to
  compare, to replace the fixtures.
- Multi-tier energy blocks and demand ratchets in the parser.
- EIA-861 DER adoption model from the A5 brief (still unbuilt).
