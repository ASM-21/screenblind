# grid-lab-audits

[![verify](https://github.com/ASM-21/grid-lab-audits/actions/workflows/ci.yml/badge.svg)](https://github.com/ASM-21/grid-lab-audits/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![DOI-less citation](https://img.shields.io/badge/cite-CITATION.cff-informational)](CITATION.cff)

**Three self-auditing power-systems studies. Each one goes looking for the
result that would prove its own headline wrong.**

These started as tracks in a private research monorepo, where each headline was
read off a handful of hand-picked cases. That is enough to display a trend and
not enough to falsify one. Each repo here re-tests one of those claims against
a population, and reports what happened even when the answer was "the original
claim was wrong."

| Repo | Question | Verdict |
|---|---|---|
| [`hc-sweep`](hc-sweep/) | Does the FERC Fast Track 15% screen block DER a feeder could host? | Claim **held**, except under fixed capacitor banks; magnitudes off by ~4x |
| [`carbon-signal-atlas`](carbon-signal-atlas/) | Does shifting load on a published carbon signal cut emissions? | Claim **falsified** as a universal, 11 of 13 grids |
| [`tariff-explorer`](tariff-explorer/) | How much of solar's bill value is the panels vs the tariff? | Mostly the **tariff**, $772/yr on identical hardware |


> **Personal project, not employer work.** Written and maintained by
> Andrew Morrissey ([@ASM-21](https://github.com/ASM-21), ORCID
> [0009-0004-8758-2687](https://orcid.org/0009-0004-8758-2687)) in a personal
> capacity. Not affiliated with, reviewed by, endorsed by, or a work product of
> any employer, and not representing any employer's position.
>
> Public data and synthetic models only. **No non-public, proprietary, customer,
> or utility-internal data is used anywhere in these repositories**, and none of
> the work was produced using employer time, equipment, or systems. Each module
> states at the top of the file whether what it handles is measured or modeled.

## The sharpest result from each

**hc-sweep.** Across 300 randomly sampled feeders the screen was conservative in
every one, by a median of 8x and never less than 2.3x; a directed search for the
worst case reached 1.4x. It stayed conservative under mid-line
voltage regulators and IEEE 1547 volt-var control, but not under a fixed
capacitor bank on feeders left with under 1% light-load voltage headroom. The
screen larger projects face next, supplemental review's 100%-of-minimum-load
test, holds structurally without fixed banks but is markedly more fragile with
them: the concern utilities raised when FERC adopted it in 2013. Two pandapower parameters (`s_sc_max_mva`, and a
transformer's `tap_changer_type`) turn out to be silently ignored by the power
flow, so a model can appear to vary source strength or tap position while
varying nothing at all.

**carbon-signal-atlas.** Scheduling a battery on a grid's published *average*
carbon intensity raises marginal emissions in 11 of 13 balancing authorities.
What predicts the damage is not how clean the grid is (r = -0.40) but how the
two hourly signals line up (r = -0.91), so a grid can be screened from two
24-hour profiles with no dispatch model at all.

**tariff-explorer.** The same customer with the same 8 kW array pays between
$192 and $964 a year depending only on the export compensation rule. Matching
annual net metering through a net-billing export price would take 94% of
retail, against a ~4.5c/kWh avoided cost.

## Run everything

```bash
git clone https://github.com/ASM-21/grid-lab-audits && cd grid-lab-audits
./verify_all.sh          # fresh venv, installs all three, runs every test and claim guard
```

That one command is the whole verification story: every test suite, every
claim guard, the figure-freshness and link checks, and the generated counts in
[MANIFEST.md](MANIFEST.md). It takes about four minutes, most of it power-flow
solves in `hc-sweep`, and the same sequence runs in CI on every push. To work on one
repo alone, each is independently installable:

```bash
cd hc-sweep && pip install -c ../constraints.txt -e . && python -m pytest -q
```

## Reading the results

Each repo carries three documents, in the order worth reading them:

| File | What it is |
|---|---|
| `README.md` | The question, the answer, how to run it |
| `FINDINGS.md` | Numbered claims, each depending only on those above, with scope conditions and what would falsify the argument |
| `LITERATURE.md` | What the literature and regulatory record already established, searched **after** the results existed, and specifically what that search changed |

The literature search cost all three repos their framing. Two headline results
turned out to be re-demonstrations of published work, and in
`carbon-signal-atlas` the core claim had been published before this repo
measured it. That reduction is stated in each README rather than buried, and a
build guard fails if the attribution is ever deleted.

[CONTRIBUTING.md](CONTRIBUTING.md) lists scoped first contributions, ordered by
value. The most useful ones need data I could not reach.

## The shared method

All three carry the same two habits, which came out of getting burned:

**A claim guard.** `tools/check_claims.py` in each repo pairs every number
quoted in the README with the code that recomputes it and exits non-zero on
drift. It exists because `carbon-signal-atlas` shipped a claim that quietly
stopped being true when the sample grew, and nothing failed, because the claim
lived in prose. Each guard also refuses specific overreach: the atlas rejects
universal phrasing outside its retraction note, and `hc-sweep` rejects turning a
bounded null result into a proof. Both guards have a test that feeds them a
deliberately broken README to prove they can actually fail.

**Assumptions that move the headline get pinned by a regression test and named
in the README.** Several nearly produced false findings: a regulator lock point
that would have manufactured a counterexample, an inverter sizing assumption
that silently sets a volt-var benefit to exactly zero, a demand-charge
calculation that would have inverted a storage conclusion.

## Provenance and limits

Everything runs offline and reproduces from the committed data and fixtures.
`carbon-signal-atlas` uses real measured grid data from
[CarbonCast](https://github.com/carbonfirst/CarbonCast) (Apache-2.0,
redistributed under `carbon-signal-atlas/NOTICE`). `hc-sweep` is simulation on
synthetic feeders. `tariff-explorer` uses synthetic tariffs in the real URDB
record format, so the mechanisms transfer but the dollar figures are not any
specific utility's rates.

The shared blocker: LBNL, PJM Data Miner, EIA, OpenEI URDB and ENTSO-E are all
unreachable from the environment this was built in (HTTP 403 at the egress
proxy). That is what stands between these and real feeder models, interchange
data, nodal prices, and live tariffs. Each repo states its own version of this
under "Open blocker."

## Attribution

Andrew Morrissey, ORCID
[0009-0004-8758-2687](https://orcid.org/0009-0004-8758-2687). Each repo carries a
`CITATION.cff` pointing at `github.com/ASM-21/<repo>`.

## Repository layout

```
hc-sweep/               the 15% interconnection screen, audited against a feeder population
carbon-signal-atlas/    average vs marginal carbon signals, 13 grid regions
tariff-explorer/        net-metering export compensation, 8760-hour bill engine
verify_all.sh           one command: clean venv, all tests, all claim guards
CONTRIBUTING.md         scoped first contributions, ordered by value
```

Each subdirectory is an independently installable Python package with its own
README, FINDINGS, LITERATURE, tests and claim guard.

## Licensing

`hc-sweep` and `tariff-explorer` are MIT. `carbon-signal-atlas` is Apache-2.0,
matching the license of the grid data it redistributes. Each repo carries its
own `LICENSE` and `CITATION.cff`, and each is tagged `findings-2026-08`.
