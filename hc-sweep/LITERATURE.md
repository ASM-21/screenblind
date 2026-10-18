# Literature and regulatory record

Searched **after** the results existed, to find out whether the finding was
already known rather than to find a frame for it. It cost this repo its
framing, which is the outcome to expect.

## What the search changed

**The headline is a re-demonstration, not a discovery.** That the 15% screen is
conservative has been documented for over a decade. The repo's abstract and
README were rewritten to lead with the prior art and to claim only the
measurement. Superseded wording is in git history.

Three specific corrections were made in place:

1. **Naming collision resolved.** "Fast Track" is now ambiguous. In 2025-2026
   FERC opened a large-load interconnection initiative and on 18 June 2026
   issued show-cause orders under FPA section 206 to all six RTOs/ISOs, defining
   large load as peak demand above 50 MW interconnecting above 69 kV. Those
   expedited tracks are **transmission-level** and unrelated to this work. Every
   statement of scope now pins to the **SGIP Fast Track screen, section
   2.2.1.2**.
2. **Jurisdiction corrected.** The FERC SGIP governs FERC-jurisdictional
   interconnections. Most 12.47 kV distribution interconnections are governed by
   state adaptations of the same screen, not by FERC directly. The screen is now
   described as the near-universal design rather than as federally binding at
   distribution voltage.
3. **The screen's derivation is documented and was added to the README**, since
   it explains the conservatism the repo measures rather than leaving it
   mysterious.

## What is already established

**Origin of the 15% screen.** It originates in California Rule 21 (CPUC
rulemaking from 1999) and was adopted into the FERC SGIP by Order No. 2006
(Docket RM02-12-000, 2005). The derivation is a chain of rules of thumb:
minimum load on a radial circuit is typically ~30% of annual peak; backfeed and
islanding concern begins near 50% of minimum load; 50% x 30% = 15% of peak.
That derivation is stated explicitly in PG&E engineering document DIH #094680
and corroborated in NREL/Sandia NREL/TP-5500-54103. The canonical treatment is
Fox, Stanfield, Varnado, Culley, Sheehan & Coddington, *Updating Small
Generator Interconnection Procedures for New Market Conditions*,
NREL/TP-5500-56790 (Dec. 2012), pp. 22-24.

**That the screen is conservative.** EPRI's high-penetration work (DOE High
Penetration PV Forum, 2013) stated the "15% rule-of-thumb is not very accurate
in determining whether an issue may arise" and showed a 12.47 kV feeder hosting
PV to 70% of peak load, roughly 4.7x the allowance, while a similar feeder
hosted only ~4%. Broderick, Reno et al. (Sandia/EPRI), *Alternatives to the 15%
Rule: Modeling and Hosting Capacity Analysis of 16 Feeders* (OSTI 1432924),
documents the same feeder by feeder, **with an exception this file originally
omitted**: under that study's broader violation criteria, every feeder that
fell below the screen had a line regulator. See "Siting, regulators and the
full screen set" below. California replaced the screen operationally with Integration
Capacity Analysis, adopted into Rule 21 by CPUC Resolution E-5172 under the
Distribution Resources Plan proceeding R.14-08-013.

**That voltage binds before thermal.** Reno et al. (Sandia): hosting capacity is
"overwhelmingly limited by overvoltage conditions." Peppanen et al. (2018) and
the 2023 hosting-capacity review (arXiv:2301.04765) agree, as do LV/MV studies
finding overvoltage limits hosting capacity more often than overload.

**That regulators without reverse-power handling hurt.** Reverse-power
tap-changer runaway is documented (arXiv:2310.09074, arXiv:2310.09054): a
regulator under reverse flow attempts to regulate the source side, fails, and
can drive a 10% downstream overvoltage. Modern controls include forward/reverse
detection for this reason.

## What this repo adds, stated conservatively

A population-scale measurement of an effect already known to exist:

- The **distribution** of the hosting-capacity-to-allowance multiple across 360
  controlled synthetic feeders (median ~8x, floor 1.4x, no counterexample with
  generation spread along the trunk), where published work reports
  single-feeder or small-sample multiples.
