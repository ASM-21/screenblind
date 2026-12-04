# Literature and regulatory record

Searched **after** the results existed. This is the repo the search hit
hardest: **the core claim had already been published.**

## What the search changed

**The headline claim is prior art.** "Scheduling flexible load against a
published average carbon signal can increase marginal emissions" was published
before this repo measured it:

- **Jiang, Huber, Ferris & Roald, "Can Carbon-Aware Electric Load Shifting
  Reduce Emissions? An Equilibrium-Based Analysis," arXiv:2504.07248 (ACM
  e-Energy 2025)**: "guiding load shifting with an average carbon signal can be
  ineffective, or even counterproductive, for reducing emissions... because it
  fails to reflect marginal carbon impacts."
- **"On the Implications of Choosing Average versus Marginal Carbon Intensity
  Signals on Carbon-aware Optimizations," ACM e-Energy 2024, DOI
  10.1145/3632775.3661953**: scheduling on one signal yields negative carbon
  savings when evaluated on the other.
- **Electricity Maps (2024)**, the symmetric result across 12 grids.

The README previously presented the inversion as the finding. It now leads with
these citations and claims only the empirical measurement and the predictor.
Superseded wording is in git history.

**The renewable-ramp control is standard practice, not a discovery here.**
WattTime's methodology note (Oct. 2022) names omitted renewable generation as
"probably the most common such confounding bias." Beltrami, Burlinson,
Giulietti, Grossi, Rowley & Wilson, "Where did the time (series) go?", *Energy
Economics* 95:105027 (2020) established autoregressive MEF estimators, and
Panico, Burlinson & Grossi (arXiv:2603.04260) identify using total generation
including renewables as a source of downward bias. The repo's Germany example
(R2 0.007 to 0.975, MEF 27 to 617 kg/MWh) is now presented as a worked
demonstration of a known bias, with attribution.

**Terminology corrected in place.** The repo said "13 balancing authorities."
Only CISO, ERCO, BPAT, PJM, FPL, ISNE and NYISO are NERC balancing authorities.
DE, ES, PL, NL and SE are ENTSO-E bidding zones and AUS_QLD is an Australian NEM
region. All files now say **"13 grid regions (balancing authorities and bidding
zones)."**

## What is already established

The average-versus-marginal distinction is long settled. **Siler-Evans, Azevedo
& Morgan, "Marginal Emissions Factors for the U.S. Electricity System,"
*Environ. Sci. Technol.* 46(9):4742-4748 (2012), DOI 10.1021/es300145v**: average
factors "may grossly misestimate the avoided emissions resulting from an
intervention." Supporting canon: Holland & Mansur (2008) on the regression
approach; Hawkes (2010, 2014); Graff Zivin, Kotchen & Mansur (2014) on temporal
heterogeneity; Callaway, Fowlie & McCormick, "Location, Location, Location,"
*JAERE* 5(1):39-75 (2018); Holland, Kotchen, Mansur & Yates, *PNAS* (2022);
WattTime AER/MOER methodology; Tranberg et al. flow tracing. The
consequential-versus-attributional LCA distinction is the same idea; GHG
Protocol Scope 2 uses attributional accounting, which is why average signals
are the ones published.

## What this repo adds, stated conservatively

A re-demonstration with one genuinely incremental piece:

- **Empirical breadth.** 13 named grid regions of real hourly data, with the
  effect in 11 of 13 under the headline dispatcher, 11 to 12 under every
  alternative tested, and **no robust counterexample among identified regions**
  (SE helps under every dispatcher, but its marginal fit is not identified). Jiang et al. is an
  equilibrium model; ACM e-Energy 2024 is workload scheduling. This is closest
  to the latter and is best positioned as corroboration and extension of it.
- **A predictor, which appears to be new.** The damage is not explained by the
  grid's clean share (r = -0.40) but by the hourly correlation between the
  average and marginal signals (r = -0.91). Operationalizing "the signals do not
  always align" into a screening statistic computable from two 24-hour profiles,
  with no dispatch model, was not found in the literature.

Honest summary: an empirical corroboration of a published result, plus a
predictor that may be novel.

## Governing standards

No regulator governs carbon signals. The relevant instruments are voluntary:
**GHG Protocol Scope 2 Guidance (WRI, 2015)**, which mandates location-based
(average) accounting and is the reason average signals dominate practice;
**Green Software Foundation** Software Carbon Intensity; the **Microsoft/Azure
carbon-aware SDK**; and Google's carbon-intelligent computing. These are the
consumers of the signal this repo criticizes.

## What the search did not settle

- No prior 11-of-13 empirical count on this panel was found, so the measurement
  stands as new.
- No prior formal proposal of the average-marginal correlation as *the*
  predictor was found. This is the claim most worth attacking.
- Whether SE is a real counterexample is open. It helps under every
  dispatcher, but its marginal fit is not identified, so a better marginal
  model for hydro-heavy grids would be needed to settle it. ES, previously listed alongside it, turned out to be a
  counterexample only under the simplified dispatcher (FINDINGS claim 7).

Corrections welcome, particularly from the authors of the prior art above if
this repo has mischaracterized their scope.
