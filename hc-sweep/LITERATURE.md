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
Rule: Modeling and Hosting Capacity Analysis of 16 Feeders*, documents the same
feeder by feeder. California replaced the screen operationally with Integration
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
  controlled synthetic feeders (median ~8x, floor 1.4x, no counterexample),
  where published work reports single-feeder or small-sample multiples.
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
| IEEE 1547-2018 | DER interconnection; volt-var characteristic |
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
