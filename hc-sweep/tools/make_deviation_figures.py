"""Claim 9 figure. Run: python tools/make_deviation_figures.py"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[1]
FIGDIR = ROOT / "figures"
plt.style.use("seaborn-v0_8-whitegrid")
INK, MUTED, BAD, OK_C, VC = "#222", "#777", "#B4432E", "#2E6F8E", "#999999"


def _clean(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def main() -> int:
    dv = pd.read_csv(ROOT / "deviation_sweep.csv")
    reg = dv[dv["sample"] == "regulated"]
    c1 = dv[dv["sample"] == "claim1"]
    needs = ~reg.feasible_without_regulator.astype(bool)
    before = reg.bi_hosting_mw / reg.fast_track_mw
    after = np.minimum(reg.bi_hosting_mw, reg.regulator_dev_mw) / reg.fast_track_mw

    fig, axes = plt.subplots(1, 2, figsize=(13.0, 5.3), gridspec_kw={"width_ratios": [1.05, 1.0]})
    ax = axes[0]
    ax.scatter(before[~needs], after[~needs], s=34, color=OK_C, alpha=0.85, edgecolor="none",
               label=f"could do without the regulator ({int((~needs).sum())})")
    ax.scatter(before[needs], after[needs], s=60, color=BAD, edgecolor=INK, zorder=3,
               label=f"needs it to serve peak load ({int(needs.sum())})")
    lim = (0.3, 40)
    ax.plot(lim, lim, color=MUTED, lw=1, ls=":")
    ax.text(18, 23, "no change", color=MUTED, fontsize=8.5, rotation=38)
    ax.axhline(1.0, color=INK, lw=1.4)
    ax.text(0.03, 0.80, "below the 1x line the 15% screen admits more\n"
            "than the regulator's band allows", transform=ax.transAxes, fontsize=8.5,
            color=BAD, va="top")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(*lim)
    ax.set_ylim(*lim)
    fmt = FuncFormatter(lambda v, _: f"{v:g}x")
    ax.xaxis.set_major_formatter(fmt)
    ax.yaxis.set_major_formatter(fmt)
    ax.set_xlabel("Overvoltage and thermal limits only (claim 5): hosting / 15% allowance",
                  fontsize=10)
    ax.set_ylabel("Also counting regulator deviation: hosting / 15% allowance", fontsize=10)
    ax.set_title("Counting the regulator's own band moves every\nregulated feeder down",
                 fontsize=11.5, fontweight="bold")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    _clean(ax)

    ax = axes[1]
    plain = reg[~needs]
    plain_ratio = np.minimum(plain.plain_hosting_mw, plain.plain_primary_dev_mw) / plain.fast_track_mw
    c1_ratio = np.minimum(c1.c1_hosting_mw, c1.c1_primary_dev_mw) / c1.c1_fast_track_mw
    groups = [
        ("Needs its regulator", int((after[needs] < 1).sum()), int(needs.sum()), BAD),
        ("Regulator not needed", int((after[~needs] < 1).sum()), int((~needs).sum()), OK_C),
        ("Same feeders,\nregulator removed", int((plain_ratio < 1).sum()), len(plain), VC),
        ("Claim 1 feeders,\nno regulator", int((c1_ratio < 1).sum()), len(c1), VC),
    ]
    x = np.arange(len(groups))
    for xi, (label, k, n, color) in zip(x, groups):
        ax.bar(xi, 100 * k / n, 0.62, color=color)
        ax.text(xi, 100 * k / n + 2, f"{k} of {n}", ha="center", fontsize=10)
    ax.set_xticks(x)
    ax.set_xticklabels([g[0] for g in groups], fontsize=9.5)
    ax.set_ylim(0, 108)
    ax.set_ylabel("Feeders where the screen is permissive (%)", fontsize=10)
    ax.set_title("Failures follow the need for a regulator,\nnot the regulator alone",
                 fontsize=11.5, fontweight="bold")
    _clean(ax)
    ax.grid(axis="x", visible=False)
    fig.tight_layout()
    fig.savefig(FIGDIR / "13_deviation.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("wrote 13_deviation.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
