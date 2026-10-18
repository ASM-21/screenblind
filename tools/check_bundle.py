"""Checks that span the bundle rather than one study.

    python tools/check_bundle.py

Each study guards its own README and FINDINGS. Nothing guarded the root
README, the study-level CITATION files, or the license statements, and three
errors survived there: the root README still said "13 balancing authorities"
after the atlas corrected it everywhere else, called two studies MIT-licensed
when every license file is Apache-2.0, and every study's CITATION.cff pointed
at a standalone repository that does not exist. This closes those gaps.

1. Every figure the root README quotes is recomputed by the owning study's own
   guard, imported rather than re-implemented, so the root can only restate
   numbers a study already defends.
2. Licenses agree: every LICENSE file is Apache-2.0, every pyproject.toml and
   CITATION.cff says so, and no prose names another license for this code.
3. Every CITATION.cff points into this repository and carries the ORCID.
4. Phrasings retired by a correction stay retired in every document.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDIES = ("hc-sweep", "carbon-signal-atlas", "tariff-explorer")
REPO_URL = "https://github.com/ASM-21/grid-lab-audits"
ORCID = "0009-0004-8758-2687"
NUMBER = re.compile(r"-?\d[\d,]*\.?\d*")

# (quote in the root README, study, value key or callable, mode, tolerance)
#   mode "eq": the first number in the quote is within tolerance of the value
#   mode "lt": the value is strictly below the first number in the quote
ROOT_CLAIMS = [
    ("Across 300 randomly sampled feeders", "hc-sweep", "n_total", "eq", 0.5),
    ("by a median of 8x", "hc-sweep", "ratio_median", "eq", 0.5),
    ("never less than 2.3x", "hc-sweep", "ratio_min", "eq", 0.05),
    ("worst case reached 1.4x", "hc-sweep", "hunt_min_ratio", "eq", 0.05),
    ("under 1% light-load voltage headroom", "hc-sweep", "cap_ce_headroom_max_pct", "lt", None),
    ("search found one at 0.68x", "hc-sweep", "site_hunt_min", "eq", 0.005),
    ("fails on 11 of the 12 feeders that need", "hc-sweep", "dev_needs_fail", "eq", 0.5),
    ("re-walked all 1,640 stored results", "hc-sweep", "audit_n", "eq", 0.5),
    ("lowest 3.96x on primary voltages", "hc-sweep", "e_p12_min_ratio", "eq", 0.005),
    ("in 11 of 13 grid regions", "carbon-signal-atlas", "n_worse", "eq", 0.5),
    ("(r = -0.40)", "carbon-signal-atlas", "corr_vs_clean_share", "eq", 0.005),
    ("(r = -0.91)", "carbon-signal-atlas", "corr_vs_signal_shape", "eq", 0.005),
    ("$772/yr on identical hardware", "tariff-explorer", "regime_spread", "eq", 0.5),
    ("between $192 and", "tariff-explorer", "trueup_retail_bill", "eq", 0.5),
    ("and $964 a year", "tariff-explorer", "net_billing_bill", "eq", 0.5),
    ("would take 94% of", "tariff-explorer", "breakeven_pct_of_retail", "eq", 0.5),
    ("a ~4.5c/kWh avoided cost", "tariff-explorer",
     lambda v: 100 * v["breakeven_export"] / v["breakeven_vs_avoided"], "eq", 0.05),
]

RETIRED = {
    "13 balancing authorities": "the atlas's 13 regions include ENTSO-E bidding zones and a NEM region",
    "FERC Fast Track": "the screen is the SGIP Fast Track screen; FERC governs it only at transmission level",
}
OTHER_LICENSES = re.compile(r"\b(MIT|GPL|LGPL|AGPL|MPL)\b")


def study_values(study: str) -> dict:
    path = ROOT / study / "tools" / "check_claims.py"
    spec = importlib.util.spec_from_file_location(f"guard_{study.replace('-', '_')}", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod.compute()


def check_root_readme(text: str | None = None, values: dict | None = None) -> list[str]:
    text = (ROOT / "README.md").read_text() if text is None else text
    flat = " ".join(text.split())
    values = {s: study_values(s) for s in STUDIES} if values is None else values
    out = []
    for quote, study, key, mode, tol in ROOT_CLAIMS:
        if quote not in flat:
            out.append(f"root README no longer contains {quote!r}")
            continue
        if flat.count(quote) > 1:
            out.append(f"root README quotes {quote!r} more than once")
            continue
        actual = float(key(values[study]) if callable(key) else values[study][key])
        claimed = float(NUMBER.findall(quote)[0].replace(",", ""))
        if mode == "eq" and abs(claimed - actual) > tol:
            out.append(f"root README says {claimed} for {study}, its guard computes {actual:.4f}")
        if mode == "lt" and not actual < claimed:
            out.append(f"root README says under {claimed} for {study}, its guard computes {actual:.4f}")
    return out


def documents():
    for path in ROOT.rglob("*"):
        if ".git" in path.parts or "egg-info" in str(path):
            continue
        if path.suffix in (".md", ".cff", ".toml") and path.is_file():
            yield path


def check_licenses() -> list[str]:
    out = []
    for lic in [ROOT / "LICENSE", *(ROOT / s / "LICENSE" for s in STUDIES)]:
        if not lic.exists() or "Apache License" not in lic.read_text()[:200]:
            out.append(f"{lic.relative_to(ROOT)} is missing or not Apache-2.0")
    for s in STUDIES:
        py = (ROOT / s / "pyproject.toml").read_text()
        if 'license = "Apache-2.0"' not in py:
            out.append(f"{s}/pyproject.toml does not declare Apache-2.0")
        # The package and its citation must name the same version.
        pv = re.search(r'^version = "([^"]+)"', py, re.M)
        cv = re.search(r'^version: "([^"]+)"', (ROOT / s / "CITATION.cff").read_text(), re.M)
        if not pv or not cv or pv.group(1) != cv.group(1):
            out.append(f"{s}: pyproject version {pv and pv.group(1)} != CITATION version {cv and cv.group(1)}")
    for path in documents():
        for ln in path.read_text().splitlines():
            if OTHER_LICENSES.search(ln):
                out.append(f"{path.relative_to(ROOT)} names another license: {ln.strip()[:70]!r}")
    return out


def urls_ok(pyproject: str) -> bool:
    urls = re.findall(r'^(?:Homepage|Repository)\s*=\s*"([^"]+)"', pyproject, re.M)
    return len(urls) == 2 and all(u.startswith(REPO_URL) for u in urls)


def check_citations() -> list[str]:
    out = []
    # Package metadata is what PyPI and pip show: it must not point at a
    # standalone repository that does not exist (it did, for every study).
    for s in STUDIES:
        if not urls_ok((ROOT / s / "pyproject.toml").read_text()):
            out.append(f"{s}/pyproject.toml project.urls do not point into {REPO_URL}")
    for path in [ROOT / "CITATION.cff", *(ROOT / s / "CITATION.cff" for s in STUDIES)]:
        text = path.read_text()
        m = re.search(r'repository-code:\s*"([^"]+)"', text)
        if not m or not m.group(1).startswith(REPO_URL):
            out.append(f"{path.relative_to(ROOT)} repository-code does not point into {REPO_URL}")
        if ORCID not in text:
            out.append(f"{path.relative_to(ROOT)} is missing the ORCID")
        if "license: Apache-2.0" not in text:
            out.append(f"{path.relative_to(ROOT)} does not say license: Apache-2.0")
    return out


def retired_hits(text: str) -> list[str]:
    flat = " ".join(text.split())
    return [p for p in RETIRED if p in flat]


def license_hits(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if OTHER_LICENSES.search(ln)]


def check_retired() -> list[str]:
    out = []
    for path in documents():
        flat = " ".join(path.read_text().split())
        for phrase, why in RETIRED.items():
            # A document may quote a retired phrase to record the correction,
            # as the atlas LITERATURE.md does; only that file is exempt.
            if phrase in flat and not (phrase == "13 balancing authorities"
                                       and path == ROOT / "carbon-signal-atlas" / "LITERATURE.md"):
                out.append(f"{path.relative_to(ROOT)} uses retired phrasing {phrase!r}: {why}")
    return out


def self_test() -> list[str]:
    """Each check must be able to fail. Feed it broken text and require it to."""
    values = {s: study_values(s) for s in STUDIES}
    # Mutate whitespace-normalised text, which is what every check reads: a
    # substitution on raw text silently misses a phrase that wraps across a
    # line break, and the self-test would then pass without testing anything.
    good = " ".join((ROOT / "README.md").read_text().split())
    out = []
    if check_root_readme(good, values):
        out.append("self-test: the committed README should pass")
    cases = {
        "a drifted figure": good.replace("never less than 2.3x", "never less than 2.9x"),
        "a false upper bound": good.replace("under 1% light-load", "under 0.5% light-load"),
        "a deleted quote": good.replace("(r = -0.91)", "(r = -0.9)"),
        "a duplicated quote": good + "\nAgain: (r = -0.40).\n",
    }
    for name, text in cases.items():
        if text == good:
            out.append(f"self-test: the {name} case did not change the text; its anchor is stale")
            continue
        if not check_root_readme(text, values):
            out.append(f"self-test: {name} was not caught")
    if not retired_hits(good + " across 13 balancing authorities"):
        out.append("self-test: a retired phrase was not caught")
    if not license_hits(good + "\nThis code is MIT licensed.\n"):
        out.append("self-test: a stray license was not caught")
    py = (ROOT / "hc-sweep" / "pyproject.toml").read_text()
    bad = py.replace(f"{REPO_URL}/tree/main/hc-sweep", "https://github.com/ASM-21/hc-sweep")
    if bad == py or urls_ok(bad) or not urls_ok(py):
        out.append("self-test: a package URL outside the repository was not caught")
    return out


def main() -> int:
    if "--self-test" in sys.argv:
        failures = self_test()
        if failures:
            print("\n".join(failures))
            return 1
        print("bundle guard self-test: every check fails when it should")
        return 0
    failures = check_root_readme() + check_licenses() + check_citations() + check_retired()
    if failures:
        print(f"{len(failures)} bundle check(s) failed:\n")
        for f in failures:
            print(f"  - {f}")
        return 1
    print(f"bundle: {len(ROOT_CLAIMS)} root README figures match their studies; licenses, "
          f"citations and retired phrasings consistent")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
