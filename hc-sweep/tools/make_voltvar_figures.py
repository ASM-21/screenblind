"""Volt-var audit figures. Run: python tools/make_voltvar_figures.py"""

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
VOLT_C, THERM_C, HL_C = "#2E6F8E", "#B4432E", "#4C7A4C"
TRACK2_VOLT, TRACK2_THERM = 2.41, 0.99


def _clean(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def fig_conditional(d):
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    rng = np.random.default_rng(0)

    # One voltage-limited feeder reaches 6.97x and would flatten everything
    # else against the baseline, so the axis is clipped and that point is drawn
    # at the ceiling with its true value labelled.
    ceiling = 3.0

    for i, (binding, color, label) in enumerate(
        [("voltage", VOLT_C, "voltage-limited"),
         ("thermal", THERM_C, "thermally limited")]
    ):
        sub = d[d.binding_base == binding]
        x = i + rng.uniform(-0.16, 0.16, len(sub))
        y = sub.uplift.clip(upper=ceiling)
        ax.scatter(x, y, s=52, color=color, alpha=0.75,
                   edgecolor="none", label=f"{label} (n={len(sub)})")
        for xi, actual in zip(x, sub.uplift):
            if actual > ceiling:
                ax.annotate(f"{actual:.1f}x", (xi, ceiling), xytext=(6, -2),
                            textcoords="offset points", fontsize=8.5,
                            color=color)
        ax.plot([i - 0.28, i + 0.28], [sub.uplift.median()] * 2,
                color=INK, lw=2.4)
        ax.set_ylim(0.85, ceiling + 0.12)
        ax.text(i + 0.33, sub.uplift.median(), f"median {sub.uplift.median():.2f}x",
                fontsize=9, va="center", color=INK)

    ax.axhline(1.0, color=INK, lw=1.5)
    ax.text(-0.45, 1.03, "no benefit", fontsize=9, color=MUTED)
    ax.axhline(TRACK2_VOLT, color=HL_C, ls=":", lw=1.6)
    ax.text(1.45, TRACK2_VOLT + 0.09, "track 2 reported 2.41x\n(95th percentile here)",
            fontsize=9, color=HL_C, ha="right")

    ax.set_xticks([0, 1])
    ax.set_xticklabels(["voltage-limited", "thermally limited"], fontsize=10.5)
    ax.set_ylabel("Hosting capacity with volt-var \u00f7 without", fontsize=11)
    ax.set_title(
        "Volt-var helps only where voltage binds, and mildly hurts where it does not\n"
        "90 feeders, no exceptions in either direction",
        fontsize=12.5, fontweight="bold",
    )
    ax.legend(frameon=False, fontsize=9.5, loc="upper left")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "05_voltvar_conditional.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_oversizing(o):
    fig, ax = plt.subplots(figsize=(10.5, 5.4))
    volt = o[o.binding_vv == "voltage"]
    therm = o[o.binding_vv == "thermal"]

    ax.plot(o.s_over_p, o.uplift, lw=2.4, color=INK, zorder=1)
    ax.scatter(volt.s_over_p, volt.uplift, s=95, color=VOLT_C, zorder=3,
               label="voltage still binding")
    ax.scatter(therm.s_over_p, therm.uplift, s=95, color=THERM_C, zorder=3,
               label="thermal now binding")

    ax.axhline(1.0, color=MUTED, ls="--", lw=1.3)
    ax.annotate("S/P = 1.00: uplift is exactly 1.000,\nvolt-var does nothing at all",
                xy=(1.0, 1.0), xytext=(1.045, 1.06), fontsize=9.5, color=INK,
                arrowprops=dict(arrowstyle="->", lw=1.2, color="#555"))
    ax.annotate("saturates once thermal takes over;\nmore inverter buys nothing",
                xy=(1.15, o.loc[o.s_over_p == 1.15, "uplift"].iloc[0]),
                xytext=(1.11, 1.32), fontsize=9.5, color=INK,
                arrowprops=dict(arrowstyle="->", lw=1.2, color="#555"))
    ax.axvline(1.1136, color=HL_C, ls=":", lw=1.5)
    ax.text(1.1165, 1.05, "IEEE 1547 minimum\nfor 44% vars (1.1136)",
            fontsize=8.5, color=HL_C)

    ax.set_xlabel("Inverter apparent-power rating \u00f7 DER nameplate (S/P)", fontsize=11)
    ax.set_ylabel("Volt-var uplift", fontsize=11)
    ax.set_title(
        "Every reported volt-var benefit is contingent on an inverter sizing assumption",
        fontsize=12.5, fontweight="bold",
    )
    ax.legend(frameon=False, fontsize=9.5, loc="lower right")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "06_voltvar_oversizing.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    FIGDIR.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(ROOT / "voltvar_sweep.csv")
    o = pd.read_csv(ROOT / "voltvar_oversizing.csv")
    fig_conditional(d)
    fig_oversizing(o)
    v = d[d.binding_base == "voltage"].uplift
    print(f"ok  n={len(d)}  voltage median {v.median():.3f}  "
          f"p95 {np.percentile(v, 95):.3f}  "
          f"thermal max {d[d.binding_base == 'thermal'].uplift.max():.3f}")


if __name__ == "__main__":
    raise SystemExit(main())
