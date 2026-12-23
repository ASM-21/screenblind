"""Regenerate every number the README quotes and check the prose against it.

The third of three. `carbon-signal-atlas` needed one after a README claim
quietly stopped being true when its sample grew, and nothing failed because the
claim lived only in prose. `hc-sweep` got one for the same reason. This repo
quoted a dozen figures with nothing checking them, which is the same exposure.

    python tools/check_claims.py           # verify
    python tools/check_claims.py --emit    # print current values
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tarifflab.billing import Regime, annual_bill  # noqa: E402
from tarifflab.scenarios import (  # noqa: E402
    breakeven_export_rate,
    demand_decomposition,
    load_case,
    regime_sweep,
    storage_sweep,
)

README = ROOT / "README.md"

# The maintainer's employer is never written in this repository, not even in
# the guard below. It is recognised by the SHA-256 of its upper-cased short
# name, as tools/check_employer.py at the repo root does; that script's
# --self-test checks this function against the real name, built at runtime.
EMPLOYER_SHA256 = os.environ.get(
    "CHECK_EMPLOYER_SHA256",
    "cd23052ed4265b148e1d8c14f842d150d348fcd3a52ee838872651cc8ad8520c")
_POSSESSIVE_ACTUAL = re.compile(r"\b([A-Za-z]{2,6})['\u2019]s actual\b", re.IGNORECASE)


def _is_employer(word: str) -> bool:
    return hashlib.sha256(word.upper().encode()).hexdigest() == EMPLOYER_SHA256


def employer_overclaim(line: str) -> bool:
    """True if the line presents the fixtures as the employer's actual rates."""
    return any(_is_employer(m.group(1)) for m in _POSSESSIVE_ACTUAL.finditer(line))


def _redact(line: str) -> str:
    return re.sub(r"\b[A-Za-z]{2,6}\b", lambda m: "<employer>" if _is_employer(m.group(0)) else m.group(0), line)


