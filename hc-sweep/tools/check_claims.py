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
    # Capacitor banks (FINDINGS claim 6), read from the results file.
    cap_path = ROOT / "capbank_sweep.csv"
    if cap_path.exists():
        cb = pd.read_csv(cap_path)
        mis = cb.misapplied_fixed.astype(bool)
        sc = cb[~mis]
        ce = sc[sc.ratio_fixed < 1.0]
        volt_effect = (cb.ratio_voltage / cb.ratio_base - 1.0).abs().max()
        out.update(
            cap_n=len(cb),
            cap_misapplied=int(mis.sum()),
            cap_scored=len(sc),
            cap_ce=len(ce),
            cap_ce_headroom_max_pct=100.0 * float(ce.headroom_fixed_pu.max()),
            cap_fixed_loss_pct=100.0 * (1.0 - float((sc.ratio_fixed / sc.ratio_base).median())),
            cap_voltage_effect_pct=100.0 * float(volt_effect),
            cap_voltage_ce=int((cb.ratio_voltage < 1.0).sum()),
            cap_ce_ltc_min=float(ce.ltc_setpoint_pu.min()),
            **{f"cap_margin_{m}": int((sc[sc.headroom_fixed_pu >= m / 10000.0].ratio_fixed < 1).sum())
               for m in (25, 50, 100)},
            **{f"cap_valid_{m}": int((sc.headroom_fixed_pu >= m / 10000.0).sum())
               for m in (25, 50, 100)},
        )
    # Supplemental review minimum-load screen (FINDINGS claim 7).
    sup_path = ROOT / "supplemental_capbank.csv"
    if sup_path.exists():
        sp = pd.read_csv(sup_path)
        so = sp[~sp.misapplied_fixed.astype(bool)]
        pop = pd.concat([pd.read_csv(ROOT / "sweep_regulated.csv"),
                         pd.read_csv(ROOT / "sweep_explicit.csv")])
        pml = pop.hosting_mw / pop.reverse_power_mw
        out.update(
            sup_pop_n=len(pop), sup_pop_permissive=int((pml < 1).sum()),
            sup_pop_min=float(pml.min()), sup_pop_median=float(pml.median()),
            sup_scored=len(so),
            sup_feeder_fixed=int((so.ml_fixed < 1).sum()),
            sup_sec_fixed=int((so.ml_sec_fixed < 1).sum()),
            sup_fail_headroom_max_pct=100.0 * float(so[so.ml_fixed < 1].headroom_fixed_pu.max()),
            sup_section_factor_median=float(so.section_factor.median()),
            sup_voltage_permissive=int((so.ml_voltage < 1).sum() + (so.ml_sec_voltage < 1).sum()),
            sup_hunt_min=float(pd.read_csv(ROOT / "supplemental_hunt.csv").min_ratio.min()),
            **{f"sup_valid_{m}": int((so.headroom_fixed_pu >= m / 10000.0).sum())
               for m in (50, 100, 150)},
            **{f"sup_sec_{m}": int((so[so.headroom_fixed_pu >= m / 10000.0].ml_sec_fixed < 1).sum())
               for m in (50, 100, 150)},
        )
    # Out-of-sample holdout (docs/PREREGISTRATION.md), read from results files.
    ho_path = ROOT / "capbank_holdout.csv"
    if ho_path.exists():
        hc = pd.read_csv(ho_path)
        hs = pd.read_csv(ROOT / "supplemental_holdout.csv")
        hok = hc[~hc.misapplied_fixed.astype(bool)]
        hso = hs[~hs.misapplied_fixed.astype(bool)]
        ft = hok[hok.ratio_fixed < 1]
        ml = hso[hso.ml_sec_fixed < 1]
        out.update(
            ho_scored=len(hok),
            ho_misapplied=int(hc.misapplied_fixed.astype(bool).sum()),
            ho_ft_ce=len(ft),
            ho_ml_ce=len(ml),
            ho_p1_tested=int((hok.headroom_fixed_pu >= 0.01).sum()),
            ho_p1_violators=int(((hok.headroom_fixed_pu >= 0.01) & (hok.ratio_fixed < 1)).sum()),
            ho_p2_tested=int((hso.headroom_fixed_pu >= 0.015).sum()),
            ho_p2_violators=int(((hso.headroom_fixed_pu >= 0.015) & (hso.ml_sec_fixed < 1)).sum()),
            ho_ft_worst_pct=100.0 * float(ft.headroom_fixed_pu.max()),
            ho_ml_worst_pct=100.0 * float(ml.headroom_fixed_pu.max()),
        )
    # Sectionalizer arrangements tested against claim 7's own falsifier.
    sect_path = ROOT / "supplemental_sectionalizers.csv"
    if sect_path.exists():
        st = pd.read_csv(sect_path)
        out["sect_table"] = {(r.sample, r.config): int(r.permissive) for r in st.itertuples()}
        out["sect_orig_floor"] = int(st[st["sample"] == "original"].permissive.min())
        out["sect_hold_floor"] = int(st[st["sample"] == "holdout"].permissive.min())
    return out


