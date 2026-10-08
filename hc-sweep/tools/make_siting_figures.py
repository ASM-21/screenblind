"""Claim 8 figures. Run: python tools/make_siting_figures.py

11_siting.png            pre-registered result: end siting against the full screen set
12_siting_headroom.png   exploratory: the rise a 15% project causes vs the headroom it has
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from hcsweep.siting import tail_section_share  # noqa: E402
from run_siting import spec_from_hunt  # noqa: E402

FIGDIR = ROOT / "figures"
plt.style.use("seaborn-v0_8-whitegrid")
INK, MUTED, BAD, OK_C, VC = "#222", "#777", "#B4432E", "#2E6F8E", "#999999"


def _clean(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def fig_siting() -> None:
    df = pd.read_csv(ROOT / "siting_sweep.csv")
    hunt = pd.read_csv(ROOT / "siting_hunt.csv").sort_values("min_ratio").iloc[0]
    uni = df.hc_uniform_mw / df.fast_track_mw
    end = df.hc_end_mw / df.fast_track_mw

    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.4),
                             gridspec_kw={"width_ratios": [1.0, 1.1]})
    ax = axes[0]
    volt = (df.binding_uniform == "voltage") & (df.binding_end == "voltage")
    ax.scatter(uni[volt], end[volt], s=24, color=OK_C, alpha=0.75, edgecolor="none",
               label=f"voltage-limited both ways ({int(volt.sum())})")
    ax.scatter(uni[~volt], end[~volt], s=24, color=VC, alpha=0.85, edgecolor="none",
               label=f"thermal limit in either case ({int((~volt).sum())})")
    hu = hunt.hc_uniform_mw / hunt.fast_track_mw
    ax.scatter([hu], [hunt.min_ratio], s=190, marker="*", color=BAD, edgecolor=INK,
               zorder=4, label=f"directed search minimum ({hunt.min_ratio:.2f}x)")
    lim = (0.5, 60)
    ax.plot(lim, lim, color=MUTED, lw=1, ls=":")
    ax.text(30, 36, "end = uniform", color=MUTED, fontsize=8.5, rotation=38)
    ax.axhline(1.0, color=INK, lw=1.4)
    ax.text(2.2, 0.86, "below this line the 15% screen admits\na project the feeder cannot host",
            fontsize=8.5, color=BAD, va="top")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(*lim)
    ax.set_ylim(0.4, 60)
    fmt = FuncFormatter(lambda v, _: f"{v:g}x")
    ax.xaxis.set_major_formatter(fmt)
    ax.yaxis.set_major_formatter(fmt)
    ax.set_xlabel("Generation spread along the trunk (claim 1): hosting / 15% allowance",
                  fontsize=10)
    ax.set_ylabel("One project at the feeder end: hosting / 15% allowance", fontsize=10)
    ax.set_title(f"Moving it to the end: none of {len(df)} sampled feeders fails,\n"
                 "a directed search finds one that does", fontsize=11.5, fontweight="bold")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    _clean(ax)

    ax = axes[1]
    spec = spec_from_hunt(hunt)
    hc = 1000 * hunt.hc_end_mw
    bars = [
        ("Fast Track eligibility, section 2.1", 1000 * hunt.eligibility_end_mw),
        ("Fault-current screen 2.2.1.4, k = 1.1", 1000 * hunt["fault_screen_end_k1.1_mw"]),
        ("Fault-current screen 2.2.1.4, k = 2.0", 1000 * hunt["fault_screen_end_k2_mw"]),
        ("Fault-current screen 2.2.1.4, k = 5.0", 1000 * hunt["fault_screen_end_k5_mw"]),
        ("15% screen 2.2.1.2, per feeder", 1000 * hunt.fast_track_mw),
        ("15% screen per line section,\nsectionalizer at 1/2",
         1000 * hunt.fast_track_mw * tail_section_share(spec, 0.5)),
    ]
    xmax = 1300
    y = np.arange(len(bars))[::-1]
    for yi, (label, v) in zip(y, bars):
        permissive = v > hc
        ax.barh(yi, min(v, xmax), color=BAD if permissive else OK_C, height=0.62)
        txt = f"{v:,.0f} kW" + (" (off scale)" if v > xmax else "")
        # A bar shorter than the hosting line gets its label past the line.
        ax.text(max(min(v, xmax), hc) + 15, yi, txt, va="center", fontsize=9)
    ax.axvline(hc, color=INK, lw=1.6)
    ax.text(hc + 12, len(bars) - 0.35, f"what the feeder can host: {hc:,.0f} kW",
            fontsize=9, fontweight="bold")
    ax.set_yticks(y)
    ax.set_yticklabels([b[0] for b in bars], fontsize=9)
    ax.set_xlim(0, xmax + 260)
    ax.set_ylim(-0.6, len(bars) + 0.2)
    ax.set_xlabel("Largest end-of-feeder project each test admits (kW)", fontsize=10)
    ax.set_title("At that feeder, every Fast Track screen admits too much;\n"
                 "only the per-section reading of the 15% screen does not",
                 fontsize=11.5, fontweight="bold")
    _clean(ax)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(FIGDIR / "11_siting.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_headroom() -> None:
    e = pd.read_csv(ROOT / "siting_explore.csv")
    pop = e[e.source != "hunt"]
    hunt = e[e.source == "hunt"].iloc[0]
    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.2))

    ax = axes[0]
    ax.scatter(100 * pop.headroom_end_pu, 100 * pop.screen_rise_pu, s=22, color=OK_C,
               alpha=0.75, edgecolor="none", label=f"sampled feeders ({len(pop)})")
    ax.scatter([100 * hunt.headroom_end_pu], [100 * hunt.screen_rise_pu], s=190, marker="*",
               color=BAD, edgecolor=INK, zorder=4, label="directed search minimum")
    m = 1.05 * 100 * max(pop.headroom_end_pu.max(), pop.screen_rise_pu.max())
    ax.plot([0, m], [0, m], color=INK, lw=1.4)
    top = 0.45 * m
    ax.text(0.80 * top, 0.86 * top, "rise = headroom", fontsize=9, rotation=52,
            ha="center", va="center")
    ax.text(0.03, 0.97, "above the line: a project at the\n15% allowance overvolts here",
            transform=ax.transAxes, fontsize=8.5, color=BAD, va="top")
    ax.set_xlim(0, m)
    ax.set_ylim(0, top)
    ax.set_xlabel("Light-load voltage headroom at the feeder end, no generation (%)",
                  fontsize=10)
    ax.set_ylabel("Rise from one project at the 15% allowance:\n0.15 P_peak R / V^2 (%)",
                  fontsize=10)
    ax.set_title("Exploratory: two numbers at the point of\ninterconnection sort every case",
                 fontsize=11.5, fontweight="bold")
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    _clean(ax)

    ax = axes[1]
    v = e[e.binding_end == "voltage"]
    ax.scatter(v.hc_end_mw, v.hc_end_est_mw, s=20, color=OK_C, alpha=0.75, edgecolor="none")
    hi = 1.05 * max(v.hc_end_mw.max(), v.hc_end_est_mw.max())
    ax.plot([0.05, hi], [0.05, hi], color=INK, lw=1.2)
    err = v.hc_end_est_mw / v.hc_end_mw - 1
    ax.text(0.04, 0.96, f"{len(v)} voltage-limited cases\nestimate never above the power flow\n"
            f"median {100 * err.median():+.1f}%, worst {100 * err.min():+.1f}%",
            transform=ax.transAxes, fontsize=9, va="top")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(0.05, hi)
    ax.set_ylim(0.05, hi)
    fmt = FuncFormatter(lambda val, _: f"{val:g}")
    ax.xaxis.set_major_formatter(fmt)
    ax.yaxis.set_major_formatter(fmt)
    ax.set_xlabel("End-sited hosting capacity, power flow (MW)", fontsize=10)
    ax.set_ylabel("headroom x V^2 / R at the end (MW)", fontsize=10)
    ax.set_title("The closed form errs low, never high", fontsize=11.5, fontweight="bold")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "12_siting_headroom.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    fig_siting()
    fig_headroom()
    print("wrote 11_siting.png, 12_siting_headroom.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
