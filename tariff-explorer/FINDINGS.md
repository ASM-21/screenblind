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

**Claim 5. A small battery does what a large array cannot.** A 10 kW battery
cuts seven times more demand charge than the entire 96 kW array. *Rests on:*
claim 4. *Prior art:* the Darghouth companion study reports 42% median for
solar-plus-storage versus 7% for PV alone; consistent in direction.

![A small battery cuts the demand charge that the array cannot reach](figures/04_storage_demand_cut.png)

---

## Provenance

`tools/check_claims.py` recomputes all 15 quoted figures from the engine and
fails the build on drift, on deletion of the synthetic-fixture caveat or the
prior-art framing, and on novelty language.
