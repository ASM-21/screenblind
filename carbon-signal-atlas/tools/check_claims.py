"""Regenerate every number the README quotes, and check the README against them.

Why this exists: the first version of this analysis shipped a README claiming
the average-signal inversion held in "all seven grids, no exceptions". Adding
six more grids produced two counterexamples and falsified it. The claim lived
in prose, so nothing failed when it stopped being true.

This script closes that gap. `CLAIMS` below pairs each quoted figure with the
code that recomputes it. Run it after any change:

    PYTHONPATH=src python tools/check_claims.py           # verify
    PYTHONPATH=src python tools/check_claims.py --emit    # print current values

Exit code is non-zero if any claim drifts, so it can go in CI.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np
import pandas as pd  # noqa: E402

from gridsignal.breakeven import criterion_table, loss_floor  # noqa: E402
from gridsignal.dispatch import Flexible  # noqa: E402
from gridsignal.ingest import load_all  # noqa: E402
from gridsignal.marginal import fit_marginal  # noqa: E402
from gridsignal.report import MIN_R2, headline, summarize  # noqa: E402

README = ROOT / "README.md"


def compute() -> dict[str, float | int | str]:
    regions = load_all()
    tables = headline(regions)
    s = summarize(tables)
    pen = tables["penalty"].set_index("region")
    sig = tables["signals"].set_index("region")
    crit = criterion_table(regions).set_index("region")
    ok = pen[pen.mef_identified]

    pjm = fit_marginal(regions["PJM"])
    de = fit_marginal(regions["DE"])
    ciso = fit_marginal(regions["CISO"])

    corr_clean = np.corrcoef(
        ok.merge(
            tables["inventory"].set_index("region")[["clean_share"]],
            left_index=True, right_index=True,
        )["clean_share"],
        ok["average_signal_pct"],
    )[0, 1]
    corr_shape = np.corrcoef(
        ok.merge(sig[["hourly_corr"]], left_index=True, right_index=True)["hourly_corr"],
        ok["average_signal_pct"],
    )[0, 1]

    # Adversarial re-run under alternative dispatchers (FINDINGS claim 7).
    # Read from results/, written by tools/run_robustness.py. Recomputing here
    # cost ~40 s per guard run; tests/test_gridsignal.py confirms the files are
    # still what the code produces.
    rob = pd.read_csv(ROOT / "results" / "robustness_table.csv").set_index("variant")
    pr = pd.read_csv(ROOT / "results" / "robustness_per_region.csv", index_col=0)
    rob_vals = {
        "rob_worse_min": int(rob["n_worse"].min()),
        "rob_worse_max": int(rob["n_worse"].max()),
        "rob_shape_weakest": float(rob["corr_shape"].max()),
        "rob_clean_weakest": float(rob["corr_clean"].max()),
        "rob_median_both": float(rob.loc["both", "penalty_median"]),
        "rob_median_base": float(rob.loc["baseline", "penalty_median"]),
        "rob_pjm_both": float(pr.loc["PJM", "both"]),
        "rob_es_chrono": float(pr.loc["ES", "chronological"]),
        "rob_se_always_negative": int((pr.loc["SE"] < 0).all()),
        # Identified regions that help under every dispatcher. Only these can
        # be called robust counterexamples; an unidentified region's
        # percentages are excluded from the headline, so they cannot carry one.
        "robust_identified": ",".join(sorted(
            c for c in pr.index
            if c in set(ok.index) and (pr.loc[c] < 0).all())),
    }
    fits = tables["fits"].set_index("region")
    rob_vals["se_r2"] = float(fits.loc["SE", "r2"])
    rob_vals["min_r2"] = float(MIN_R2)
    rob_vals["n_identified"] = int(s["n_identified"])
    rob_vals["n_worse_identified"] = int((ok["average_signal_pct"] > 0).sum())

    return {**rob_vals,
        "n_regions": s["n_regions"],
        "n_worse": s["n_worse_on_marginal"],
        "n_inverted": s["n_inverted"],
        "counterexamples": ",".join(sorted(s["counterexamples"])),
        "marginal_fails": ",".join(sorted(s["marginal_signal_fails"])),
        "unidentified": ",".join(sorted(s["unidentified"])),
        "isne_penalty": pen.loc["ISNE", "average_signal_pct"],
        "pjm_penalty": pen.loc["PJM", "average_signal_pct"],
        "nyiso_penalty": pen.loc["NYISO", "average_signal_pct"],
        "es_penalty": pen.loc["ES", "average_signal_pct"],
        "pl_marginal": pen.loc["PL", "marginal_signal_pct"],
        "de_marginal": pen.loc["DE", "marginal_signal_pct"],
        "corr_min": s["corr_min"],
        "corr_max": s["corr_max"],
        "corr_vs_clean_share": corr_clean,
        "corr_vs_signal_shape": corr_shape,
        "pjm_mef": pjm.mef,
        "pjm_ren_coef": pjm.renewable_coef,
        "pjm_r2": pjm.r2,
        "pjm_r2_nc": pjm.r2_no_control,
        "de_r2": de.r2,
        "de_r2_nc": de.r2_no_control,
        "de_mef": de.mef,
        "de_mef_nc": de.mef_no_control,
        "ciso_r2_nc": ciso.r2_no_control,
        "loss_floor": loss_floor(Flexible()),
        "pl_block_spread": crit.loc["PL", "block_spread"],
    }


# quoted string in the README -> (key, tolerance, scale).
# `scale` converts the code's units into the README's: a value stored as a
# fraction but quoted as a percent needs scale=100.
CLAIMS: list[tuple[str, str, float | None, float]] = [
    ("11 of 13 grid regions,", "n_worse", None, 1.0),
    ("11 of 13 |", "n_worse", None, 1.0),
    ("11 of 13 grids.", "n_worse", None, 1.0),
    ("11 of 13\"", "n_worse", None, 1.0),
    ("9 of 13", "n_inverted", None, 1.0),
    ("**+33.0%**", "isne_penalty", 0.05, 1.0),
    ("**+28.2%**", "pjm_penalty", 0.05, 1.0),
    ("**+1.9%**", "nyiso_penalty", 0.05, 1.0),
    ("**-2.9%**", "es_penalty", 0.05, 1.0),
    ("+11.2%**", "pl_marginal", 0.05, 1.0),
    ("+11.2%),", "pl_marginal", 0.05, 1.0),
    ("+4.9%**", "de_marginal", 0.05, 1.0),
    ("+4.9%)", "de_marginal", 0.05, 1.0),
    ("-0.57", "corr_min", 0.01, 1.0),
    ("+0.64", "corr_max", 0.01, 1.0),
    ("437.8 kg/MWh", "pjm_mef", 0.1, 1.0),
    ("437.8 |", "pjm_mef", 0.1, 1.0),
    ("-471.9", "pjm_ren_coef", 0.1, 1.0),
    ("0.007", "de_r2_nc", 0.001, 1.0),
    ("13.6% loss", "loss_floor", 0.05, 100.0),
    ("13.6%**", "loss_floor", 0.05, 100.0),
    ("13.6% at", "loss_floor", 0.05, 100.0),
    ("2.3% |", "pl_block_spread", 0.05, 100.0),
    ("2.3%**", "pl_block_spread", 0.05, 100.0),
    ("0.29, below the 0.5 gate", "se_r2", 0.005, 1.0),
    ("below the 0.5 gate", "min_r2", 0.001, 1.0),
]


def _fmt(v):
    return f"{v}" if isinstance(v, (int, str)) else f"{v:.4f}"


FINDINGS_CLAIMS = [
    ("11 of 13", "n_worse", None, 1.0),
    ("(9 of 13)", "n_inverted", None, 1.0),
    ("-0.40;", "corr_vs_clean_share", 0.01, 1.0),
    ("-0.40 to", "corr_vs_clean_share", 0.01, 1.0),
    ("-0.91**.", "corr_vs_signal_shape", 0.01, 1.0),
    ("-0.91,", "corr_vs_signal_shape", 0.01, 1.0),
    ("0.007 to 0.975", "de_r2_nc", 0.001, 1.0),
    ("0.975", "de_r2", 0.001, 1.0),
    ("13.6% round-trip", "loss_floor", 0.05, 100.0),
    ("2.3% of mean", "pl_block_spread", 0.05, 100.0),
    # claim 7, the adversarial re-run
    ("**11 to 12 of 13**", "rob_worse_min", None, 1.0),
    ("to 12 of 13**", "rob_worse_max", None, 1.0),
    ("**-0.83**", "rob_shape_weakest", 0.01, 1.0),
    ("**-0.11**", "rob_clean_weakest", 0.01, 1.0),
    ("15.1% to", "rob_median_base", 0.05, 1.0),
    ("**9.4%**", "rob_median_both", 0.05, 1.0),
    ("**12.7%**", "rob_pjm_both", 0.05, 1.0),
    ("**harmed by 7.6%**", "rob_es_chrono", 0.05, 1.0),
    # claim 2, second rescope: SE is not identified
    ("= 0.29, below", "se_r2", 0.005, 1.0),
    ("own 0.5 gate", "min_r2", 0.001, 1.0),
    ("Among the 11 identified", "n_identified", None, 1.0),
    ("emissions in 10 under", "n_worse_identified", None, 1.0),
]


def check_document(path, claims, vals, label):
    """Check quoted figures in a second prose document against the same values.

    README was guarded from the start, but FINDINGS.md restates many of the same
    numbers and nothing checked it, so a code change could leave the argument
    document stale while the README stayed correct. Same rules, same tolerances.
    """
    import re as _re
    out = []
    if not path.exists():
        return [f"{label}: {path.name} is missing"]
    text = path.read_text()
    flat = " ".join(text.split())
    for quoted, key, tol, scale in claims:
        if key not in vals:
            out.append(f"{label}: {key} not computed")
            continue
        if quoted not in flat:
            out.append(f"{label} no longer contains {quoted!r} ({key})")
            continue
        # A quote must identify exactly one place in the document. Otherwise
        # corrupting one copy of a repeated number passes, because the guard
        # finds the other copy. This hole was found when a FINDINGS edit
        # restated a figure and a drift-injection test stopped failing.
        if flat.count(quoted) > 1:
            out.append(f"{label} quotes {quoted!r} {flat.count(quoted)} times; a drift in one copy would hide behind another. Quote enough surrounding text to make it unique ({key})")
            continue
        actual = vals[key]
        if tol is None:
            if str(actual) not in quoted:
                out.append(f"{label} {key}: says {quoted!r}, code says {actual!r}")
            continue
        claimed = float(_re.findall(r"-?\d[\d,]*\.?\d*", quoted)[0].replace(",", ""))
        if abs(claimed - float(actual) * scale) > tol:
            out.append(f"{label} {key}: says {claimed}, code says "
                       f"{float(actual) * scale:.4f}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--emit", action="store_true", help="print values and exit")
    args = ap.parse_args()

    vals = compute()
    if args.emit:
        for k, v in vals.items():
            print(f"{k:24s} {_fmt(v)}")
        return 0

    text = README.read_text()
    # Long-form method narrative moved out of the README into docs/. Its
    # numbers are still checked, and it is still scanned for overclaims;
    # required caveats must remain in the README itself.
    _methods = ROOT / "docs" / "METHODS.md"
    claims_text = text + "\n" + (_methods.read_text() if _methods.exists() else "")
    failures = []

    for quoted, key, tol, scale in CLAIMS:
        if quoted not in claims_text:
            failures.append(f"README no longer contains {quoted!r} (claim {key})")
            continue
        if claims_text.count(quoted) > 1:
            failures.append(f"README quotes {quoted!r} {claims_text.count(quoted)} times; a drift in one copy would hide behind another. Quote enough surrounding text to make it unique ({key})")
            continue
        actual = vals[key]
        if tol is None:
            if str(actual) not in quoted:
                failures.append(
                    f"{key}: README says {quoted!r}, code says {actual!r}"
                )
            continue
        nums = re.findall(r"-?\d+\.?\d*", quoted)
        if not nums:
            failures.append(f"{key}: no number parsed from {quoted!r}")
            continue
        claimed = float(nums[0])
        scaled = float(actual) * scale
        if abs(claimed - scaled) > tol:
            failures.append(
                f"{key}: README says {claimed}, code says {scaled:.4f}"
            )

    # Structural checks that no single number captures.
    #
    # Universal phrasings are only allowed inside the retraction blockquote,
    # where they describe the claim that was withdrawn. Anywhere else they are
    # the bug this whole script exists to catch. Lines are filtered rather than
    # the raw text searched, so quoting the old claim stays legal.
    UNIVERSAL = ("all 13 grids", "all thirteen grids", "every grid",
                 "no exceptions", "in all of them", "universally")
    body = [
        ln for ln in claims_text.splitlines()
        if not ln.lstrip().startswith(">") and not ln.lstrip().startswith("#")
    ]
    for ln in body:
        low = ln.lower()
        for phrase in UNIVERSAL:
            if phrase in low:
                failures.append(
                    f"universal claim {phrase!r} outside the retraction: {ln.strip()[:70]!r}"
                )
    for code in vals["counterexamples"].split(","):
        if code not in text:
            failures.append(f"counterexample {code} is not mentioned in the README")
    # A region whose marginal fit is not identified cannot be a robust
    # counterexample. SE was named as one while failing the repo's own R2 gate;
    # this check makes that impossible to write again. The phrase is allowed
    # only in a negated form while no identified region helps under every
    # dispatcher.
    unid = set(vals["unidentified"].split(","))
    for code in vals["counterexamples"].split(","):
        if code in unid and f"{code}'s marginal fit is not identified" not in " ".join(text.split()):
            failures.append(f"counterexample {code} is unidentified; the README must say {code}'s marginal fit is not identified")
    if not vals["robust_identified"]:
        for path in (README, ROOT / "FINDINGS.md", ROOT / "LITERATURE.md"):
            if not path.exists():
                continue
            # Retractions and italic rescope notes may quote the old claim.
            doc = "\n".join(ln for ln in path.read_text().splitlines()
                            if not ln.lstrip().startswith(">"))
            doc = re.sub(r"\*Rescoped.*?\*", " ", doc, flags=re.S)
            low = " ".join(doc.split()).lower()
            for m in re.finditer(r"robust counterexample(?!s)", low):
                # The clause before the phrase, back to the last sentence or
                # table break, must negate it.
                clause = re.split(r"[.;|]", low[:m.start()])[-1]
                if not re.search(r"\b(no|not|none|cannot)\b", clause):
                    failures.append(
                        f"{path.name}: 'robust counterexample' asserted, but no identified region helps under every dispatcher: {low[max(0, m.start() - 40):m.end()]!r}")


    # The personal-capacity disclaimer is load-bearing, not decoration: this
    # repo analyses a regulated domain the maintainer works in professionally.
    # Removing it would let the work read as employer output. Guarded here so
    # deleting it breaks the build rather than passing review unnoticed.
    # Compared against whitespace-normalised text: the disclaimer is a wrapped
    # blockquote, so the phrases span line breaks and "> " prefixes and would
    # never match the raw file.
    flat = " ".join(text.replace(">", " ").split())
    for required in (
        "Personal project, not employer work",
        "No non-public, proprietary, customer, or utility-internal data",
    ):
        if required not in flat:
            failures.append(f"README must keep the disclaimer: {required!r}")


    # Prior-art attribution is load-bearing. The literature search reduced the
    # claimed contribution in this repo, and the reduction must survive future
    # edits: deleting the attribution would silently restore an overclaim.
    for required in ("published prior art", "Jiang", "LITERATURE.md", "grid regions",):
        # Normalised like every other phrase check here: a required phrase
        # that wraps across a line break is still present.
        if required.lower() not in " ".join(text.split()).lower():
            failures.append(f"README must keep the prior-art framing: {required!r}")

    # Novelty language outside the retraction/scoped blockquotes. The literature
    # search established that the core mechanisms here are already known.
    # Whitespace-normalised: README prose wraps, so a phrase split across a
    # line break would never match a per-line check. This exact bug hid a
    # terminology error until a guard-injection test exposed it.
    flat_body = " ".join(" ".join(body).split())
    for phrase in ("we discovered", "for the first time", "novel finding", "13 balancing authorities",):
        if phrase.lower() in flat_body.lower():
            failures.append(f"novelty overclaim: {phrase!r}")

    failures += check_document(ROOT / "FINDINGS.md", FINDINGS_CLAIMS, vals, "FINDINGS")

    if failures:
        print(f"{len(failures)} claim(s) drifted:\n")
        for f in failures:
            print(f"  - {f}")
        return 1

    print(f"all {len(CLAIMS)} README and {len(FINDINGS_CLAIMS)} FINDINGS claims match the code")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
