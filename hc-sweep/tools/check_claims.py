"""Regenerate every number the README quotes and check the prose against it.

Same guard the carbon-signal-atlas needed after a README claim went stale
without anything failing. Carried here deliberately: this repo's whole purpose
is auditing a claim that lived in prose, so it would be absurd to restate the
findings in prose that nothing checks.

    python tools/check_claims.py           # verify
    python tools/check_claims.py --emit    # print current values
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hcsweep.controlled import partial_correlation  # noqa: E402
from hcsweep.sweep import trend_stats  # noqa: E402

README = ROOT / "README.md"


def compute() -> dict:
    reg = pd.read_csv(ROOT / "sweep_regulated.csv")
    exp = pd.read_csv(ROOT / "sweep_explicit.csv")
    both = pd.concat([reg, exp], ignore_index=True)
    hunt = ROOT / "hunt_minimum.csv"

    out = {
        "n_total": len(both),
        "n_regulated": len(reg),
        "ratio_min": both.ratio.min(),
        "ratio_max": both.ratio.max(),
        "ratio_median": both.ratio.median(),
        "frac_conservative": trend_stats(both)["frac_screen_conservative"],
        "n_below_one": int((both.ratio < 1.0).sum()),
        "corr_end_z_raw": np.corrcoef(reg.end_z_ohm, reg.ratio)[0, 1],
        "corr_end_z_partial": partial_correlation(
            reg, "end_z_ohm", "ratio", "peak_load_mw"
        ),
        "corr_line_z_partial": partial_correlation(
            reg, "line_z_ohm", "ratio", "peak_load_mw"
        ),
        "corr_source_z_partial": partial_correlation(
            reg, "source_z_ohm", "ratio", "peak_load_mw"
        ),
        "corr_peak_load_raw": np.corrcoef(reg.peak_load_mw, reg.ratio)[0, 1],
        "frac_voltage_bound": trend_stats(both)["frac_binding_voltage"],
    }
    if hunt.exists():
        out["hunt_min_ratio"] = pd.read_csv(hunt)["ratio"].iloc[0]

    reg_path = ROOT / "regulator_sweep.csv"
    if reg_path.exists():
        r = pd.read_csv(reg_path)
        q = r.lk_hosting_mw / r.bi_hosting_mw
        out.update(
            reg_n=len(r),
            reg_bi_min=r.bi_ratio.min(),
            reg_lk_min=r.lk_ratio.min(),
            reg_bi_median=r.bi_ratio.median(),
            reg_below_one=int((r.bi_ratio < 1).sum() + (r.lk_ratio < 1).sum()),
            reg_rescued=int((~r.feasible_without_regulator).sum()),
            reg_rescued_pct=100.0 * (~r.feasible_without_regulator).mean(),
            reg_locked_cost_pct=100.0 * (1 - q.median()),
            reg_rescued_len=r.loc[~r.feasible_without_regulator, "length_km"].median(),
        )

    vv_path = ROOT / "voltvar_sweep.csv"
    if vv_path.exists():
        vv = pd.read_csv(vv_path)
        volt = vv[vv.binding_base == "voltage"].uplift
        therm = vv[vv.binding_base == "thermal"].uplift
        out.update(
            vv_n=len(vv),
            vv_volt_median=volt.median(),
            vv_volt_min=volt.min(),
            vv_volt_max=volt.max(),
            vv_therm_max=therm.max(),
            vv_therm_median=therm.median(),
            vv_track2_percentile=100.0 * (volt < 2.41).mean(),
            vv_n_switched=int(vv.switched_binding.sum()),
        )

    os_path = ROOT / "voltvar_oversizing.csv"
    if os_path.exists():
        o = pd.read_csv(os_path)
        out.update(
            vv_uplift_at_unity=o.loc[o.s_over_p == 1.0, "uplift"].iloc[0],
            vv_uplift_peak=o.uplift.max(),
            vv_min_oversizing=1.0 / np.sqrt(1.0 - 0.44**2),
        )
    return out


# quoted text -> (key, tolerance, scale). None tolerance = integer/text match.
CLAIMS: list[tuple[str, str, float | None, float]] = [
    ("300 of 300 sampled", "n_total", None, 1.0),
    ("300 of 300.**", "n_total", None, 1.0),
    ("2.30x**.", "ratio_min", 0.01, 1.0),
    ("2.30x |", "ratio_min", 0.01, 1.0),
    ("2.30x** to", "ratio_min", 0.01, 1.0),
    ("2.30x,", "ratio_min", 0.01, 1.0),
    ("2.30x unregulated.", "ratio_min", 0.01, 1.0),
    ("41.24x", "ratio_max", 0.01, 1.0),
    ("of **8.03x**", "ratio_median", 0.01, 1.0),
    ("8.03x |", "ratio_median", 0.01, 1.0),
    ("8.03x**.", "ratio_median", 0.01, 1.0),
    ("-0.39**", "corr_end_z_raw", 0.01, 1.0),
    ("-0.39.", "corr_end_z_raw", 0.01, 1.0),
    ("-0.53", "corr_end_z_partial", 0.01, 1.0),
    ("-0.54", "corr_line_z_partial", 0.02, 1.0),
    ("-0.07", "corr_source_z_partial", 0.02, 1.0),
    ("1.43x**.", "hunt_min_ratio", 0.01, 1.0),
    ("1.43x |", "hunt_min_ratio", 0.01, 1.0),
    ("1.43x**,", "hunt_min_ratio", 0.01, 1.0),
    ("1.43x to", "hunt_min_ratio", 0.01, 1.0),
    # volt-var audit
    ("1.485x", "vv_volt_median", 0.01, 1.0),
    ("0.997x", "vv_therm_max", 0.01, 1.0),
    ("95th percentile", "vv_track2_percentile", 1.0, 1.0),
    ("exactly 1.0000", "vv_uplift_at_unity", 1e-4, 1.0),
    ("1.1136", "vv_min_oversizing", 1e-4, 1.0),
    # regulator robustness check
    ("3.34x", "reg_bi_min", 0.01, 1.0),
    ("1.92x", "reg_lk_min", 0.01, 1.0),
    ("20% of the sample", "reg_rescued_pct", 1.0, 1.0),
    ("median 22%,", "reg_locked_cost_pct", 1.0, 1.0),
    ("median 22% of", "reg_locked_cost_pct", 1.0, 1.0),
]


FINDINGS_CLAIMS = [
    ("8.03x", "ratio_median", 0.01, 1.0),
    ("2.30x", "ratio_min", 0.01, 1.0),
    ("41.24x", "ratio_max", 0.01, 1.0),
    ("1.43x, well", "hunt_min_ratio", 0.01, 1.0),
    ("1.43x, below", "hunt_min_ratio", 0.01, 1.0),
    ("~91%", "frac_voltage_bound", 1.0, 100.0),
    ("-0.54", "corr_line_z_partial", 0.02, 1.0),
    ("-0.07", "corr_source_z_partial", 0.02, 1.0),
    ("-0.34", "corr_peak_load_raw", 0.02, 1.0),
    ("1.485x", "vv_volt_median", 0.01, 1.0),
    ("0.997x", "vv_therm_max", 0.01, 1.0),
    ("3.34x", "reg_bi_min", 0.01, 1.0),
    ("1.92x", "reg_lk_min", 0.01, 1.0),
    ("20% of otherwise-infeasible", "reg_rescued_pct", 1.0, 1.0),
    ("22% median", "reg_locked_cost_pct", 1.0, 1.0),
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
        claimed = float(_re.findall(r"-?[\d,]+\.?\d*", quoted)[0].replace(",", ""))
        if abs(claimed - float(actual) * scale) > tol:
            out.append(f"{label} {key}: says {claimed}, code says "
                       f"{float(actual) * scale:.4f}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--emit", action="store_true")
    args = ap.parse_args()

    vals = compute()
    if args.emit:
        for k, v in vals.items():
            print(f"{k:24s} {v if isinstance(v, (int, str)) else f'{v:.4f}'}")
        return 0

    text = README.read_text()
    # Long-form method narrative moved out of the README into docs/. Its
    # numbers are still checked, and it is still scanned for overclaims;
    # required caveats must remain in the README itself.
    _methods = ROOT / "docs" / "METHODS.md"
    claims_text = text + "\n" + (_methods.read_text() if _methods.exists() else "")
    failures = []

    for quoted, key, tol, scale in CLAIMS:
        if key not in vals:
            failures.append(f"{key}: not computed (missing artifact)")
            continue
        if quoted not in claims_text:
            failures.append(f"README no longer contains {quoted!r} ({key})")
            continue
        if claims_text.count(quoted) > 1:
            failures.append(f"README quotes {quoted!r} {claims_text.count(quoted)} times; a drift in one copy would hide behind another. Quote enough surrounding text to make it unique ({key})")
            continue
        actual = vals[key]
        if tol is None:
            if str(actual) not in quoted:
                failures.append(f"{key}: README says {quoted!r}, code says {actual!r}")
            continue
        nums = re.findall(r"-?\d+\.?\d*", quoted)
        claimed = float(nums[0])
        if abs(claimed - float(actual) * scale) > tol:
            failures.append(
                f"{key}: README says {claimed}, code says {float(actual) * scale:.4f}"
            )

    # The central negative result must not be overstated into a proof.
    body = [
        ln for ln in claims_text.splitlines()
        if not ln.lstrip().startswith(">") and not ln.lstrip().startswith("#")
    ]
    OVERCLAIM = ("proves", "no feeder can", "impossible", "always conservative",
                 "guaranteed", "volt-var always helps",
                 "volt-var raises hosting capacity")
    for ln in body:
        for phrase in OVERCLAIM:
            if phrase in ln.lower():
                failures.append(f"overclaim {phrase!r}: {ln.strip()[:70]!r}")

    # A search that found nothing must say so, and say where it looked.
    if vals["n_below_one"] == 0:
        for required in ("no counterexample", "within the sampled ranges"):
            if required not in text.lower():
                failures.append(f"README must scope the null result: {required!r}")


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
    for required in ("is not a new finding", "SGIP Fast Track screen", "LITERATURE.md",):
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
    for phrase in ("we discovered", "for the first time", "novel finding",):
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