# quoted text -> (key, tolerance, scale). None tolerance = integer/text match.
CLAIMS: list[tuple[str, str, float | None, float]] = [
    ("fails on **16 of 82** feeders", "sup_sec_fixed", 0.5, 1.0),
    # capacitor banks (claim 6)
    ("permissive on **6 of 82** feeders", "cap_ce", 0.5, 1.0),
    ("on **6 of 82** feeders", "cap_scored", None, 1.0),
    ("under 0.8% of voltage headroom", "cap_ce_headroom_max_pct", 0.05, 1.0),
    ("| 6 of 82 feeders, none with at least 1%", "cap_ce", 0.5, 1.0),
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
    # claim 7, sectionalizer falsifier
    ("below **10 of 82** and", "sect_orig_floor", 0.5, 1.0),
    ("never below **8 of 55**", "sect_hold_floor", 0.5, 1.0),
    # pre-registered holdout (claims 6 and 7)
    ("among the 39 holdout feeders", "ho_p1_tested", 0.5, 1.0),
    ("sitting at 0.442%", "ho_ft_worst_pct", 0.001, 1.0),
    ("too, 5 of 55 against", "ho_ft_ce", 0.5, 1.0),
    ("sat at **1.459%**", "ho_ml_worst_pct", 0.001, 1.0),
    ("replicated: 10 of 55 holdout", "ho_ml_ce", 0.5, 1.0),
    # claim 7, supplemental minimum-load screen
    ("all 300 sampled feeders**, floor", "sup_pop_n", 0.5, 1.0),
    ("**1.231x**, median", "sup_pop_min", 0.001, 1.0),
    ("median 3.480x", "sup_pop_median", 0.001, 1.0),
    ("reached **1.025x** and no", "sup_hunt_min", 0.001, 1.0),
    ("permissive on 23 of 82 feeders**", "sup_feeder_fixed", 0.5, 1.0),
    ("up to 1.57% light-load headroom", "sup_fail_headroom_max_pct", 0.01, 1.0),
    ("(median multiplier 0.774)", "sup_section_factor_median", 0.001, 1.0),
    ("failures fall to **16 of 82**", "sup_sec_fixed", 0.5, 1.0),
    # claim 6, capacitor banks
    ("moves by **under 1%**", "cap_voltage_effect_pct", 1.0, 1.0),
    ("costs a median 39% of hosting", "cap_fixed_loss_pct", 0.5, 1.0),
    ("produced 6 counterexamples among 82", "cap_ce", 0.5, 1.0),
    ("among 82 validly configured", "cap_scored", 0.5, 1.0),
    ("**8 of 90** were excluded", "cap_misapplied", 0.5, 1.0),
    ("had under 0.8% voltage headroom", "cap_ce_headroom_max_pct", 0.05, 1.0),
    ("| none | 82 | 6 |", "cap_scored", 0.5, 1.0),
    ("setpoints of 1.038 pu and above", "cap_ce_ltc_min", 0.0006, 1.0),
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


PREREG_CLAIMS = [
    ("0 Fast Track counterexamples among 39", "ho_p1_violators", 0.5, 1.0),
    ("counterexamples among 39 feeders", "ho_p1_tested", 0.5, 1.0),
    ("counterexample had 0.442%", "ho_ft_worst_pct", 0.001, 1.0),
    ("0 per-section minimum-load counterexamples among 31", "ho_p2_violators", 0.5, 1.0),
    ("counterexamples among 31 feeders", "ho_p2_tested", 0.5, 1.0),
    ("counterexample had **1.459%**", "ho_ml_worst_pct", 0.001, 1.0),
    ("| 10 minimum-load counterexamples against 5", "ho_ml_ce", 0.5, 1.0),
    ("counterexamples against 5 for Fast Track", "ho_ft_ce", 0.5, 1.0),
    ("5 excluded by the misapplied-bank gate", "ho_misapplied", 0.5, 1.0),
    ("pre-specified; 55 scored", "ho_scored", 0.5, 1.0),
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


def _table_rows(text: str, header: str) -> dict[str, tuple[int, int]]:
    """Rows of the markdown table whose header line contains `header`.

    Scoped to one table: FINDINGS.md holds several three-column tables whose
    first column repeats ("none"), so reading every matching row in the file
    would let one table silently overwrite another.
    """
    lines = text.splitlines()
    try:
        i = next(k for k, ln in enumerate(lines) if ln.startswith("|") and header in ln)
    except StopIteration:
        return {}
    out = {}
    for ln in lines[i + 2:]:
        m = re.match(r"^\|\s*(none|[\d.]+%)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*$", ln)
        if not m:
            break
        out[m.group(1)] = (int(m.group(2)), int(m.group(3)))
    return out


def _check_table(text, header, expected, label):
    out, seen = [], _table_rows(text, header)
    for margin, want in expected.items():
        want = (int(want[0]), int(want[1]))
        if margin not in seen:
            out.append(f"{label}: missing the {margin!r} row")
        elif seen[margin] != want:
            out.append(f"{label} {margin}: says {seen[margin]}, code says {want}")
    return out


def check_margin_table(text: str, vals: dict) -> list[str]:
    """Check every cell of both headroom-margin tables in FINDINGS.md.

    Prose quoting reads the first number in a quote, which cannot check a
    table row holding three numbers, so the tables are parsed instead.
    """
    out = []
    if "cap_scored" in vals:
        out += _check_table(text, "| Counterexamples |", {
            "none": (vals["cap_scored"], vals["cap_ce"]),
            "0.25%": (vals["cap_valid_25"], vals["cap_margin_25"]),
            "0.5%": (vals["cap_valid_50"], vals["cap_margin_50"]),
            "1%": (vals["cap_valid_100"], vals["cap_margin_100"]),
        }, "FINDINGS capacitor margin table")
    if "sup_scored" in vals:
        out += _check_table(text, "| Permissive, per section |", {
            "none": (vals["sup_scored"], vals["sup_sec_fixed"]),
            "0.5%": (vals["sup_valid_50"], vals["sup_sec_50"]),
            "1%": (vals["sup_valid_100"], vals["sup_sec_100"]),
            "1.5%": (vals["sup_valid_150"], vals["sup_sec_150"]),
        }, "FINDINGS supplemental margin table")
    return out


SECTIONALIZER_LABELS = {
    "none": "none",
    "one at 1/2": "1@0.50",
    "one at 2/3": "1@0.67",
    "two at 1/3 and 2/3": "2@0.33,0.67",
    "three at 1/4, 1/2, 3/4": "3@0.25,0.50,0.75",
    "one at 0.90": "1@0.90",
}


def check_sectionalizer_table(text: str, vals: dict) -> list[str]:
    """Check every cell of claim 7's sectionalizer table against the results file.

    Scoped to its own header; its first column holds device arrangements, not
    margins, so the margin-table parser cannot read it.
    """
    if "sect_table" not in vals:
        return []
    lines = text.splitlines()
    try:
        i = next(k for k, ln in enumerate(lines) if ln.startswith("| Sectionalizers |"))
    except StopIteration:
        return ["FINDINGS sectionalizer table is missing"]
    seen = {}
    for ln in lines[i + 2:]:
        m = re.match(r"^\|\s*([^|]+?)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*$", ln)
        if not m:
            break
        seen[m.group(1)] = (int(m.group(2)), int(m.group(3)))
    out = []
    for label, config in SECTIONALIZER_LABELS.items():
        want = (vals["sect_table"][("original", config)], vals["sect_table"][("holdout", config)])
        if label not in seen:
            out.append(f"FINDINGS sectionalizer table: missing row {label!r}")
        elif seen[label] != want:
            out.append(f"FINDINGS sectionalizer table {label}: says {seen[label]}, code says {want}")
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
            if required not in " ".join(text.split()).lower():  # wrap-tolerant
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

    if (ROOT / "docs" / "PREREGISTRATION.md").exists() and "ho_scored" in vals:

        failures += check_document(ROOT / "docs" / "PREREGISTRATION.md", PREREG_CLAIMS, vals, "PREREGISTRATION")

    failures += check_margin_table((ROOT / "FINDINGS.md").read_text(), vals)

    failures += check_sectionalizer_table((ROOT / "FINDINGS.md").read_text(), vals)

    if failures:
        print(f"{len(failures)} claim(s) drifted:\n")
        for f in failures:
            print(f"  - {f}")
        return 1

    print(f"all {len(CLAIMS)} README and {len(FINDINGS_CLAIMS)} FINDINGS claims match the code")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
