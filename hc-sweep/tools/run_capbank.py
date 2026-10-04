"""Resumable sweep: hosting capacity with a capacitor bank, paired per feeder.

Each kept feeder is evaluated three ways on the same spec: no bank, a fixed
(or time-clocked) bank, and a voltage-controlled bank. Bank size is drawn per
feeder from its own seed, so results do not depend on chunk size.

    python tools/run_capbank.py --target 90 --chunk 20
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hcsweep.capbank import CapBank, hosting_capacity_capbank  # noqa: E402
from hcsweep.feeder import baseline_feasible  # noqa: E402
from hcsweep.hosting import hosting_capacity  # noqa: E402
from hcsweep.sweep import sample_spec  # noqa: E402

sys.path.insert(0, str(ROOT / "tools"))
from add_headroom import headroom  # noqa: E402

KVAR_FRAC_RANGE = (0.3, 1.0)  # of peak reactive load


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=int, default=90)
    ap.add_argument("--chunk", type=int, default=20)
    ap.add_argument("--seed", type=int, default=59)
    ap.add_argument("--out", default="capbank_sweep.csv")
    args = ap.parse_args()

    out = ROOT / args.out
    existing = pd.read_csv(out) if out.exists() else pd.DataFrame()
    kept = len(existing)
    if kept >= args.target:
        print(f"already have {kept}/{args.target}")
        return 0

    consumed = int(existing["draw_index"].max()) + 1 if kept else 0
    rng = np.random.default_rng(args.seed)
    for _ in range(consumed):
        sample_spec(rng)

    rows, draw, t0 = [], consumed, time.time()
    while len(rows) < args.chunk and kept + len(rows) < args.target:
        spec = sample_spec(rng)
        if baseline_feasible(spec)[0]:
            u = np.random.default_rng(args.seed * 100_003 + draw).random()
            frac = KVAR_FRAC_RANGE[0] + u * (KVAR_FRAC_RANGE[1] - KVAR_FRAC_RANGE[0])
            base = hosting_capacity(spec)
            fixed = hosting_capacity_capbank(spec, CapBank(kvar_frac=frac, mode="fixed"))
            volt = hosting_capacity_capbank(spec, CapBank(kvar_frac=frac, mode="voltage"))
            row = dict(spec.summary())
            row.update(
                draw_index=draw,
                ltc_setpoint_pu=spec.ltc_setpoint_pu,
                min_daytime_load_frac=spec.min_daytime_load_frac,
                kvar_frac=frac,
                cap_mvar=fixed["cap_mvar"],
                ratio_base=base.ratio,
                binding_base=base.binding,
                ratio_fixed=fixed["ratio"],
                binding_fixed=fixed["binding"],
                misapplied_fixed=fixed["misapplied"],
                ratio_voltage=volt["ratio"],
                binding_voltage=volt["binding"],
                misapplied_voltage=volt["misapplied"],
                headroom_fixed_pu=headroom(spec, frac),
            )
            rows.append(row)
        draw += 1

    frame = pd.concat([existing, pd.DataFrame(rows)], ignore_index=True)
    frame.to_csv(out, index=False)
    print(f"+{len(rows)} kept ({len(frame)}/{args.target}), draws {draw}, "
          f"{time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
