# Literature and regulatory record

Searched **after** the results existed. One of the two headline results turns
out to replicate a specific published median almost exactly.

## What the search changed

**The commercial demand-charge result is a replication.** Darghouth, Barbose,
Zuboy, Gagnon, Mills & Bird, "Demand charge savings from solar PV and energy
storage," *Energy Policy* 146:111766 (2020), also NREL/LBNL report 77798, found
for commercial customers under a basic non-coincident demand charge that "the
median reduction in billing demand is still only 7%, and the reduction is less
than 15% in about 90% of all cases." This repo measured **6%**. That sits inside
their distribution. The README now cites them and presents the result as a
replication, with the mechanism (PV output near zero at the billed peak hour)
as the added detail. Superseded wording is in git history.

Darghouth et al. also state the residential version: "the median reduction in
billing demand is only 3%... because most residential customers have late
afternoon or evening peak loads, when PV generates little or no electricity."
That is the same mechanism this repo reports for all 12 monthly peaks.

**The export-regime spread is established, and the regulatory record is
richer than the repo's framing.** The $192 to $964 spread on identical hardware
illustrates a known result. California's move from retail net metering to net
billing is the reference case: **CPUC Decision D.22-12-056 (15 Dec. 2022,
effective 15 Apr. 2023)**, with exports credited at Avoided Cost Calculator
values across 576 month/hour/day-type combinations, modified by Resolution
E-5301. Reported effect: average export rates fell about 75%, from roughly
$0.30/kWh to $0.08/kWh. Nevada's NMR-2025 moved to 15-minute netting with
excess at 75% of retail. The repo's break-even framing is now placed against
that record rather than presented free-standing.

**Pennsylvania specifics were corrected and sharpened.** PA net metering is
52 Pa. Code Chapter 75, implementing the AEPS Act of 2004 (73 P.S. 1648.1 to
1648.8) as amended by Act 35 of 2007, with 66 Pa. C.S. 2808. Monthly excess
rolls forward as kWh credit at full retail; the net-metering year ends **31 May**
and residual surplus is cashed out at the **price to compare**, the default
generation and transmission component. The repo's synthetic PTC is now labelled
as a stand-in and compared against a real published value (West Penn Power
residential, 12.076 cents/kWh effective 1 June 2026) so a reader can see how
far the fixture sits from a filed rate.

## What is already established

- **Cost shift and the value-of-solar gap.** Barbose (LBNL), *Putting the
  Potential Rate Impacts of Distributed Solar Into Context* (2017,
  LBNL-1007060): distributed solar "likely entails no more than a 0.03 cent/kWh
  long-run increase" in U.S. retail prices, and effects "will likely remain
  negligible for the foreseeable future" for most states. NARUC's 2016 DER Rate
  Design and Compensation Manual; DOE (2018) review of net-metering
  cost-benefit studies.
- **Solar plus storage for demand charges.** The Darghouth companion study
  reports a median 42% demand-charge reduction for solar-plus-storage versus 7%
  for standalone PV. This repo's storage sweep is consistent in direction.
- **Netting period as a lever.** Recognized qualitatively by SEIA (measurement
  period and rollover/cash-out as core variables) and demonstrated by regulators
  (Nevada's shift to 15-minute netting; New Hampshire's monthly true-up reported
  to cut residential solar value 10-15% versus annual).

## What this repo adds, stated conservatively

- A **controlled bill-engine demonstration** where only the compensation rule
  varies, holding customer, array and tariff fixed. The literature establishes
  the effect; this isolates it cleanly.
- The **netting-period-versus-export-price ranking**, now measured rather than
  asserted (`levers.py`). The literature treats both as levers but none found
  ranks them. Netting dominates the California export level in every case and
  the Nevada level in 9 of 10, with a closed-form explanation and one stated
  failure. This was the least-corroborated claim before the measurement; it is
  now the best-characterized one.
- The demand-charge result is a **replication of Darghouth et al.**, offered as
  independent confirmation rather than as a finding.

## Primary regulatory record

| Instrument | Relevance |
|---|---|
| **52 Pa. Code Chapter 75**; AEPS Act 2004; Act 35 of 2007; 66 Pa. C.S. 2808 | PA net metering; annual true-up at price to compare, year ending 31 May |
| **CPUC D.22-12-056** (2022); Resolution E-5301 (2023) | California Net Billing Tariff; ACC export rates |
| Nevada NMR-2025 | 15-minute netting; excess at 75% of retail |
| NREL/OpenEI URDB | The tariff record format this engine parses |

## What the search did not settle

- No peer-reviewed source explicitly **ranks** netting period above export price.
  The ranking is now measured here, but only on synthetic tariffs; it is the
  claim a real filed tariff would test most directly.
- Whether ~94% of retail is a general break-even export price or an artifact of
  these synthetic tariffs. It is almost certainly tariff-dependent.
- The "under 2% of nameplate at all 12 billed peaks" statistic is consistent
  with Darghouth et al. but not independently reported at that granularity.

Corrections welcome.


## Tier descent (added after FINDINGS claim 6 was measured)

Searched after the result existed, as for everything else here. **The
mechanism is established, so claim 6 is framed as a replication with one
interaction not found in the search.**

- **Darghouth, Barbose & Wiser, "The impact of rate design and net metering on
  the bill savings from distributed PV for residential customers in
  California," *Energy Policy* 39(9):5243-5253 (2011).** Across roughly 200
  customers, per-kWh bill savings varied by more than a factor of four, largely
  because of inclining-block rates. They also compared net metering with
  alternatives crediting hourly or monthly excess at a market price, finding
  net metering only modestly more valuable than those alternatives.
- **Borenstein, "Private Net Benefits of Residential Solar PV: The Role of
  Electricity Tariffs, Tax Incentives, and Rebates," *JAERE* 4(S1):S85-S122
  (2017), DOI 10.1086/691978.** Steeply tiered tariffs greatly raised solar's
  private value for heavy consumers and help explain why California adoption
  was dominated by the highest-usage households.
- **Borenstein & Bushnell, NBER w24756.** About 58% of US residential customers
  face a marginal price that varies with consumption, so the mechanism is not a
  California curiosity.

**What the search changed.** The first-kWh result (solar earns the top-block
rate) was going to be presented as a finding; it is now a replication.
**What it did not settle.** Neither source isolates the tier premium against a
revenue-neutral flat rate, and neither reports the premium persisting under
interval net billing while vanishing under netting. Darghouth et al. compare
regimes *under* tiered rates, which is adjacent but a different quantity. Two
targeted searches is not an exhaustive review, so this is stated as not found,
not as new.
