# screenblind

[![verify](https://github.com/ASM-21/screenblind/actions/workflows/ci.yml/badge.svg)](https://github.com/ASM-21/screenblind/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![DOI](https://zenodo.org/badge/1424882056.svg)](https://zenodo.org/badge/latest-doi/1424882056)

**Rule tested:** The 15% screen, average carbon signals and annual net metering are safe shortcuts. **Verdict: Narrower than claimed.**

**Three grid rules of thumb, and what each one cannot see. Each study goes
looking for the result that would prove its own headline wrong.**

A screen is a shortcut that stands in for a real calculation. These studies
take three that the grid runs on and find what each is blind to: the 15%
interconnection screen never looks at voltage headroom; a grid's published
average carbon signal cannot see which plant actually answers a change in
load; annual net metering credits an exported kilowatt-hour at retail,
whatever it is worth when it leaves.

These started as tracks in
[gatingfactor](https://github.com/ASM-21/gatingfactor), where each headline was
read off a handful of hand-picked cases. That is enough to display a trend and
not enough to falsify one. Each study here re-tests one of those claims against
a population, and reports what happened even when the answer was "the original
claim was wrong."

| Study | Question | Verdict |
|---|---|---|
| [`hc-sweep`](hc-sweep/) | Does the SGIP Fast Track 15% screen block generation a feeder could host? | Conservative in every sampled feeder and on six circuits derived from real ones; **defeated where light-load voltage headroom is thin, or by a regulator's own band** |
| [`carbon-signal-atlas`](carbon-signal-atlas/) | Does shifting load on a published carbon signal cut emissions? | Claim **falsified** as a universal: it backfires in most regions, not all |
| [`tariff-explorer`](tariff-explorer/) | How much of solar's bill value is the panels vs the tariff? | Mostly the **tariff**: $772/yr on identical hardware |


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

**hc-sweep.** Across 300 randomly sampled feeders the screen was conservative
in every one, by a median of 8x and never less than 2.3x; a directed search for
the worst case reached 1.4x. Mid-line voltage regulators and IEEE 1547 volt-var
control did not change that, judged by overvoltage and thermal limits; counted
the way utility hosting-capacity maps count it, a regulator's own deviation
limit does, and the screen fails on 11 of the 12 feeders that need their
regulator. Two more things defeat it, both by consuming voltage headroom the
screen never looks at: a fixed capacitor bank, on feeders it leaves with under
1% light-load voltage headroom, and a single project at the far end of a feeder
whose substation runs at the top of the voltage band, where a pre-registered
search found one at 0.68x that none of Fast Track's other screens catch. The
screen larger projects face next, supplemental review's 100%-of-minimum-load
test, holds without fixed banks and is markedly more fragile with them: the
concern utilities raised when FERC adopted it in 2013. On six public test
circuits EPRI derived from real utility feeders, unbalanced and with laterals,
a pre-registered test found the screen conservative for generation spread
across every feeder, lowest 3.96x on primary voltages; a single project beat
its feeder-wide reading only behind one circuit's step-down transformers,
where its own per-section wording catches it. Along the way, two
pandapower parameters (`s_sc_max_mva`, and a transformer's `tap_changer_type`)
turned out to be silently ignored by the power flow, so a model can appear to
vary source strength or tap position while varying nothing at all.

**carbon-signal-atlas.** Scheduling a battery on a grid's published *average*
carbon intensity raises marginal emissions in 11 of 13 grid regions.
What predicts the damage is not how clean the grid is (r = -0.40) but how the
two hourly signals line up (r = -0.91), so a grid can be screened from two
24-hour profiles with no dispatch model at all.

**tariff-explorer.** The same customer with the same 8 kW array pays between
$192 and $964 a year depending only on the export compensation rule. Matching
annual net metering through a net-billing export price would take 94% of
retail, against a ~4.5c/kWh avoided cost.

## Run everything

```bash
git clone https://github.com/ASM-21/screenblind && cd screenblind
./verify_all.sh          # fresh venv, installs all three, runs every test and claim guard
```

That one command is the whole verification story: every test suite, every
claim guard, the figure-freshness and link checks, and the generated counts in
[MANIFEST.md](MANIFEST.md). It takes about fifteen minutes, most of it power-flow
solves in `hc-sweep`, and the same sequence runs in CI on every push. To work on one
study alone, each is independently installable:

```bash
cd hc-sweep && pip install -c ../constraints.txt -e . && python -m pytest -q
```

## Reading the results

Each study carries three documents, in the order worth reading them:

| File | What it is |
|---|---|
| `README.md` | The question, the answer, how to run it |
| `FINDINGS.md` | Numbered claims, each depending only on those above, with scope conditions and what would falsify the argument |
| `LITERATURE.md` | What the literature and regulatory record already established, searched **after** the results existed, and specifically what that search changed |

Where a result could have been tuned to the data, `hc-sweep` committed the
design and predictions first: its `docs/PREREGISTRATION*.md` files each
precede their data in git history, with the outcome appended below, and tests
check both the ordering and that the scoring code never changed.

The literature search cost all three studies their framing. Two headline results
turned out to be re-demonstrations of published work, and in
`carbon-signal-atlas` the core claim had been published before this study
measured it. That reduction is stated in each README rather than buried, and a
build guard fails if the attribution is ever deleted.

[CONTRIBUTING.md](CONTRIBUTING.md) lists scoped first contributions, ordered by
value. The most useful ones need data I could not reach.

## The shared method

All three carry the same two habits, which came out of getting burned:

**A claim guard.** `tools/check_claims.py` in each study pairs every number
quoted in its README and FINDINGS with the code that recomputes it and exits
non-zero on drift. `tools/check_bundle.py` does the same for this page,
recomputing every figure quoted here through the owning study's own guard, and
also holds the licenses, citation files and retired phrasings consistent
across the whole bundle. It exists because `carbon-signal-atlas` shipped a claim that quietly
stopped being true when the sample grew, and nothing failed, because the claim
lived in prose. Each guard also refuses specific overreach: the atlas rejects
universal phrasing outside its retraction note, and `hc-sweep` rejects turning a
bounded null result into a proof. Each guard is tested by feeding it a
deliberately broken document, to prove it can actually fail.

**Assumptions that move the headline get pinned by a regression test and named
in the README.** Several nearly produced false findings: a regulator lock point
that would have manufactured a counterexample, an inverter sizing assumption
that silently sets a volt-var benefit to exactly zero, a demand-charge
calculation that would have inverted a storage conclusion. The numerical
method gets the same treatment: every hosting capacity in `hc-sweep` comes
from bisection, which can skip a violation when voltage is not monotonic in
project size, so an audit re-walked all 1,640 stored results from zero output.
It found one, and the searches now return the first violation by construction.
On the real circuits the same audit found another kind: a substation tap
changer that lets voltage overshoot before it taps, inside a window narrower
than the search's own scan. That result was corrected and the audit now runs
in CI for both.

## Provenance and limits

Everything runs offline and reproduces from the committed data and fixtures.
`carbon-signal-atlas` uses real measured grid data from
[CarbonCast](https://github.com/carbonfirst/CarbonCast) (Apache-2.0,
redistributed under `carbon-signal-atlas/NOTICE`). `hc-sweep` is simulation on
synthetic feeders and on EPRI's public test circuits (BSD license, fetched at
a pinned commit and checked byte for byte, not redistributed). `tariff-explorer` uses synthetic tariffs in the real URDB
record format, so the mechanisms transfer but the dollar figures are not any
specific utility's rates.

The shared blocker: LBNL, PJM Data Miner, EIA, OpenEI URDB, OEDI and ENTSO-E
were all refused at the egress proxy of the environment this was built in,
last checked on 18 October 2026. That is what stands between these studies
and interchange data, nodal prices, live tariffs and large synthetic feeder
sets. EPRI's test circuits, reachable through git, were the one open door,
and `hc-sweep` now runs on them. Each study states its own version of this
under "Open blocker."

## Attribution

Andrew Morrissey, ORCID
[0009-0004-8758-2687](https://orcid.org/0009-0004-8758-2687). Cite the bundle
with the root [`CITATION.cff`](CITATION.cff); each study also carries its own,
pointing to its directory in this repository.

## Repository layout

```
hc-sweep/               the 15% interconnection screen, audited against a feeder population
carbon-signal-atlas/    average vs marginal carbon signals, 13 grid regions
tariff-explorer/        net-metering export compensation, 8760-hour bill engine
verify_all.sh           one command: clean venv, all tests, all claim guards
tools/                  bundle checks: check_bundle.py, check_links.py, check_employer.py, update_manifest.py
constraints.txt         the exact versions every result and figure was verified under
MANIFEST.md             test and claim counts, generated, never typed
CONTRIBUTING.md         scoped first contributions, ordered by value
```

Each subdirectory is an independently installable Python package with its own
README, FINDINGS, LITERATURE, tests and claim guard.

## Licensing

Apache-2.0 throughout: the root [`LICENSE`](LICENSE) and each study's own.
`carbon-signal-atlas` redistributes CarbonCast grid data, also Apache-2.0, with
attribution in its `NOTICE`. Releases are tagged in git, and the root
`CITATION.cff` names the current version.
