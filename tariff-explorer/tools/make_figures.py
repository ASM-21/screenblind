"""Generate the report figures.

Run: PYTHONPATH=src python tools/make_figures.py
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
FIGDIR = ROOT / "figures"

from tarifflab.billing import Regime, annual_bill  # noqa: E402
from tarifflab.scenarios import (  # noqa: E402
    breakeven_export_rate,
    demand_decomposition,
    load_case,
    regime_sweep,
    storage_sweep,
)

plt.style.use("seaborn-v0_8-whitegrid")

REGIME_LABEL = {
    "net_billing": "Net billing (export @ $0.045)",
    "monthly_expire": "Monthly netting, credits expire",
    "annual_trueup_ptc": "Annual true-up @ price to compare",
    "annual_trueup_retail": "Annual true-up @ full retail",
}
REGIME_COLOR = {
    "net_billing": "#B4432E",
    "monthly_expire": "#D99441",
    "annual_trueup_ptc": "#2E6F8E",
    "annual_trueup_retail": "#7BA05B",
}
DOLLARS = FuncFormatter(lambda v, _: f"${v:,.0f}")


def _clean(ax) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def fig_regimes() -> None:
    site, rate = load_case("residential", "rate_res_flat.json")
    df = regime_sweep(site, rate)

    fig, ax = plt.subplots(figsize=(9.5, 5.6))
    for regime, grp in df.groupby("regime", sort=False):
        grp = grp.sort_values("offset")
        ax.plot(
            grp["offset"] * 100,
            grp["total"],
            marker="o",
            linewidth=2.2,
            label=REGIME_LABEL[regime],
            color=REGIME_COLOR[regime],
        )

    at100 = df[df["offset"] == 1.0].set_index("regime")["total"]
    spread = at100["net_billing"] - at100["annual_trueup_retail"]
    ax.annotate(
        f"${spread:,.0f}/yr spread\nat the same 8 kW array",
        xy=(100, (at100["net_billing"] + at100["annual_trueup_retail"]) / 2),
        xytext=(58, 1180),
        fontsize=10,
        arrowprops=dict(arrowstyle="-[, widthB=2.6", lw=1.2, color="#555"),
        color="#333",
    )
    ax.axhline(0, color="#999", lw=0.9, ls=":")

    ax.set_title(
        "The export compensation rule, not the array, sets residential solar value",
        fontsize=13.5,
        fontweight="bold",
    )
    ax.set_xlabel("PV sized as % of annual consumption", fontsize=11)
    ax.set_ylabel("Annual bill", fontsize=11)
    ax.yaxis.set_major_formatter(DOLLARS)
    ax.legend(frameon=False, fontsize=9.5, loc="upper right")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "01_regime_bill_curves.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_breakeven() -> None:
    site, flat = load_case("residential", "rate_res_flat.json")
    _, tou = load_case("residential", "rate_res_tou.json")
    offsets = np.arange(0.25, 1.51, 0.25)

    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    for name, rate, color in [("Flat rate", flat, "#2E6F8E"), ("TOU rate", tou, "#B4432E")]:
        vals = [breakeven_export_rate(site, rate, o) for o in offsets]
        ax.plot(offsets * 100, vals, marker="o", lw=2.2, color=color, label=name)

    ax.axhline(
        flat.effective_price_to_compare(),
        color="#666",
        ls="--",
        lw=1.4,
        label="Price to compare ($0.095)",
    )
    ax.axhline(0.045, color="#999", ls=":", lw=1.4, label="Avoided energy cost ($0.045)")

    ax.set_title(
        "Matching annual net metering takes an export price near full retail",
        fontsize=13.5,
        fontweight="bold",
    )
    ax.set_xlabel("PV sized as % of annual consumption", fontsize=11)
    ax.set_ylabel("Break-even export price ($/kWh)", fontsize=11)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:.02f}"))
    ax.set_ylim(0, 0.20)
    ax.legend(frameon=False, fontsize=9.5)
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "02_breakeven_export_rate.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_decomposition() -> None:
    site, rate = load_case("commercial", "rate_gs_demand.json")
    df = demand_decomposition(site, rate, offsets=(0.0, 0.25, 0.5, 0.75, 1.0, 1.25))

    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    x = df["offset"] * 100
    ax.plot(x, df["energy_cut_pct"], marker="o", lw=2.4, color="#2E6F8E", label="Energy charge")
    ax.plot(x, df["demand_cut_pct"], marker="s", lw=2.4, color="#B4432E", label="Demand charge")
    ax.plot(x, df["bill_cut_pct"], marker="^", lw=2.0, color="#888", ls="--", label="Total bill")

    row = df[df["offset"] == 1.0].iloc[0]
    ax.annotate(
        f"At 100% offset: energy falls {row['energy_cut_pct']:.0f}%,\n"
        f"demand falls {row['demand_cut_pct']:.1f}%",
        xy=(100, row["demand_cut_pct"]),
        xytext=(42, 34),
        fontsize=10,
        color="#333",
        arrowprops=dict(arrowstyle="->", lw=1.2, color="#555"),
    )

    ax.set_title(
        "Solar erases a commercial energy charge and barely touches the demand charge",
        fontsize=13.5,
        fontweight="bold",
    )
    ax.set_xlabel("PV sized as % of annual consumption", fontsize=11)
    ax.set_ylabel("Reduction vs. no-PV baseline (%)", fontsize=11)
    ax.set_ylim(0, 105)
    ax.legend(frameon=False, fontsize=9.5, loc="center right")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "03_energy_vs_demand_cut.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_storage() -> None:
    site, rate = load_case("commercial", "rate_gs_demand.json")
    df = storage_sweep(site, rate).copy()
    df["label"] = [
        "PV only" if p == 0 else f"{p:.0f} kW /\n{e:.0f} kWh"
        for p, e in zip(df["power_kw"], df["energy_kwh"])
    ]

    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    colors = ["#B4432E"] + ["#2E6F8E"] * (len(df) - 1)
    bars = ax.bar(df["label"], df["demand"], color=colors, width=0.62)
    for bar, cut in zip(bars, df["demand_cut_pct"]):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 60,
            f"-{cut:.0f}%" if cut > 0 else "baseline",
            ha="center",
            fontsize=10,
            color="#333",
        )

    ax.set_title(
        "A small battery does what a large array cannot: cut the demand charge",
        fontsize=13.5,
        fontweight="bold",
    )
    ax.set_xlabel("Battery added to a 96 kW array (100% energy offset)", fontsize=11)
    ax.set_ylabel("Annual demand charges", fontsize=11)
    ax.yaxis.set_major_formatter(DOLLARS)
    ax.set_ylim(0, 4400)
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "04_storage_demand_cut.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_shapes() -> None:
    """Why the demand charge survives: a summer peak day at the meter."""
    site, _ = load_case("commercial", "rate_gs_demand.json")
    pv = site.pv_kwh(site.pv_kw_for_offset(1.0))
    net = site.load_kwh - pv

    peak_hour = int(np.argmax(np.clip(net, 0, None)))
    day_start = peak_hour - (peak_hour % 24)
    sl = slice(day_start, day_start + 24)
    hours = np.arange(24)

    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    ax.plot(hours, site.load_kwh[sl], lw=2.4, color="#333", label="Site load")
    ax.plot(hours, pv[sl], lw=2.0, color="#D99441", label="PV output")
    ax.plot(hours, net[sl], lw=2.4, color="#B4432E", label="Net import (billed demand)")
    ax.axhline(0, color="#999", lw=0.9)

    hr = peak_hour - day_start
    ax.plot([hr], [net[peak_hour]], "o", ms=9, color="#B4432E")
    nameplate = site.pv_kw_for_offset(1.0)
    ax.annotate(
        f"Billed peak {net[peak_hour]:.0f} kW at {hr:02d}:00,\n"
        f"when the {nameplate:.0f} kW array delivers {pv[peak_hour]:.1f} kW",
        xy=(hr, net[peak_hour]),
        xytext=(hr - 12, net[peak_hour] + 4),
        fontsize=10,
        color="#333",
        arrowprops=dict(arrowstyle="->", lw=1.2, color="#555"),
    )

    ax.set_title(
        f"All 12 monthly billed peaks fall in hours when PV is under 2% of nameplate",
        fontsize=13.5,
        fontweight="bold",
    )
    ax.set_xlabel("Hour of day (annual peak-import day)", fontsize=11)
    ax.set_ylabel("kW", fontsize=11)
    ax.set_xticks(range(0, 24, 3))
    ax.legend(frameon=False, fontsize=9.5)
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "05_peak_day_shapes.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_levers() -> None:
    """Netting period vs export price, isolated (levers.py, FINDINGS claim 3)."""
    from tarifflab.levers import lever_table

    site, rate = load_case("residential", "rate_res_flat.json")
    t = lever_table(site, rate)
    x = np.arange(len(t))
    w = 0.27

    fig, ax = plt.subplots(figsize=(10, 5.4))
    ax.bar(x - w, t["netting_lever"], w, color="#2E6F8E",
           label="Lengthen netting, hour \u2192 year (export price held at $0.045)")
    ax.bar(x, t["price_lever_nv"], w, color="#D99441",
           label="Raise export price to Nevada level, 75% of retail")
    ax.bar(x + w, t["price_lever_ca"], w, color="#B4432E",
           label="Raise export price to California level, $0.08/kWh")

    flip = t.index[~t["netting_dominates_nv"]]
    for i in flip:
        ax.annotate("ranking flips here:\nthe Nevada price beats netting",
                    xy=(i, t.loc[i, "price_lever_nv"]),
                    xytext=(i - 1.35, t.loc[i, "price_lever_nv"] * 0.80),
                    fontsize=9.5, color="#333", ha="right",
                    arrowprops=dict(arrowstyle="->", lw=1.1, color="#555"))

    ax.set_xticks(x)
    ax.set_xticklabels([f"{o:.0%}" for o in t["offset"]])
    ax.set_xlabel("PV sized as % of annual consumption", fontsize=11)
    ax.set_ylabel("Annual bill saving from that one change", fontsize=11)
    ax.yaxis.set_major_formatter(DOLLARS)
    ax.set_ylim(0, t[["netting_lever", "price_lever_nv"]].to_numpy().max() * 1.12)
    ax.set_title("The netting window beats any export price a regulator has set,\n"
                 "until the array outgrows the household", fontsize=13, fontweight="bold")
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "06_levers.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_tier_descent() -> None:
    """Tier premium against a revenue-neutral flat rate, by regime."""
    from tarifflab.rates import load_rate
    from tarifflab.scenarios import load_case
    from tarifflab.tierdescent import premium_table

    site, _ = load_case("residential", "rate_res_flat.json")
    tiered = load_rate(ROOT / "fixtures" / "rate_res_tiered.json", price_to_compare=0.095)
    t = premium_table(site, tiered)

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.2))
    for regime, grp in t.groupby("regime", sort=False):
        g = grp.sort_values("offset")
        style = dict(marker="o", lw=2.2, color=REGIME_COLOR[regime],
                     label=REGIME_LABEL[regime])
        axes[0].plot(g.offset * 100, g.premium, **style)
        axes[1].plot(g.offset * 100, g.value_per_pv_kwh_tiered, **style)
    # Reference prices rather than a regime-specific flat curve: comparing
    # every regime against one flat curve made net billing look as if it fell
    # below the flat tariff, when its own flat comparison is lower still.
    from tarifflab.tierdescent import rates_summary
    r = rates_summary(site, tiered)
    for y, txt in ((r["top_block_rate"], "top-block rate"),
                   (r["flat_equivalent_rate"], "revenue-neutral flat rate")):
        axes[1].axhline(y, color="#777", ls="--", lw=1.3)
        axes[1].text(126, y + 0.002, txt, fontsize=8.5, color="#555", ha="right")

    axes[0].axhline(0, color="#999", lw=0.9)
    axes[0].set_ylabel("Extra annual savings vs revenue-neutral flat rate", fontsize=10.5)
    axes[0].yaxis.set_major_formatter(DOLLARS)
    axes[0].set_title("Netting erases the tier premium at full offset;\nnet billing keeps it",
                      fontsize=11.5, fontweight="bold")
    axes[1].set_ylabel("Bill savings per kWh of solar", fontsize=10.5)
    axes[1].yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:.2f}"))
    axes[1].set_title("The first kWh of solar earns the top-block rate",
                      fontsize=11.5, fontweight="bold")
    for ax in axes:
        ax.set_xlabel("PV sized as % of annual consumption", fontsize=10.5)
        _clean(ax)
    axes[1].legend(frameon=False, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(FIGDIR / "07_tier_descent.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    FIGDIR.mkdir(parents=True, exist_ok=True)
    for fn in (fig_regimes, fig_breakeven, fig_decomposition, fig_storage, fig_shapes, fig_levers, fig_tier_descent):
        fn()
        print(f"ok {fn.__name__}")


if __name__ == "__main__":
    main()
