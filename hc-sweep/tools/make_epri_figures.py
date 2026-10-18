"""Claim 10 figures. Run: python tools/make_epri_figures.py"""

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
ORDER = ["ckt5", "ckt7", "ckt24", "J1", "K1", "M1"]
FMT = FuncFormatter(lambda v, _: f"{v:g}x")


def _clean(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def _labels(circ: pd.DataFrame) -> list[str]:
    out = []
    for k in ORDER:
        row = circ.set_index("circuit").loc[k]
        load = "load shape" if not row.flat_shapes else "flat shape"
        out.append(f"{k}\n{load}")
    return out


def distributed_panel(ax, dist, circ):
    y = {k: i for i, k in enumerate(ORDER)}
    ax.axvspan(2.30, 41.24, color=VC, alpha=0.12, lw=0)
    ax.text(40, -0.55, "claim 1's synthetic range, 2.30x to 41.24x", ha="right", fontsize=8,
            color=MUTED)
    ax.axvline(1.0, color=INK, lw=1.4)
    for k in ORDER:
        d = dist[dist.circuit == k]
        none = d[d.config == "none"]
        if len(none) > 1:  # flat shapes: the range across minimum-load levels
            ax.plot([none.ratio.min(), none.ratio.max()], [y[k]] * 2, color=OK_C, lw=2.5,
                    alpha=0.5, solid_capstyle="round", zorder=2)
        ref = d[d.reference]
        for cfg, dy, marker, kw in (
            ("modeled", -0.24, "D", dict(facecolor="white", edgecolor=INK, s=40, linewidth=1.3)),
            ("none", 0.0, "o", dict(color=OK_C, s=70, edgecolor="white", linewidth=1.5)),
            ("fixed", 0.24, "X", dict(color=BAD, s=64, edgecolor="white", linewidth=1.0)),
        ):
            r = ref[ref.config == cfg]
            if not len(r):
                continue
            if r.binding.iloc[0] == "infeasible-at-zero":
                ax.text(1.07, y[k] + dy, "every bank fixed: overvolts with no generation",
                        fontsize=7.5, color=BAD, va="center")
                continue
            ax.scatter(r.ratio, [y[k] + dy], marker=marker, zorder=3, **kw)
    ax.scatter([], [], marker="o", color=OK_C, s=60, label="banks out (P12)")
    ax.scatter([], [], marker="D", facecolor="white", edgecolor=INK, s=40, label="banks as modeled")
    ax.scatter([], [], marker="X", color=BAD, s=60, label="every bank fixed in service")
    ax.plot([], [], color=OK_C, lw=2.5, alpha=0.5, label="banks out, minimum load 20% to 55%")
    ax.set_yticks(range(len(ORDER)))
    ax.set_yticklabels(_labels(circ), fontsize=9)
    ax.set_xscale("log")
    ax.set_xlim(0.5, 50)
    ax.xaxis.set_major_formatter(FMT)
    ax.set_xlabel("Hosting capacity / 15% allowance, generation spread with load", fontsize=10)
    ax.set_title("Spread across the feeder, the screen stays\nconservative on all six circuits",
                 fontsize=11.5, fontweight="bold")
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=2)
    ax.set_ylim(len(ORDER) - 0.5, -0.75)
    _clean(ax)


