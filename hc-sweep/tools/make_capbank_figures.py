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
    print(f"ok  scored {len(ok)}  counterexamples {int(ce.sum())}  "
          f"median fixed/base {np.median(fixed):.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
