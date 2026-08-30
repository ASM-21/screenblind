"""Generate the sweep figures. Run: python tools/make_figures.py"""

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

from hcsweep.controlled import (  # noqa: E402
    decompose,
    load_at_fixed_stiffness,
    partial_correlation,
    sweep_one,
)

plt.style.use("seaborn-v0_8-whitegrid")
INK, MUTED = "#222", "#777"
VOLT_C, THERM_C, HL_C = "#2E6F8E", "#B4432E", "#4C7A4C"

ARCHETYPES = {"rural": 4.92, "suburban": 9.67, "urban": 9.74}


def _clean(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def fig_population(df):
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    for binding, color, label in (
        ("voltage", VOLT_C, "voltage-limited"),
        ("thermal", THERM_C, "thermally limited"),
    ):
        sub = df[df.binding == binding]
        ax.scatter(sub.end_z_ohm, sub.ratio, s=42, color=color, alpha=0.75,
                   edgecolor="none", label=f"{label} (n={len(sub)})")

    ax.axhline(1.0, color=INK, lw=1.4)
    ax.text(0.6, 1.6, "screen is conservative above this line",
            fontsize=9, color=MUTED, ha="left")
    # suburban (9.67) and urban (9.74) nearly coincide, so they share one line
    # and one label rather than overprinting each other.
    ax.axhline(ARCHETYPES["rural"], color=HL_C, ls=":", lw=1.3, alpha=0.9)
    ax.text(11.6, ARCHETYPES["rural"] + 0.5, "track 2 rural 4.9x",
            fontsize=8.5, color=HL_C, ha="right")
    ax.axhline(ARCHETYPES["suburban"], color=HL_C, ls=":", lw=1.3, alpha=0.9)
    ax.text(11.6, ARCHETYPES["suburban"] + 0.5,
            "track 2 suburban 9.7x / urban 9.7x",
            fontsize=8.5, color=HL_C, ha="right")

    ax.set_xlabel("Feeder-end Thevenin impedance (ohm)  \u2014  lower is stiffer",
                  fontsize=11)
    ax.set_ylabel("Hosting capacity \u00f7 Fast Track allowance", fontsize=11)
    ax.set_title(
        "300 sampled feeders: the 15% screen is conservative in every one\n"
        "Spread runs 2.3x to 41.2x, roughly double what three archetypes showed",
        fontsize=12.5, fontweight="bold",
    )
    ax.legend(frameon=False, fontsize=9.5)
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "01_population.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_confound(df):
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.2))
    pairs = [
        ("end_z_ohm", "Feeder-end impedance (ohm)"),
        ("peak_load_mw", "Peak load (MW)"),
    ]
    for ax, (col, label) in zip(axes, pairs):
        ax.scatter(df[col], df.ratio, s=40, color=VOLT_C, alpha=0.7,
                   edgecolor="none")
        r = np.corrcoef(df[col], df.ratio)[0, 1]
        pr = partial_correlation(df, col, "ratio", "peak_load_mw")
        sub = f"raw r = {r:+.2f}" + (
            "" if col == "peak_load_mw" else f"\npartial (load controlled) r = {pr:+.2f}"
        )
        ax.set_title(sub, fontsize=11, fontweight="bold")
        ax.set_xlabel(label, fontsize=10.5)
        _clean(ax)
    axes[0].set_ylabel("Hosting capacity \u00f7 Fast Track allowance", fontsize=10.5)
    fig.suptitle(
        "Both look like predictors, but peak load is in the ratio's denominator "
        "by construction",
        fontsize=12.5, fontweight="bold",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(FIGDIR / "02_confound.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_controlled():
    load = load_at_fixed_stiffness()
    length = sweep_one("length_km", np.linspace(2, 18, 9))
    src_reg = sweep_one("sc_mva", np.linspace(60, 600, 9))
    src_exp = sweep_one("sc_mva", np.linspace(60, 600, 9),
                        explicit_source_impedance=True)

    fig, axes = plt.subplots(1, 3, figsize=(14, 4.8))

    ax = axes[0]
    ax.plot(load.value, load.hosting_mw, marker="o", lw=2.2, color=VOLT_C,
            label="hosting capacity (MW)")
    a2 = ax.twinx()
    a2.plot(load.value, load.ratio, marker="s", lw=2.2, color=THERM_C, ls="--",
            label="ratio")
    a2.grid(False)
    ax.set_title("Load up: capacity rises,\nratio falls (denominator)",
                 fontsize=10.5, fontweight="bold")
    ax.set_xlabel("Peak load (MW)", fontsize=10)
    ax.tick_params(axis="y", labelcolor=VOLT_C)
    a2.tick_params(axis="y", labelcolor=THERM_C)

    ax = axes[1]
    ax.plot(length.value, length.ratio, marker="o", lw=2.4, color=INK)
    ax.set_title(f"Length: real effect\n({decompose(length)['corr_ratio']:+.2f})",
                 fontsize=10.5, fontweight="bold")
    ax.set_xlabel("Trunk length (km)", fontsize=10)
    ax.set_ylabel("ratio", fontsize=10)

    ax = axes[2]
    ax.plot(src_reg.value, src_reg.ratio, marker="o", lw=2.4, color=MUTED,
            label="regulated substation")
    ax.plot(src_exp.value, src_exp.ratio, marker="s", lw=2.4, color=THERM_C,
            label="explicit source Z")
    ax.set_title("Source strength: flat when\nthe substation regulates",
                 fontsize=10.5, fontweight="bold")
    ax.set_xlabel("Short-circuit MVA", fontsize=10)
    ax.legend(frameon=False, fontsize=8.5)

    for a in axes:
        _clean(a)
    fig.suptitle(
        "One factor at a time: the archetypes could not separate these",
        fontsize=12.5, fontweight="bold",
    )
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(FIGDIR / "03_controlled.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_hunt(df):
    hunt_path = ROOT / "hunt_minimum.csv"
    hunted = pd.read_csv(hunt_path)["ratio"].iloc[0] if hunt_path.exists() else None

    fig, ax = plt.subplots(figsize=(10.5, 5.2))
    ax.hist(df.ratio, bins=28, color=VOLT_C, alpha=0.8, edgecolor="white")
    ax.axvline(1.0, color=INK, lw=1.8)
    ax.text(1.15, ax.get_ylim()[1] * 0.9, "counterexample would\nlie left of here",
            fontsize=9.5, color=INK)
    ax.axvline(df.ratio.min(), color=MUTED, ls="--", lw=1.5)
    ax.text(df.ratio.min() + 0.4, ax.get_ylim()[1] * 0.6,
            f"random minimum\n{df.ratio.min():.2f}x", fontsize=9, color=MUTED)
    if hunted is not None:
        ax.axvline(hunted, color=THERM_C, ls="--", lw=1.8)
        ax.text(hunted + 0.4, ax.get_ylim()[1] * 0.35,
                f"directed search\nminimum {hunted:.2f}x",
                fontsize=9, color=THERM_C)

    ax.set_xlabel("Hosting capacity \u00f7 Fast Track allowance", fontsize=11)
    ax.set_ylabel("Feeders", fontsize=11)
    ax.set_title(
        "Directed search beat random sampling and still found no counterexample",
        fontsize=12.5, fontweight="bold",
    )
    _clean(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "04_hunt.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    FIGDIR.mkdir(parents=True, exist_ok=True)
    reg = pd.read_csv(ROOT / "sweep_regulated.csv")
    exp = pd.read_csv(ROOT / "sweep_explicit.csv")
    both = pd.concat([reg, exp], ignore_index=True)

    fig_population(both)
    fig_confound(reg)
    fig_controlled()
    fig_hunt(both)
    print(f"ok  n={len(both)}  min ratio {both.ratio.min():.2f}x  "
          f"max {both.ratio.max():.2f}x  median {both.ratio.median():.2f}x")


if __name__ == "__main__":
    main()