- The **~91% / ~9% voltage/thermal binding split** for 12.47 kV radial feeders.
  The literature says voltage usually dominates without giving a fraction.
- The **median 22% hosting-capacity loss** from a locked-tap versus
  bidirectional regulator. The mechanism is documented; this central value is
  not, and it is the most vulnerable number here.

None of the mechanisms are new. The contribution is the measurement and the
adversarial search that failed to break it.

## Primary regulatory record

| Instrument | Relevance |
|---|---|
| California Rule 21 (CPUC, ~1999-2000) | Origin of the 15% screen |
| CPUC Resolution E-5172; proceeding R.14-08-013 | ICA replaces the screen operationally |
| **FERC Order No. 2006**, Docket RM02-12-000 (2005), plus 2006-A, 2006-B | Pro forma SGIP; Fast Track 15% screen, section 2.2.1.2 |
| **FERC Order No. 792**, Docket RM13-2-000 (2013), 145 FERC 61,159 | Supplemental review; 100%-of-minimum-load screen, section 2.4.4.1 |
| FERC Order No. 2023, Docket RM22-14-000 (2023) | Broader interconnection reform |
| SGIP section 2.1 eligibility table (from Order No. 792) | 2 MW anywhere, 3 MW within 2.5 circuit miles on a mainline, at 5-15 kV (claim 8) |
| SGIP screen 2.2.1.4 | 10% of maximum fault current at the point of interconnection (claim 8) |
| IEEE 1547-2018 | DER interconnection; volt-var characteristic |
| NY Joint Utilities, *Hosting Capacity User Reference Materials*, Stage 3.0 (draft, 26 Feb 2020) | DRIVE criteria: 1.05 pu, 3% primary deviation, 50% of regulator bandwidth, 67% of minimum load |
| FERC large-load show-cause orders, 18 June 2026 | **Not this.** Distinguished deliberately |

## What the search did not settle

- No published source reports the median hosting-capacity loss from a
  unidirectional regulator. The 22% figure is uncorroborated and is the first
  number a reviewer should attack.
- The 91%/9% split is population-dependent and has no independent published
  fraction to check against.
- "Volt-var never produces a counterexample" is stronger than the literature
  supports. It holds across this feeder population; it is not a proof.

Corrections welcome on any of the three.


## Capacitor banks (added after FINDINGS claim 6 was measured)

Searched after the result existed. **The mechanism is established practice;
the link to the 15% screen was not found.**

- **EPRI, *Distribution Feeder Hosting Capacity: What Matters When Planning
  for DER?* (product 3002004777).** Lists switched capacitor banks among the
  feeder characteristics that shape hosting capacity, and warns that simple
  rules of thumb can over- or under-estimate it.
- **Qamar et al., "Hosting capacity in distribution grids: a review,"
  *Energy Science & Engineering* (2023).** Notes that switching a capacitor bank
  in while generation is operating can push voltages past limits, and that
  overvoltage is the most common hosting-capacity limit.
- **Utility engineering guidance** (for example EEPower's distribution
  transformer and voltage regulation series) states the exact failure mode:
  fixed capacitors that support evening voltage can cause overvoltage on
  sunny, low-load afternoons, with conversion to switched banks as the
  standard mitigation.

**What the search changed.** That a fixed bank cuts hosting capacity was going
to be presented as a result; it is now a re-demonstration. Claim 6 leads with
the screen consequence instead.

**What it did not settle.** No source found connects fixed banks to the
15%-of-peak screen becoming *permissive*, or identifies light-load voltage
headroom as the condition every counterexample shares. One targeted search is
not an exhaustive review, so this is stated as not found, not as new.


## Siting, regulators and the full screen set (added after FINDINGS claim 8 was measured)

Searched after claim 8's pre-registered results existed. The primary record
was checked first: the section 2.1 eligibility table and screens 2.2.1.2 and
2.2.1.4 transcribed in docs/PREREGISTRATION-SITING.md match the pro forma text
as adopted verbatim in a utility tariff (El Paso Electric, OATT Attachment N),
including the clause that measures fault current "at the point on the high
voltage (primary) level nearest the proposed point of change of ownership".

