# Findings

Numbered so each claim depends only on those above it. Scope conditions stated
once and applying to all.

## Scope conditions (apply to all claims)

13 grid regions (7 NERC balancing authorities, 5 ENTSO-E bidding zones, 1
Australian NEM region), hourly, 17,544 hours each covering 2020-2021, from
CarbonCast. Direct emissions only, no lifecycle. **Total generation is used as
a load proxy** because these files carry no demand column; it is therefore net
of interchange, and import-heavy regions (NL, DE) will have understated
marginal factors. The marginal signal is an hour-of-day profile, not an
hour-specific estimate. The flexible load is a daily-cycling battery,
4-hour blocks, 88% round trip.

2020-2021 includes pandemic load patterns, and CISO, ERCO and DE have all added
storage and renewables since. Rankings are more durable than levels.

## What would falsify the argument

A grid inside this panel where scheduling on the average signal reduces
marginal emissions **and** the two hourly signals are anti-correlated. That
would break the mechanism in claim 4. ES and SE already show the average signal
helping, but both have positively-correlated signals, which is consistent.

---

**Claim 1. The published prior art is correct: an average carbon signal can
increase marginal emissions.** This is not this repo's finding. Jiang et al.
(arXiv:2504.07248, ACM e-Energy 2025) and ACM e-Energy 2024 (DOI
10.1145/3632775.3661953) established it. *Reproduce:* see LITERATURE.md.

**Claim 2. It holds in 11 of 13 grid regions, and fails in 2.** ES and SE are
genuine counterexamples where the average signal helps. An earlier version of
this analysis covered only the 7 US regions and reported a universal inversion;
that was an artifact of region selection and is retracted in the README.
*Rests on:* claim 1. *Reproduce:* `python tools/make_figures.py`.

**Claim 3. There are two distinct failure modes, not one.** Inversion, where
the signal picks actively wrong hours (9 of 13), and the round-trip loss floor,
where it picks the right hours but the gain cannot pay for losses (NYISO, NL).
Only ES and SE clear both bars. *Rests on:* claim 2. *Reproduce:*
`breakeven.py`.

![Two failure modes: wrong hours (inversion) versus right hours that cannot pay for round-trip losses](figures/04_failure_modes.png)

**Claim 4. What predicts the damage is signal shape, not grid cleanliness.**
Zero-carbon share correlates with the penalty at -0.40; the hourly correlation
between the average and marginal profiles correlates at **-0.91**. A grid can
therefore be screened from two 24-hour profiles with no dispatch model.
*Rests on:* claims 2-3. *Reproduce:* `report.py`, `signal_table()`.
*Status:* **this is the part not found in the literature.** Attack it first.

![Penalty against clean share (weak) and against hourly signal correlation (strong)](figures/05_predictors.png)

![Average versus marginal hourly profiles in six grids; they disagree in PJM and ISNE and agree in NYISO and ES](figures/02_hourly_profiles.png)

**Claim 5. Optimizing on the correct signal is not sufficient either.** In DE
and PL a perfectly-informed scheduler still raises emissions, because their
marginal profiles are too flat to clear the 13.6% round-trip loss floor. PL's
block spread is 2.3% of mean. *Rests on:* claims 3-4. *Reproduce:*
`breakeven.py`, `criterion_table()`.

**Claim 6. The renewable-ramp control is load-bearing in the MEF regression.**
Omitting it takes DE from R2 0.007 to 0.975 and its marginal factor from 27 to
617 kg/MWh. *Prior art:* WattTime (2022), Beltrami et al. (2020), Panico et al.
(2026) all establish this bias; the numbers here are a worked demonstration,
not a new methodological claim. *Reproduce:* `marginal.py`, `fit_table()`.

![Dropping the renewable-ramp control collapses the fit most where renewables dominate](figures/03_renewable_control.png)

---

## Provenance

`tools/check_claims.py` recomputes every quoted number and fails the build on
drift, on deletion of a required caveat or the prior-art framing, and on
novelty language. `verify_all.sh` at the bundle root reruns everything clean.
