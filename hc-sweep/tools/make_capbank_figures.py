"""Capacitor-bank figure. Run: python tools/make_capbank_figures.py"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FIGDIR = ROOT / "figures"
plt.style.use("seaborn-v0_8-whitegrid")
INK, MUTED, BAD, OK_C, VC = "#222", "#777", "#B4432E", "#2E6F8E", "#999999"


def _clean(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def fig_supplemental() -> None:
    """Minimum-load screen (supplemental review) against Fast Track, same feeders."""
    s = pd.read_csv(ROOT / "supplemental_capbank.csv")
    cb = pd.read_csv(ROOT / "capbank_sweep.csv")
    ok = s[~s.misapplied_fixed.astype(bool)]
    okc = cb[~cb.misapplied_fixed.astype(bool)]
    n = len(ok)

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.3))
    ax = axes[0]
    bad = ok.ml_sec_fixed < 1.0
    ax.scatter(100 * ok.headroom_fixed_pu, ok.ml_sec_base, s=30, color=VC,
               alpha=0.8, edgecolor="none", label="no bank")
    ax.scatter(100 * ok.headroom_fixed_pu[~bad], ok.ml_sec_fixed[~bad], s=40,
               color=OK_C, alpha=0.85, edgecolor="none", label="fixed bank, screen holds")
    ax.scatter(100 * ok.headroom_fixed_pu[bad], ok.ml_sec_fixed[bad], s=66,
               color=BAD, edgecolor=INK, zorder=3, label="fixed bank, screen permissive")
    ax.axhline(1.0, color=INK, lw=1.4)
    ax.set_xlabel("Light-load voltage headroom left by the fixed bank (%)", fontsize=10.5)
    ax.set_ylabel("Hosting capacity / minimum-load allowance (per section)", fontsize=10.5)
    ax.set_title("Supplemental review's screen, read per line section",
                 fontsize=11.5, fontweight="bold")
    ax.legend(frameon=False, fontsize=8.5, loc="upper right")
    _clean(ax)

    ax = axes[1]
    labels = ["Fast Track\n15% of peak", "Min-load screen\nper feeder",
              "Min-load screen\nper section"]
    fixed = [int((okc.ratio_fixed < 1).sum()), int((ok.ml_fixed < 1).sum()),
             int((ok.ml_sec_fixed < 1).sum())]
    nobank = [int((okc.ratio_base < 1).sum()), int((ok.ml_base < 1).sum()),
              int((ok.ml_sec_base < 1).sum())]
    x = np.arange(3)
    gray = ax.bar(x - 0.19, nobank, 0.38, color=VC, label="no bank or voltage-controlled")
    for b, v in zip(gray, nobank):
        # Zero-height bars are invisible; label them so "none" is not read as "missing".
        ax.text(b.get_x() + b.get_width() / 2, v + 0.4, f"{v}", ha="center",
                fontsize=9.5, color=MUTED)
    bars = ax.bar(x + 0.19, fixed, 0.38, color=BAD, label="fixed or time-clocked bank")
    for b, v in zip(bars, fixed):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.4, f"{v} of {n}", ha="center",
                fontsize=9.5)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.5)
    ax.set_ylabel("Feeders where the screen is permissive", fontsize=10.5)
    ax.set_title("The screen behind Fast Track is the fragile one",
                 fontsize=11.5, fontweight="bold")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "10_supplemental.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    d = pd.read_csv(ROOT / "capbank_sweep.csv")
    ok = d[~d.misapplied_fixed.astype(bool)].copy()
    ce = ok.ratio_fixed < 1.0

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.3))

    ax = axes[0]
    x = 100 * ok.headroom_fixed_pu
    ax.scatter(x[~ce], ok.ratio_fixed[~ce], s=42, color=OK_C, alpha=0.8,
               edgecolor="none", label=f"screen conservative (n={int((~ce).sum())})")
    ax.scatter(x[ce], ok.ratio_fixed[ce], s=70, color=BAD, edgecolor=INK,
               zorder=3, label=f"screen permissive (n={int(ce.sum())})")
    ax.axhline(1.0, color=INK, lw=1.4)
    ax.axvline(1.0, color=MUTED, ls="--", lw=1.4)
    ax.text(1.06, ax.get_ylim()[1] * 0.92, "1% planning margin", fontsize=9,
            color=MUTED)
    ax.set_xlabel("Light-load voltage headroom left by the fixed bank, no solar (%)",
                  fontsize=10.5)
    ax.set_ylabel("Hosting capacity / 15% allowance, fixed bank", fontsize=10.5)
    ax.set_title("Every counterexample sits where the bank leaves\nunder 1% headroom",
                 fontsize=11.5, fontweight="bold")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    _clean(ax)

    ax = axes[1]
    fixed = (ok.ratio_fixed / ok.ratio_base).to_numpy()
    volt = (d.ratio_voltage / d.ratio_base).to_numpy()
    bins = np.linspace(0, 1.05, 22)
    ax.hist(fixed, bins=bins, color=BAD, alpha=0.8, label="fixed or time-clocked bank")
    ax.hist(volt, bins=bins, color=VC, alpha=0.9, label="voltage-controlled bank")
    ax.axvline(np.median(fixed), color=INK, ls="--", lw=1.4)
    ax.text(np.median(fixed) - 0.02, ax.get_ylim()[1] * 0.85,
            f"median {np.median(fixed):.2f}", fontsize=9, ha="right")
    ax.set_xlabel("Hosting capacity with bank / without", fontsize=10.5)
    ax.set_ylabel("Feeders", fontsize=10.5)
    ax.set_title("Voltage control removes the effect;\na fixed bank costs a median 39%",
                 fontsize=11.5, fontweight="bold")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    _clean(ax)

    fig.tight_layout()
    FIGDIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIGDIR / "09_capbank.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    fig_supplemental()
    print(f"ok  scored {len(ok)}  counterexamples {int(ce.sum())}  "
          f"median fixed/base {np.median(fixed):.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