def compute() -> dict:
    res_site, res_flat = load_case("residential", "rate_res_flat.json")
    com_site, com_rate = load_case("commercial", "rate_gs_demand.json")

    sweep = regime_sweep(res_site, res_flat)
    at100 = sweep[sweep.offset == 1.0].set_index("regime")

    # The README quotes the 150% case explicitly, which is outside the default
    # offset grid, so it is requested rather than read off the nearest column.
    dec = demand_decomposition(com_site, com_rate, offsets=(1.0, 1.25, 1.5))
    d100 = dec[dec.offset == 1.0].iloc[0]
    d150 = dec[dec.offset == 1.5].iloc[0]

    storage = storage_sweep(com_site, com_rate).set_index("power_kw")
    breakeven = breakeven_export_rate(res_site, res_flat, offset=1.0)
    retail = res_flat.blended_energy_rate()

    pv = com_site.pv_kwh(com_site.pv_kw_for_offset(1.0))
    net = com_site.load_kwh - pv
    import numpy as np
    import pandas as pd

    frame = pd.DataFrame(
        {"net": np.clip(net, 0, None), "pv": pv}, index=com_site.index
    )
    nameplate = com_site.pv_kw_for_offset(1.0)
    peak_pv_frac = [
        frame.loc[g["net"].idxmax(), "pv"] / nameplate
        for _, g in frame.groupby(frame.index.month)
    ]


    # Netting-period versus export-price decomposition (levers.py).
    from tarifflab.levers import decompose as _decompose, lever_table as _lever_table
    _, res_tou = load_case("residential", "rate_res_tou.json")
    flat_t = _lever_table(res_site, res_flat)
    tou_t = _lever_table(res_site, res_tou)
    both = pd.concat([flat_t, tou_t])
    out_levers = {
        "lever_ca_min": both["netting_over_ca"].min(),
        "lever_ca_max": both["netting_over_ca"].max(),
        "lever_ca_closed_form": _decompose(res_site, res_flat, 0.5).as_dict()["netting_over_ca"],
        "lever_nv_closed_form": _decompose(res_site, res_flat, 0.5).as_dict()["netting_over_nv"],
        "lever_nv_flip": _decompose(res_site, res_flat, 1.25).as_dict()["netting_over_nv"],
        "lever_nv_wins": int(both["netting_dominates_nv"].sum()),
    }
    # Tier descent (FINDINGS claim 6).
    from tarifflab.billing import Regime as _R
    from tarifflab.rates import load_rate as _load_rate
    from tarifflab.tierdescent import months_in_top_block, premium_table, rates_summary
    _tiered = _load_rate(ROOT / "fixtures" / "rate_res_tiered.json", price_to_compare=0.095)
    _td = premium_table(res_site, _tiered)
    _ann = _td[_td.regime == "annual_trueup_ptc"].set_index("offset")
    _nb = _td[_td.regime == "net_billing"].set_index("offset")
    out_tiers = {
        "td_first_kwh_value": float(_ann.loc[0.1, "value_per_pv_kwh_tiered"]),
        "td_flat_rate": float(rates_summary(res_site, _tiered)["flat_equivalent_rate"]),
        "td_first_premium_pct": float(_ann.loc[0.1, "premium_pct"]),
        "td_netting_peak": float(_ann["premium"].max()),
        "td_netting_full_pct": float(_ann.loc[1.0, "premium_pct"]),
        "td_netbilling_full": float(_nb.loc[1.0, "premium"]),
        "td_netbilling_full_pct": float(_nb.loc[1.0, "premium_pct"]),
        "td_threshold": float(_tiered.energy_tiers[0][0].max_kwh),
        "td_winter_months": months_in_top_block(res_site, _tiered, 1.0, _R.NET_BILLING),
    }

    return {**out_levers, **out_tiers,
        "net_billing_bill": at100.loc["net_billing", "total"],
        "trueup_retail_bill": at100.loc["annual_trueup_retail", "total"],
        "trueup_ptc_bill": at100.loc["annual_trueup_ptc", "total"],
        "monthly_expire_bill": at100.loc["monthly_expire", "total"],
        "regime_spread": at100.loc["net_billing", "total"]
        - at100.loc["annual_trueup_retail", "total"],
        "net_billing_savings_pct": at100.loc["net_billing", "savings_pct"],
        "trueup_retail_savings_pct": at100.loc["annual_trueup_retail", "savings_pct"],
        "breakeven_export": breakeven,
        "blended_retail": retail,
        "breakeven_pct_of_retail": 100.0 * breakeven / retail,
        "breakeven_vs_avoided": breakeven / 0.045,
        "com_energy_cut": d100["energy_cut_pct"],
        "com_demand_cut": d100["demand_cut_pct"],
        "com_bill_cut": d100["bill_cut_pct"],
        "com_demand_cut_at_150": d150["demand_cut_pct"],
        "storage_10kw_cut": storage.loc[10.0, "demand_cut_pct"],
        "storage_50kw_cut": storage.loc[50.0, "demand_cut_pct"],
        # The battery's own contribution against the array's, and battery plus
        # array against the array alone. An earlier "seven times" quoted the
        # second while describing the first.
        "battery_vs_array": (storage.loc[10.0, "demand_cut_pct"] - d100["demand_cut_pct"])
        / d100["demand_cut_pct"],
        "combo_vs_array": storage.loc[10.0, "demand_cut_pct"] / d100["demand_cut_pct"],
        "max_peak_pv_frac_pct": 100.0 * max(peak_pv_frac),
        "n_months_under_2pct": sum(1 for f in peak_pv_frac if f < 0.02),
    }


# quoted text -> (key, tolerance, scale)
CLAIMS: list[tuple[str, str, float | None, float]] = [
    ("$0.244/kWh, the top-block rate", "td_first_kwh_value", 0.001, 1.0),
    ("$0.166/kWh flat", "td_flat_rate", 0.001, 1.0),
    ("in **9 of 10** against", "lever_nv_wins", 0.5, 1.0),
    ("$192 and", "trueup_retail_bill", 1.0, 1.0),
    ("$192 to", "trueup_retail_bill", 1.0, 1.0),
    ("$192 |", "trueup_retail_bill", 1.0, 1.0),
    ("$964**", "net_billing_bill", 1.0, 1.0),
    ("$964 a", "net_billing_bill", 1.0, 1.0),
    ("$964 |", "net_billing_bill", 1.0, 1.0),
    ("$772/yr**", "regime_spread", 1.0, 1.0),
    ("$772/yr spread**", "regime_spread", 1.0, 1.0),
    ("$249", "trueup_ptc_bill", 1.0, 1.0),
    ("$438", "monthly_expire_bill", 1.0, 1.0),
    ("50.3%", "net_billing_savings_pct", 0.1, 1.0),
    ("90.1%", "trueup_retail_savings_pct", 0.1, 1.0),
    ("94% of retail**, against", "breakeven_pct_of_retail", 1.0, 1.0),
    ("94% of retail**, versus", "breakeven_pct_of_retail", 1.0, 1.0),
    ("3.7x", "breakeven_vs_avoided", 0.1, 1.0),
    ("95.6%", "com_energy_cut", 0.1, 1.0),
    ("6.4%,", "com_demand_cut", 0.1, 1.0),
    ("6.4%**", "com_demand_cut", 0.1, 1.0),
    ("6.4% |", "com_demand_cut", 0.1, 1.0),
    ("6.4%\"", "com_demand_cut", 0.1, 1.0),
    ("75.8%", "com_bill_cut", 0.1, 1.0),
    ("7.1%", "com_demand_cut_at_150", 0.1, 1.0),
    ("44.3%", "storage_10kw_cut", 0.1, 1.0),
    ("86.5%", "storage_50kw_cut", 0.1, 1.0),
    ("adds 5.9 times the", "battery_vs_array", 0.05, 1.0),
    ("together they cut 6.9", "combo_vs_array", 0.05, 1.0),
]


