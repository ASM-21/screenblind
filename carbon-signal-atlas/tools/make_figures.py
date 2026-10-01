"""Generate the atlas figures. Run: PYTHONPATH=src python tools/make_figures.py"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
FIGDIR = ROOT / "figures"

from gridsignal.breakeven import criterion_table, loss_floor  # noqa: E402
from gridsignal.dispatch import Flexible  # noqa: E402
from gridsignal.ingest import REGION_NOTES, load_all  # noqa: E402
from gridsignal.marginal import (  # noqa: E402
    fit_marginal,
    hourly_average_intensity,
    hourly_mef,
    signal_stats,
)
from gridsignal.report import MIN_R2, headline, summarize  # noqa: E402

plt.style.use("seaborn-v0_8-whitegrid")
INK, MUTED = "#222", "#777"
AVG_C, MARG_C, GOOD_C = "#2E6F8E", "#B4432E", "#4C7A4C"


def _clean(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def fig_penalty(tables):
    pen = tables["penalty"].sort_values("average_signal_pct").reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(10.5, 7.2))

    for i, row in pen.iterrows():
        a = 0.3 if not row.mef_identified else 1.0
        ax.plot([row.marginal_signal_pct, row.average_signal_pct], [i, i],
                color="#bbb", lw=2, zorder=1)
        ax.scatter(row.marginal_signal_pct, i, s=85, color=MARG_C, zorder=3, alpha=a)
        ax.scatter(row.average_signal_pct, i, s=85, color=AVG_C, zorder=3, alpha=a)
        if row.region in ("PL", "DE"):
            ax.scatter(row.marginal_signal_pct, i, s=210, facecolors="none",
                       edgecolors=INK, lw=1.5, zorder=4)

    ax.axvline(0, color=INK, lw=1.3)
    ax.set_yticks(np.arange(len(pen)))
    ax.set_yticklabels([
        f"{r}{'' if ok else '  (MEF not identified)'}"
        for r, ok in zip(pen.region, pen.mef_identified)
    ], fontsize=9.5)
    ax.set_xlim(-72, 46)

    for code in ("ES", "SE"):
        i = int(pen.index[pen.region == code][0])
        ax.annotate("average signal actually helps",
                    xy=(float(pen.loc[i, "average_signal_pct"]), i),
                    xytext=(-46, i + 0.55), fontsize=8.5, color=GOOD_C,
                    arrowprops=dict(arrowstyle="->", lw=1, color=GOOD_C))

    ax.set_xlabel("Change in marginal CO2 vs. an unscheduled flat load (%)", fontsize=11)
    ax.set_title(
        "The average signal backfires in 11 of 13 grids, not in all of them\n"
        "Circled: grids where even the correct signal loses to round-trip losses",
        fontsize=12.5, fontweight="bold",
    )
    ax.scatter([], [], s=85, color=AVG_C, label="Scheduled on average signal")
    ax.scatter([], [], s=85, color=MARG_C, label="Scheduled on marginal signal")
    ax.legend(frameon=False, fontsize=9.5, loc="lower left")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "01_signal_penalty.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_profiles(regions):
    order = ["PJM", "ISNE", "AUS_QLD", "NYISO", "ES", "PL"]
    fig, axes = plt.subplots(2, 3, figsize=(13.5, 7.6), sharex=True)
    hours = np.arange(24)

    for ax, code in zip(axes.ravel(), order):
        r = regions[code]
        avg, mef = hourly_average_intensity(r), hourly_mef(r)
        corr = signal_stats(r)["hourly_corr"]
        a2 = ax.twinx()
        ax.plot(hours, avg, color=AVG_C, lw=2.4)
        a2.plot(hours, mef, color=MARG_C, lw=2.4, ls="--")
        a2.grid(False)
        ax.set_title(f"{code}   r = {corr:+.2f}\n{REGION_NOTES[code]}",
                     fontsize=10.5, fontweight="bold")
        ax.tick_params(axis="y", labelcolor=AVG_C, labelsize=8)
        a2.tick_params(axis="y", labelcolor=MARG_C, labelsize=8)
        ax.set_xticks(range(0, 24, 6))
        _clean(ax)

    fig.suptitle(
        "Average (solid, left axis) vs. marginal (dashed, right axis) carbon by hour\n"
        "PJM and ISNE disagree, NYISO and ES agree, and PL's marginal profile is nearly flat",
        fontsize=12.5, fontweight="bold",
    )
    fig.supxlabel("Hour of day (UTC)", fontsize=11)
    fig.tight_layout(rect=(0, 0.02, 1, 0.9))
    fig.savefig(FIGDIR / "02_hourly_profiles.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_control(regions):
    fits = {c: fit_marginal(r) for c, r in regions.items()}
    order = sorted(fits, key=lambda c: -(fits[c].r2 - fits[c].r2_no_control))
    x, w = np.arange(len(order)), 0.38

    fig, ax = plt.subplots(figsize=(11.5, 5.6))
    ax.bar(x - w / 2, [fits[c].r2_no_control for c in order], w,
           color="#ccc", label="No renewable control")
    ax.bar(x + w / 2, [fits[c].r2 for c in order], w,
           color=MARG_C, label="With renewable-ramp control")

    c0 = order[0]
    ax.annotate(
        f"{c0}: R\u00b2 {fits[c0].r2_no_control:.3f} \u2192 {fits[c0].r2:.2f},\n"
        f"MEF {fits[c0].mef_no_control:.0f} \u2192 {fits[c0].mef:.0f} kg/MWh",
        xy=(0, fits[c0].r2), xytext=(0.7, 0.52), fontsize=10, color=INK,
        arrowprops=dict(arrowstyle="->", lw=1.2, color="#555"),
    )
    ax.axhline(MIN_R2, color=MUTED, ls=":", lw=1.4)
    ax.text(len(order) - 0.4, MIN_R2 + 0.02, "identification floor",
            fontsize=9, color=MUTED, ha="right")
    ax.set_xticks(x)
    ax.set_xticklabels(order, fontsize=9, rotation=20)
    ax.set_ylabel("Regression R\u00b2", fontsize=11)
    ax.set_ylim(0, 1.05)
    ax.set_title("The renewable-ramp control matters most where renewables dominate",
                 fontsize=13, fontweight="bold")
    ax.legend(frameon=False, fontsize=9.5, loc="lower left")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "03_renewable_control.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_failure_modes(regions):
    crit = criterion_table(regions).set_index("region")
    floor = loss_floor(Flexible())
    order = list(crit.sort_values("achieved_spread").index)
    vals = crit.loc[order, "achieved_spread"].to_numpy()

    fig, ax = plt.subplots(figsize=(11.5, 5.8))
    colors = [MARG_C if v < 0 else (AVG_C if v < floor else GOOD_C) for v in vals]
    ax.bar(np.arange(len(order)), vals, color=colors, width=0.66)
    ax.axhline(0, color=INK, lw=1.2)
    ax.axhline(floor, color=MUTED, ls="--", lw=1.6)
    ax.text(len(order) - 0.4, floor + 0.015,
            f"round-trip loss floor ({floor:.1%})", fontsize=9.5,
            color=MUTED, ha="right")

    ax.set_xticks(np.arange(len(order)))
    ax.set_xticklabels(order, fontsize=9, rotation=20)
    ax.set_ylabel("Marginal-carbon spread captured by the\naverage-signal scheduler",
                  fontsize=10.5)
    ax.set_title(
        "Two different failure modes, not one\n"
        "Red: picks actively wrong hours.   Blue: right hours, gain too small to "
        "cover losses.   Green: works.",
        fontsize=12.5, fontweight="bold",
    )
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "04_failure_modes.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_predictors(tables):
    pen = (
        tables["penalty"]
        .merge(tables["signals"][["region", "hourly_corr"]], on="region")
        .merge(tables["inventory"][["region", "clean_share"]], on="region")
    )
    ok = pen[pen.mef_identified]

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.2))
    for ax, xcol, xlabel, scale in (
        (axes[0], "clean_share", "Zero-carbon share of generation (%)", 100.0),
        (axes[1], "hourly_corr", "Hourly correlation of the two signals", 1.0),
    ):
        x = ok[xcol].to_numpy() * scale
        y = ok["average_signal_pct"].to_numpy()
        ax.scatter(x, y, s=130, color=MARG_C, edgecolor=INK, zorder=3)
        for xi, yi, name in zip(x, y, ok.region):
            ax.annotate(name, (xi, yi), xytext=(6, 5),
                        textcoords="offset points", fontsize=8.5)
        ax.axhline(0, color=INK, lw=1.0)
        ax.set_xlabel(xlabel, fontsize=10.5)
        ax.set_title(f"r = {np.corrcoef(x, y)[0, 1]:+.2f}",
                     fontsize=12, fontweight="bold")
        _clean(ax)

    axes[0].set_ylabel("Marginal CO2 penalty from the\naverage signal (%)", fontsize=10.5)
    fig.suptitle(
        "How clean the grid is tells you almost nothing. "
        "How the two signals line up tells you nearly everything.",
        fontsize=12.5, fontweight="bold",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIGDIR / "05_predictors.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_robustness(regions):
    """Penalty per region under each dispatch assumption."""
    from gridsignal.robustness import per_region

    pr = per_region(regions)
    order = pr["baseline"].sort_values().index
    styles = {
        "baseline": ("o", "#888888", "headline (unordered blocks)"),
        "chronological": ("s", AVG_C, "charge before discharge"),
        "skip_unprofitable": ("^", "#D99441", "idle when unprofitable"),
        "both": ("D", MARG_C, "both (most realistic)"),
    }
    fig, ax = plt.subplots(figsize=(10.5, 6.4))
    y = np.arange(len(order))
    for i, (col, (marker, color, label)) in enumerate(styles.items()):
        ax.scatter(pr.loc[order, col], y + (i - 1.5) * 0.15, marker=marker,
                   s=46, color=color, label=label, zorder=3)
    ax.axvline(0, color=INK, lw=1.3)
    ax.set_yticks(y)
    ax.set_yticklabels(order, fontsize=9.5)
    ax.set_xlabel("Change in marginal CO2 from scheduling on the average signal (%)",
                  fontsize=11)
    ax.set_title(
        "The count survives every dispatcher; the counterexample ES does not\n"
        "Right of zero, the average signal backfires",
        fontsize=12.5, fontweight="bold")
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "06_robustness.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    FIGDIR.mkdir(parents=True, exist_ok=True)
    regions = load_all()
    tables = headline(regions)
    fig_penalty(tables)
    fig_profiles(regions)
    fig_control(regions)
    fig_failure_modes(regions)
    fig_predictors(tables)
    fig_robustness(regions)
    s = summarize(tables)
    print(
        f"ok  {s['n_worse_on_marginal']}/{s['n_regions']} worse | "
        f"counterexamples {s['counterexamples']} | "
        f"marginal-signal failures {s['marginal_signal_fails']}"
    )


if __name__ == "__main__":
    main()