def nodal_panel(ax, nodal):
    y = {k: i for i, k in enumerate(ORDER)}
    rng = np.random.default_rng(0)
    nv = nodal[(nodal.config == "none") & nodal.reference]
    ax.axvline(1.0, color=INK, lw=1.4)
    for k in ORDER:
        d = nv[nv.circuit == k]
        if not len(d):
            continue
        jit = rng.uniform(-0.28, 0.28, len(d))
        bad = d.ratio < 1
        ax.scatter(d.ratio[~bad], y[k] + jit[~bad.values], s=9, color=OK_C, alpha=0.55,
                   edgecolor="none")
        ax.scatter(d.ratio[bad], y[k] + jit[bad.values], s=16, color=BAD, edgecolor="none",
                   zorder=3)
        text = f"{int(bad.sum())} of {len(d)} below 1x" if bad.any() else f"0 of {len(d)} below 1x"
        ax.text(0.3, y[k] - 0.33, text, fontsize=8, color=BAD if bad.any() else MUTED)
        if bad.any():
            ax.text(d.ratio[bad].max() * 1.12, y[k], "13.2 kV buses behind two 2,500 kVA\n"
                    "step-down transformers: thermal", fontsize=7.5, color=BAD, va="center",
                    bbox=dict(facecolor="white", edgecolor="none", pad=1.0), zorder=4)
    ax.set_yticks(range(len(ORDER)))
    ax.set_yticklabels(ORDER, fontsize=9)
    ax.set_ylim(len(ORDER) - 0.5, -0.75)
    ax.set_xscale("log")
    ax.set_xlim(0.28, 25)
    ax.xaxis.set_major_formatter(FMT)
    ax.set_xlabel("One three-phase project at each bus: hosting / feeder-wide 15% allowance",
                  fontsize=10)
    ax.set_title("One project fails the feeder-wide reading only\nbehind a step-down "
                 "transformer smaller than the allowance", fontsize=11.5, fontweight="bold")
    _clean(ax)


def estimate_figure(nodal):
    nv = nodal[(nodal.config == "none") & nodal.reference & (nodal.binding == "voltage")]
    fig, ax = plt.subplots(figsize=(6.6, 5.6))
    lim = (0.2, 30)
    ax.fill_between(lim, lim, [lim[1]] * 2, color=BAD, alpha=0.06, lw=0)
    ax.plot(lim, lim, color=MUTED, lw=1, ls=":")
    ax.text(0.26, 18, "estimate above the power flow:\nthe unsafe side", fontsize=8.5, color=BAD,
            va="top")
    none_reg = nv.circuit.isin(["ckt5", "ckt7"]).values
    over = (nv.estimate_kw > nv.hosting_kw + 0.005 * nv.allowance_kw).values
    ax.scatter(nv.ratio[~none_reg], nv.estimate_ratio[~none_reg], s=14, color=VC, alpha=0.7,
               edgecolor="none", label="J1, K1, M1, ckt24: devices held, so the estimate runs low")
    ax.scatter(nv.ratio[none_reg & ~over], nv.estimate_ratio[none_reg & ~over], s=18, color=OK_C,
               edgecolor="none", label="ckt5 and ckt7: no regulating device")
    ax.scatter(nv.ratio[over], nv.estimate_ratio[over], s=22, color=BAD, edgecolor="white",
               linewidth=0.5, zorder=3,
               label=f"above the power flow: {int(over.sum())} buses, on "
                     + " and ".join(sorted(set(nv.circuit[over]))))
    ax.axvline(1.0, color=INK, lw=0.8, alpha=0.5)
    ax.axhline(1.0, color=INK, lw=0.8, alpha=0.5)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(*lim)
    ax.set_ylim(*lim)
    ax.xaxis.set_major_formatter(FMT)
    ax.yaxis.set_major_formatter(FMT)
    ax.set_xlabel("Power flow: hosting / 15% allowance", fontsize=10)
    ax.set_ylabel("Power-flow-free estimate / 15% allowance", fontsize=10)
    ax.set_title(f"Claim 8's estimate on real topology:\n{len(nv)} voltage-limited buses, banks out",
                 fontsize=11.5, fontweight="bold")
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "15_epri_estimate.png", dpi=150)
    plt.close(fig)


def main() -> int:
    dist = pd.read_csv(ROOT / "epri_distributed.csv")
    nodal = pd.read_csv(ROOT / "epri_nodal.csv")
    circ = pd.read_csv(ROOT / "epri_circuits.csv")
    fig, axes = plt.subplots(1, 2, figsize=(13.4, 6.2))
    distributed_panel(axes[0], dist, circ)
    nodal_panel(axes[1], nodal)
    fig.tight_layout()
    fig.savefig(FIGDIR / "14_epri.png", dpi=150)
    plt.close(fig)
    estimate_figure(nodal)
    print("wrote figures/14_epri.png and figures/15_epri_estimate.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
