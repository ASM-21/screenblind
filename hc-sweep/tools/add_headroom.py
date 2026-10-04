"""Add light-load voltage headroom to a capacitor-bank sweep file.

Headroom is the gap between 1.05 pu and the highest bus voltage at minimum
daytime load with the fixed bank in service and no solar connected. Claims 6
and 7 report counterexamples by headroom, so this column is load-bearing.

It was originally added to capbank_sweep.csv by an uncommitted one-off script,
which meant a fresh run of run_capbank.py produced a file the claim guard
could not read. This tool is that computation, committed, and a test checks
it reproduces the column already in capbank_sweep.csv.

    python tools/add_headroom.py --file capbank_sweep.csv --seed 59
    python tools/add_headroom.py --file capbank_holdout.csv --seed 61
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hcsweep.capbank import CapBank, _build, _solve  # noqa: E402
from hcsweep.feeder import V_MAX_PU, FeederSpec  # noqa: E402
from hcsweep.sweep import sample_spec  # noqa: E402


def replay_specs(draws: set[int], seed: int) -> dict[int, FeederSpec]:
    rng = np.random.default_rng(seed)
    out = {}
    for i in range(max(draws) + 1):
        s = sample_spec(rng)
        if i in draws:
            out[i] = s
    return out


def headroom(spec: FeederSpec, kvar_frac: float) -> float:
    bank = CapBank(kvar_frac=kvar_frac, mode="fixed")
    net, _, bus, shunt = _build(spec, bank, spec.min_daytime_load_frac)
    if not _solve(net, bus, shunt, bank):
        return float("nan")
    return V_MAX_PU - float(net.res_bus.vm_pu.max())


def compute(frame: pd.DataFrame, seed: int) -> pd.Series:
    specs = replay_specs(set(int(i) for i in frame.draw_index), seed)
    vals = []
    for _, row in frame.iterrows():
        s = specs[int(row.draw_index)]
        if abs(s.length_km - row.length_km) > 1e-9:
            raise SystemExit(f"spec replay mismatch at draw {row.draw_index}: wrong seed?")
        vals.append(headroom(s, float(row.kvar_frac)))
    return pd.Series(vals, index=frame.index, name="headroom_fixed_pu")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--seed", type=int, required=True)
    args = ap.parse_args()
    path = ROOT / args.file
    frame = pd.read_csv(path)
    frame["headroom_fixed_pu"] = compute(frame, args.seed)
    frame.to_csv(path, index=False)
    print(f"wrote headroom_fixed_pu for {len(frame)} feeders to {args.file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
