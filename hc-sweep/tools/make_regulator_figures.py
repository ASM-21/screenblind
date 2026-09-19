"""Regulator figures. Run: python tools/make_regulator_figures.py"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
FIGDIR = ROOT / "figures"

plt.style.use("seaborn-v0_8-whitegrid")
INK, MUTED = "#222", "#777"
BI_C, LK_C, UN_C, RES_C = "#2E6F8E", "#D99441", "#999999", "#4C7A4C"


def _clean(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def fig_survives(d, u):
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    rng = np.random.default_rng(1)
    series = [
        ("unregulated\n(n=%d)" % len(u), u.ratio, UN_C),
        ("regulator,\nbidirectional", d.bi_ratio, BI_C),
        ("regulator,\nlocked", d.lk_ratio, LK_C),
    ]
    ceiling = 25.0
    for i, (label, vals, color) in enumerate(series):
        x = i + rng.uniform(-0.17, 0.17, len(vals))
        ax.scatter(x, vals.clip(upper=ceiling), s=34, color=color, alpha=0.7,
                   edgecolor="none")
        ax.plot([i - 0.3, i + 0.3], [vals.median()] * 2, color=INK, lw=2.4)
        ax.text(i + 0.34, vals.median(), f"med {vals.median():.1f}x",
                fontsize=9, va="center", color=INK)
        ax.text(i, -1.4, f"min {vals.min():.2f}x", fontsize=9.5,
                ha="center", color=color, fontweight="bold")

    ax.axhline(1.0, color=INK, lw=1.6)
    ax.text(-0.42, 1.9, "a counterexample would\nfall below this line",
            fontsize=9, color=MUTED)
    ax.set_xticks(range(len(series)))
    ax.set_xticklabels([s[0] for s in series], fontsize=10)
    ax.set_ylim(-2.2, ceiling + 1)
    ax.set_ylabel("Hosting capacity \u00f7 Fast Track allowance", fontsize=11)
    ax.set_title(
        "Adding the device that makes long feeders buildable does not produce "
        "a counterexample\nThe screen stays conservative under both regulator "
        "control modes",
        fontsize=12.5, fontweight="bold",
    )
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "07_regulator_survives.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_sample_bias(d):
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.2))

    ax = axes[0]
    rescued = d[~d.feasible_without_regulator]
    kept = d[d.feasible_without_regulator]
    bins = np.linspace(d.length_km.min(), d.length_km.max(), 14)
    ax.hist([kept.length_km, rescued.length_km], bins=bins, stacked=True,
            color=[UN_C, RES_C], edgecolor="white",
            label=[f"feasible without a regulator (n={len(kept)})",
                   f"only feasible with one (n={len(rescued)})"])
    ax.axvline(kept.length_km.median(), color=UN_C, ls="--", lw=1.6)
    ax.axvline(rescued.length_km.median(), color=RES_C, ls="--", lw=1.6)
    ax.set_xlabel("Trunk length (km)", fontsize=10.5)
    ax.set_ylabel("Feeders", fontsize=10.5)
    ax.set_title(
        f"Regulators add back longer feeders\n"
        f"median {rescued.length_km.median():.1f} km vs "
        f"{kept.length_km.median():.1f} km",
        fontsize=11, fontweight="bold")
    ax.legend(frameon=False, fontsize=8.5)
    _clean(ax)

    ax = axes[1]
    q = (d.lk_hosting_mw / d.bi_hosting_mw).sort_values().to_numpy()
    ax.plot(np.arange(len(q)), q, lw=2.4, color=LK_C)
    ax.axhline(1.0, color=INK, lw=1.3)
    ax.axhline(np.median(q), color=MUTED, ls="--", lw=1.4)
    ax.text(len(q) * 0.5, np.median(q) + 0.02,
            f"median {np.median(q):.2f}: a unidirectional regulator\n"
            f"costs {100 * (1 - np.median(q)):.0f}% of hosting capacity",
            fontsize=9.5, color=INK, ha="center")
    ax.set_xlabel("Feeders, sorted", fontsize=10.5)
    ax.set_ylabel("Locked \u00f7 bidirectional hosting capacity", fontsize=10.5)
    ax.set_ylim(0, 1.08)
    ax.set_title("The price of no reverse-flow detection",
                 fontsize=11, fontweight="bold")
    _clean(ax)

    fig.tight_layout()
    fig.savefig(FIGDIR / "08_regulator_sample_bias.png", dpi=150,
                bbox_inches="tight")
    plt.close(fig)


def main():
    FIGDIR.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(ROOT / "regulator_sweep.csv")
    u = pd.read_csv(ROOT / "sweep_regulated.csv")
    fig_survives(d, u)
    fig_sample_bias(d)
    q = d.lk_hosting_mw / d.bi_hosting_mw
    print(f"ok  n={len(d)}  bi min {d.bi_ratio.min():.2f}  lk min {d.lk_ratio.min():.2f}  "
          f"rescued {int((~d.feasible_without_regulator).sum())}  "
          f"locked cost median {100 * (1 - q.median()):.0f}%")


if __name__ == "__main__":
    raise SystemExit(main())
