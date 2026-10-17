"""Claim 10: the hosting-capacity claims on EPRI's public test circuits.

    python tools/fetch_epri.py                  # once: the circuits, verified
    python tools/run_epri.py --part distributed # ~2 min: 30 rows
    python tools/run_epri.py --part nodal       # ~1 h: every three-phase primary bus
    python tools/run_epri.py --part merge       # write the committed results files

Both parts are resumable and can be split by circuit (`--circuit ckt5`), so two
processes can run side by side. Partial rows land in data/epri_runs/, which is
not committed; `--part merge` sorts them into epri_circuits.csv,
epri_distributed.csv and epri_nodal.csv at the study root, deterministically.
The design is registered in docs/PREREGISTRATION-EPRI.md.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from hcsweep import epri  # noqa: E402
from hcsweep.dssfeeder import CAP_CONFIGS  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "data" / "epri_runs"
FLUSH_EVERY = 20
# Nodal sensitivity for the flat-shape circuits, banks out: the two
# non-reference minimum-load levels.
NODAL_SENSITIVITY = ("m20", "m55")


def nodal_plan(c, f):
    """(config, label, fraction, reference) for every nodal run on a circuit."""
    plan = []
    for label, frac, ref in epri.levels(c, f):
        if ref:
            plan += [(cfg, label, frac, True) for cfg in epri.NODAL_CONFIGS]
        elif label in NODAL_SENSITIVITY:
            plan.append(("none", label, frac, False))
    return plan


def inventory_row(c) -> dict:
    f = epri.load_feeder(c)
    row = {"circuit": c.key, "note": c.note}
    row.update({k: v for k, v in f.inventory().items() if k not in ("circuit",)})
    ll = f.light_load(min_load_frac=epri.REFERENCE_FLAT_FRAC)
    row.update(peak_kw=ll["peak_kw"], flat_shapes=ll["flat"],
               own_min_frac=float("nan") if ll["flat"] else ll["min_frac"],
               light_load_hour=ll["hour"])
    return row


def _append(path: Path, rows: list[dict]):
    if not rows:
        return
    new = not path.exists()
    with path.open("a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        if new:
            w.writeheader()
        w.writerows(rows)


def _done(path: Path, keys: list[str]) -> set:
    if not path.exists():
        return set()
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    return set(map(tuple, df[keys].values.tolist()))


def rows_distributed(c):
    path = RUNS / f"distributed_{c.key}.csv"
    done = _done(path, ["config", "level"])
    f = epri.load_feeder(c)
    for label, frac, ref in epri.levels(c, f):
        for cfg in CAP_CONFIGS:
            if (cfg, label) in done:
                continue
            row = epri.distributed_row(c, cfg, label, frac, ref)
            _append(path, [row])
            print(f"  {c.key} {cfg:8s} {label}: {row['ratio']:.3f}x ({row['binding']})", flush=True)


def rows_nodal(c):
    path = RUNS / f"nodal_{c.key}.csv"
    f = epri.load_feeder(c)
    buses = f.three_phase_primary_buses()
    rpu = epri.path_resistance_pu(c)
    for cfg, label, frac, ref in nodal_plan(c, f):
        done = {b for (k, l, b) in _done(path, ["config", "level", "bus"]) if (k, l) == (cfg, label)}
        if len(done) == len(buses):
            continue
        batch = []
        for row in epri.nodal_rows(c, cfg, label, frac, ref, rpu, skip=done):
            batch.append(row)
            if len(batch) >= FLUSH_EVERY:
                _append(path, batch)
                batch = []
        _append(path, batch)
        print(f"  {c.key} {cfg} {label}: {len(buses)} buses", flush=True)


ORDER = {c.key: i for i, c in enumerate(epri.CIRCUITS)}


def merge():
    inv = pd.DataFrame([inventory_row(c) for c in epri.CIRCUITS])
    inv.to_csv(ROOT / "epri_circuits.csv", index=False)
    for part, keys in (("distributed", ["config", "level"]), ("nodal", ["config", "level", "bus"])):
        frames = [pd.read_csv(p) for p in sorted(RUNS.glob(f"{part}_*.csv"))]
        if not frames:
            continue
        df = pd.concat(frames, ignore_index=True)
        df = df.drop_duplicates(subset=["circuit"] + keys, keep="first")
        df["_o"] = df["circuit"].map(ORDER)
        df["level"] = df["level"].astype(str)
        df = df.sort_values(["_o"] + keys).drop(columns="_o")
        df.to_csv(ROOT / f"epri_{part}.csv", index=False)
        print(f"wrote epri_{part}.csv: {len(df)} rows")
    print(f"wrote epri_circuits.csv: {len(inv)} circuits")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--part", choices=["distributed", "nodal", "merge"], required=True)
    ap.add_argument("--circuit", action="append", help="limit to these circuits")
    args = ap.parse_args(argv)
    if not epri.available():
        print("EPRI circuits not found; run tools/fetch_epri.py first")
        return 1
    RUNS.mkdir(parents=True, exist_ok=True)
    chosen = [epri.circuit(k) for k in args.circuit] if args.circuit else list(epri.CIRCUITS)
    if args.part == "merge":
        merge()
        return 0
    for c in chosen:
        (rows_distributed if args.part == "distributed" else rows_nodal)(c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