**What the search changed.**

1. **Claim 5 was rescoped in place.** Rylander, Broderick, Reno, Munoz-Ramos,
   Quiroz, Smith, Rogers, Dugan, Mather, Coddington, Gotseff and Ding,
   *Alternatives to the 15% Rule* (Sandia, EPRI and NREL, November 2015; OSTI
   1226787), modeled 16 utility feeders and reports that "Feeders that have
   hosting capacities lower than that determined from Screen M all have line
   regulators." Claim 5 found no counterexample with a mid-line regulator. The
   two do not disagree about physics; they count different violations. That
   study defines nine: primary overvoltage, primary voltage deviation,
   regulator voltage deviation, secondary voltage deviation and overvoltage,
   and four protection criteria, with utility-guided thresholds. This repo
   counts steady-state overvoltage and thermal loading only. The New York
   Joint Utilities' DRIVE-based maps set primary voltage deviation at 3% and
   regulator voltage deviation at 50% of the regulator's bandwidth, a limit
   that by construction binds on feeders that have regulators. Claim 5 now
   names its criteria, and the README no longer says regulators never produced
   a counterexample without saying under which limits. The 2015 report's own
   remedy was to send any feeder with line regulation to supplemental review.
2. **Location dependence is established, so claim 8 claims less.** The same
   report finds "Impact dependency on individual system location primarily
   occurs for voltage issues", and places utility-scale PV both near the
   substation and "in the extremities of the feeder". Reno (Sandia,
   SAND2013-7058C, 2013) studied the locational dependence of PV hosting
   capacity against feeder load. What claim 8 adds is narrower: an end-sited
   project tested against Fast Track's full screen set, where the two screens
   that do depend on location (fault current and the eligibility table) do not
   catch what the location-blind 15% screen lets through.
3. **The closed form may duplicate prior work.** The 2015 report derived
   "shorthand equations" from "Feeder voltage class, Feeder resistance, Feeder
   regulators, PV system electrical location", published in EPRI
   3002005791, *Alternatives to the 15% Rule: Modified Screens and Validation*
   (2015), which was not available to review here. The voltage-rise
   approximation (rise of about P R / V^2) is textbook. Claim 8's closed form
   is therefore presented as a derivation that explains this repo's
   counterexample, not as a screening method.
4. **Claim 7's regulatory disagreement has a modern echo.** The New York maps
   use 67% of minimum load at the feeder head as their unintentional-islanding
   proxy, one of the two levels NRECA, EEI and APPA proposed and FERC declined
   in Order No. 792.

**What it did not settle.**

- Whether this repo's model reproduces the 2015 report's regulator finding
  once a regulator-deviation criterion is added. That is testable here and is
  the natural next pre-registered test.
- Whether utilities apply the 15% screen per line section, as its text reads
  ("15 % of the line section annual peak load"), or per feeder, as the
  substation measurement makes convenient. Claim 8's per-section result
  depends on the first reading.


## Voltage-deviation criteria (added after FINDINGS claim 9 was measured)