FINDINGS_CLAIMS = [
    # claim 6, tier descent
    ("**$0.244 per kWh**", "td_first_kwh_value", 0.001, 1.0),
    ("$0.166 under the flat equivalent", "td_flat_rate", 0.001, 1.0),
    ("a premium of **47%**", "td_first_premium_pct", 0.6, 1.0),
    ("about **$130/yr**", "td_netting_peak", 1.0, 1.0),
    ("falls to **+1.4%**", "td_netting_full_pct", 0.06, 1.0),
    ("near **$165/yr**", "td_netbilling_full", 1.0, 1.0),
    ("still **+17.6%**", "td_netbilling_full_pct", 0.06, 1.0),
    ("the 600 kWh block threshold", "td_threshold", 0.5, 1.0),
    ("**3 winter months**", "td_winter_months", 0.5, 1.0),
    ("$192", "trueup_retail_bill", 1.0, 1.0),
    ("$964", "net_billing_bill", 1.0, 1.0),
    ("$772/yr", "regime_spread", 1.0, 1.0),
    ("$0.165/kWh", "breakeven_export", 0.001, 1.0),
    ("94% of retail", "breakeven_pct_of_retail", 1.0, 1.0),
    ("95.6%", "com_energy_cut", 0.1, 1.0),
    ("6.4%", "com_demand_cut", 0.1, 1.0),
    ("**2.2x", "lever_ca_min", 0.05, 1.0),
    ("3.7x**", "lever_ca_max", 0.05, 1.0),
    ("exactly 3.714", "lever_ca_closed_form", 0.001, 1.0),
    ("1.507", "lever_nv_closed_form", 0.001, 1.0),
    ("(ratio 0.976)", "lever_nv_flip", 0.001, 1.0),
    ("**9 of 10**", "lever_nv_wins", None, 1.0),
    # claim 5, rescoped
    ("cut to **44.3%**", "storage_10kw_cut", 0.1, 1.0),
    ("**5.9 times** the array's", "battery_vs_array", 0.05, 1.0),
    ("cut 6.9 times what", "combo_vs_array", 0.05, 1.0),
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
    ap.add_argument("--emit", action="store_true")
    args = ap.parse_args()

    vals = compute()
    if args.emit:
        for k, v in vals.items():
            print(f"{k:26s} {v if isinstance(v, int) else f'{v:.4f}'}")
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
            failures.append(f"README no longer contains {quoted!r} ({key})")
            continue
        if claims_text.count(quoted) > 1:
            failures.append(f"README quotes {quoted!r} {claims_text.count(quoted)} times; a drift in one copy would hide behind another. Quote enough surrounding text to make it unique ({key})")
            continue
        nums = re.findall(r"-?\d[\d,]*\.?\d*", quoted)
        claimed = float(nums[0].replace(",", ""))
        actual = float(vals[key]) * scale
        if abs(claimed - actual) > tol:
            failures.append(f"{key}: README says {claimed}, code says {actual:.4f}")

    body = [
        ln for ln in claims_text.splitlines()
        if not ln.lstrip().startswith(">") and not ln.lstrip().startswith("#")
    ]

    # The fixtures are synthetic. Presenting them as a real utility's rates
    # would be the headline error available to this repo, so it is guarded.
    OVERCLAIM = ("actual pa rates", "real pennsylvania rates", "proves", "guaranteed")
    for ln in body:
        for phrase in OVERCLAIM:
            if phrase in ln.lower():
                failures.append(f"overclaim {phrase!r}: {ln.strip()[:70]!r}")
        if employer_overclaim(ln):
            failures.append(f"overclaim \"<employer>'s actual\": {_redact(ln.strip())[:70]!r}")

    # The synthetic-fixture caveat must survive any future edit.
    for required in ("synthetic in their numbers", "not any specific utility"):
        if required not in " ".join(text.split()).lower():  # wrap-tolerant
            failures.append(f"README must keep the fixture caveat: {required!r}")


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
    for required in ("replicates", "Darghouth", "LITERATURE.md",):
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
