# Findings

Numbered so each claim depends only on those above it.

## Scope conditions (apply to all claims)

**The tariffs are synthetic in their numbers and real in their format.** They
are URDB-shaped records processed by the same parser a live OpenEI pull uses,
with values in the range of eastern-PA bundled residential and small-commercial
tariffs, but they are **not any specific utility's filed rates**. Dollar figures
illustrate mechanisms; they are not empirical observations of real customers.

8760 hourly profiles for one weather year. PV shape is physical (solar
geometry, Haurwitz clear-sky, Erbs split, isotropic transposition, cell-temp
derate) with annual energy calibrated to a stated 1,250 kWh/kW-yr PVWatts
benchmark. Loads are synthetic but temperature-responsive, so cooling/PV
coincidence is preserved. Single meter, no ratchet unless declared, tiers
priced from the first tier up.

## What would falsify the argument

Running the engine on real filed tariffs and finding the export-regime spread
is small relative to the array's contribution. That is the single highest-value
contribution anyone can make and needs only an OpenEI API key.

---

**Claim 1. The export compensation rule dominates the hardware.** Same
customer, same 8 kW array, same 100% offset: annual bill ranges from $192
(annual true-up at retail) to $964 (interval net billing at $0.045), a $772/yr
spread. *Reproduce:* `python -m tarifflab.cli regimes`.

**Claim 2. Matching annual net metering requires an export price near retail.**
Break-even is $0.165/kWh against a $0.175 blended retail rate, 94% of retail,
versus a ~$0.045 avoided cost. *Rests on:* claim 1. *Reproduce:* `cli
breakeven`. *Caveat:* almost certainly tariff-dependent; not a national number.

![Break-even export price needed to match annual net metering, near retail at full offset](figures/02_breakeven_export_rate.png)

**Claim 3. The netting period is a larger lever than the export price, for
any export price a regulator has actually set, until the array outgrows
consumption.** *Rescoped in place: this was previously an unmeasured assertion,
flagged as the least-corroborated claim in the repo. It is now computed, and it
fails in one tested case.*

The two levers are isolated so both start from the same bill (hourly netting,
export at the $0.045 avoided-cost floor) and only one moves. The export price
ceilings are taken from the regulatory record, not invented: California's Net
Billing Tariff (about $0.08/kWh, CPUC D.22-12-056) and Nevada's NMR-2025 (75% of
retail).

- Against the **California** level, lengthening netting saves **2.2x to 3.7x**
  more than raising the export price, in all 10 cases (5 array sizes, flat and
  TOU rates).
- Against the **Nevada** level, netting wins in **9 of 10**. It **loses** for
  an array sized at 125% of consumption on the flat rate (ratio 0.976).

*Why, in closed form.* While the annual credit bank clears, annual netting
values every exported kWh at retail, so the ratio of the two levers reduces to
(retail - floor) / (price - floor), with no simulation needed. On the flat rate
that is exactly 3.714 against California and 1.507 against Nevada. Once the
array outgrows consumption, the year-end surplus is paid only the floor, the
netting lever saturates, and the price lever keeps growing with exports. That
is where the ranking can flip.

*Rests on:* claims 1-2. *Reproduce:* `tarifflab.levers.lever_table()`.
*Falsified by:* any filed tariff where a realistic export price beats a
lengthened netting window for an array at or below full offset. *Prior art:*
SEIA and state PUC records treat both as levers; none found ranks them.

![Netting window versus export price, isolated; netting wins until the array outgrows consumption](figures/06_levers.png)

**Claim 4. Solar erases a commercial energy charge and barely touches the
demand charge.** At 100% offset, energy falls 95.6% and billed demand 6.4%,
because all 12 monthly billed peaks occur in hours when the array delivers
under 2% of nameplate. *Rests on:* independent of claims 1-3.
*Status:* **this replicates** Darghouth et al., *Energy Policy* 146:111766
(2020), who report a 7% median. Offered as confirmation, not discovery.

![Solar removes the energy charge and barely touches the demand charge](figures/03_energy_vs_demand_cut.png)

![On the peak-import day the billed peak lands when the array produces almost nothing](figures/05_peak_day_shapes.png)

**Claim 5. A small battery does what a large array cannot.** Adding a 10 kW
battery to the 96 kW array takes the demand-charge cut to **44.3%**. The
battery's own contribution is **5.9 times** the array's, and battery plus array
cut 6.9 times what the array does alone. *Rescoped in place: this claim
previously said the battery cuts "seven times" more than the array; that
compared battery plus array against the array alone, not the battery
against the array.* *Rests on:*
claim 4. *Prior art:* the Darghouth companion study reports 42% median for
solar-plus-storage versus 7% for PV alone; consistent in direction.

![A small battery cuts the demand charge that the array cannot reach](figures/04_storage_demand_cut.png)


**Claim 6. Under an inclining-block tariff the compensation regime decides
whether solar's tier premium survives at scale.** Against a flat rate set to
collect the same energy revenue from the same customer without solar, so the
two tariffs differ only in shape:

- **The first kWh of solar is worth the top-block rate under every regime:**
  **$0.244 per kWh** at a 10% array, against $0.166 under the flat equivalent,
  a premium of **47%**. Solar removes billed energy from the top of the block
  stack first.
- **Under annual netting the premium peaks and then vanishes.** It reaches
  about **$130/yr** at 40% offset and falls to **+1.4%** at full offset,
  because once billed energy drops below the 600 kWh block threshold, further
  solar offsets only cheaper baseline-block kWh.
- **Under interval net billing it never vanishes.** It plateaus near
  **$165/yr**, still **+17.6%** at full offset. Only imports fill the blocks
  there; **3 winter months** keep importing above the threshold however large
  the array, while extra generation exports at the same avoided-cost price
  under both tariffs.

*Rests on:* claim 1's regime definitions; a synthetic two-block tariff
(fixtures/rate_res_tiered.json), not a filed one. *Reproduce:*
`tarifflab.tierdescent.premium_table()`. *Prior art:* the mechanism is
established. Darghouth, Barbose & Wiser, *Energy Policy* 39(9):5243 (2011),
attribute most of a more-than-fourfold spread in per-kWh bill savings to
inclining blocks, and Borenstein, *JAERE* 4(S1):S85 (2017), finds tiered rates
greatly raise solar's private value for heavy consumers. Isolating the tier
premium against a revenue-neutral flat rate, and its persistence under net
billing but not netting, was not found in two targeted searches.
*Falsified by:* a filed inclining-block tariff where the premium under net
billing collapses toward zero at full offset, which would mean the winter
import months that sustain it here are an artifact of the synthetic load.
*Scope:* single-period tariffs only. Tiers combined with time-of-use need
monthly thresholds shared across periods; the engine keeps those at first-tier
pricing and flags them unsupported rather than approximating.

![Tier premium against a revenue-neutral flat rate, by compensation regime](figures/07_tier_descent.png)

---

## Provenance

`tools/check_claims.py` recomputes all 15 quoted figures from the engine and
fails the build on drift, on deletion of the synthetic-fixture caveat or the
prior-art framing, and on novelty language.