**What the search changed.** Little, which is itself the finding: claim 9 was
designed from the literature, so the search after it looked for a measured
rate to compare against and found none. The 2015 Sandia, EPRI and NREL report
names the association ("Feeders that have hosting capacities lower than that
determined from Screen M all have line regulators") and its explanation ("Line
regulators are commonly an indication that there are voltage regulation issues
already on the feeder"); claim 9 reproduces both as a mechanism, the second as
an exploratory split found after scoring. Quasi-static time-series methods
treat the same burden differently: Jain, Horowitz, Ding, Gensollen, Mather and
Palmintier (NREL/PO-5D00-73304, ISGT 2019) track regulator operations as a
count rather than a limit, so claim 9's snapshot criterion is a stand-in for
what such a study measures directly.

**What it did not settle.** No source found reports how often regulator
deviation binds, or the split between feeders that need their regulator and
feeders that do not. One targeted search is not a review.



## EPRI's test circuits (added after FINDINGS claim 10 was measured)

Searched after claim 10 was scored, for published results on the same six
circuits and for anything in the screen's text that would catch ckt24's
failures. Queries covered each circuit by name with "hosting capacity" and
"15% rule", EPRI's stochastic hosting-capacity reports, and the full Fast
Track screen list.

**What the search changed.**

1. **Every ratio in claim 10 is now stated as an upper bound.** Dalal,
   Sondharangalla, Ayyanar and Pal, "Improving photovoltaic hosting capacity
   of distribution networks with coordinated inverter control: a case study of
   the EPRI J1 feeder", *IET Renewable Power Generation* 19(1), 2025,
   doi:10.1049/rpg2.13181 (preprint arXiv:2311.02793), is the one published
   hosting capacity found on any of the six. They keep J1's existing 1,813.6 kW
   of PV, add 10 kW residential units at random, hold regulator and capacitor
   settings fixed per month, and count violations on the secondary as well as
   the primary, where they report about half occur. In their worst month, at
   unity power factor, J1 hosts 2.11 MW in all, 19.3% of a 10.95 MW peak that
   includes J1's 5 MW aggregate load, and 1.88 MW with the new PV at the far
   end. On their definitions the 15% screen allows 1.64 MW, so it is
   conservative there too, at 1.29x and 1.15x, against 3.61x in claim 10 for J1
   as modeled. The two studies differ in four ways at once (secondaries,
   existing PV, time series, device settings), so this bounds the effect of
   leaving secondaries out rather than measuring it. Claim 10, the README and
   METHODS' next steps now say so.
2. **P12's scope is stated, because a published feeder falls below the
   screen.** Rylander and Smith (EPRI), "Stochastic approach for distribution
   planning with distributed energy resources", CIGRE US National Committee,
   2012 Grid of the Future Symposium, report a 12.5 kV feeder with an
   approximate 6 MW peak and "three sets of line regulators in addition to
   the substation load tap changer". With small-scale PV at random customer
   services, where "The overvoltage and deviation thresholds are adjusted for
   distribution capacitor and regulator nodes to account for potential control
   actions", its hosting capacity at minimum load is 421 kW at the least
   favorable placement and 630 kW at the median, which the paper gives as 7%
   and 11% of peak. Both are below the 15% screen. Claim 10 counts 1.05 pu at
   every primary node with regulators acting, and no regulator-specific
   threshold, so it does not contradict this; it is the same distinction claim
   9 drew for the 2015 report. Claim 10 now names its criteria next to P12, and
   claim 9's criteria on EPRI's regulated circuits (J1 has eight line
   regulators) are listed as the next pre-registered test. The paper's text
   calls 421 kW its conservative figure while its table labels it the
   minimum; it is cited here as the table gives it.
3. **The SGIP has no transformer screen, so ckt24's route is caught by other
   rules.** Fast Track's ten screens (2.2.1.1 to 2.2.1.10, in the pro forma text
   as filed by El Paso Electric, OATT Attachment N) include none on
   transformer or conductor capacity. The nearest is 2.2.1.10, "No
   construction of facilities by Transmission Provider on its own system shall
   be required", which is where an overloaded step-down transformer would
   surface, as engineering review rather than a formula. Claim 10 therefore
   credits the catch to the per-section reading and the eligibility table,
   both of which are formulas, and does not count 2.2.1.10.

**Also relevant.** Smith, Rylander and Rogers, *Integration of Hosting
Capacity Analysis into Distribution Planning Tools* (EPRI 3002005793, 2016),
say percent-load screens "may not accurately reflect how much DER a feeder can
host", without per-feeder numbers. A study of PV allocation methods on the
IEEE 123 node feeder and a North Carolina utility feeder (arXiv:2004.10323)
found the minimum hosting capacity on the utility feeder moved from 1.6 to
2.04 MW with how PV was allocated to customers; claim 10 allocates in
proportion to load and does not vary it.

**What it did not settle.** No published test of the 15% screen on any of the
six circuits was found, and no published hosting capacity for ckt5, ckt7,
ckt24, K1 or M1 to compare with. Whether utilities treat a step-down
transformer as a line-section boundary for screen 2.2.1.2 was not found in
the record; claim 10's per-section reading assumes it does.
