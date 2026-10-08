"""Regenerate every stored result the bisection audit flagged, with the fixed code.

    python tools/apply_audit.py           # rewrite flagged rows, log to audit_corrections.csv
    python tools/apply_audit.py --check   # exit 1 if any flagged row is still uncorrected

SYNTHETIC. Replays the stored feeders from their seeds.

tools/audit_bisection.py re-walks every stored hosting capacity from zero and
flags any whose path crosses a limit below the reported size. The searches now
return the first violation (hcsweep.hosting.first_violation), so a flagged row
is corrected by recomputing it with the same function that produced it, not by
editing a number. Only flagged rows are touched; the fix leaves every other
result unchanged, which tests check. Each change is logged with the old and new
value. A flagged row in a results file this tool has no handler for stops the
run rather than being skipped.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from hcsweep.hosting import hosting_capacity  # noqa: E402
from hcsweep.siting import der_buses  # noqa: E402

LOG = ROOT / "audit_corrections.csv"


def patch_csv(path: Path, key: dict, updates: dict) -> dict:
    """Rewrite the cells in `updates` on the one row matching `key`, leaving
    every other byte of the file as it was. Returns the old values.

    Re-serialising a whole frame reformats floats on rows that did not change,
    which would bury a one-row correction to a pre-registered data file in an
    unrelated diff."""
    import csv
    import io
    lines = path.read_text().splitlines(keepends=True)
    header = next(csv.reader([lines[0]]))
    col = {c: i for i, c in enumerate(header)}
    hits = []
    for n, line in enumerate(lines[1:], start=1):
        cells = next(csv.reader([line]))
        if all(cells[col[k]] == str(v) for k, v in key.items()):
            hits.append((n, cells))
    if len(hits) != 1:
        raise SystemExit(f"{path.name}: {len(hits)} rows match {key}")
    n, cells = hits[0]
    old = {}
    for c, v in updates.items():
        old[c] = cells[col[c]]
        cells[col[c]] = repr(v) if isinstance(v, float) else str(v)
    buf = io.StringIO()
    csv.writer(buf, lineterminator=lines[n][len(lines[n].rstrip("\r\n")):] or "\n").writerow(cells)
    lines[n] = buf.getvalue()
    path.write_text("".join(lines))
    return old


def _siting(rows: pd.DataFrame) -> list[dict]:
    from run_siting import replay
    path = ROOT / "siting_sweep.csv"
    log = []
    for tag in rows.tag.unique():
        specs = {int(r.draw_index): s for r, s in replay(tag)}
        for _, a in rows[rows.tag == tag].iterrows():
            d, cfg = int(a.draw_index), a.config
            res = hosting_capacity(specs[d], der_buses=der_buses(specs[d], cfg))
            updates = {f"hc_{cfg}_mw": float(res.hosting_mw), f"binding_{cfg}": res.binding}
            old = patch_csv(path, {"tag": tag, "draw_index": d}, updates)
            for col, new in updates.items():
                log.append({"file": path.name, "tag": tag, "draw_index": d, "config": cfg,
                            "column": col, "old": old[col], "new": new})
    return log


HANDLERS = {"audit_siting.csv": _siting}


def flagged() -> dict[str, pd.DataFrame]:
    out = {}
    for path in sorted(ROOT.glob("audit_*.csv")):
        if path.name == LOG.name:
            continue
        a = pd.read_csv(path)
        bad = a[a.skipped_violation.astype(bool)]
        if len(bad):
            out[path.name] = bad
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    found = flagged()
    unhandled = sorted(set(found) - set(HANDLERS))
    if unhandled:
        print(f"flagged rows in {unhandled} have no correction handler; add one")
        return 1
    if args.check:
        if found:
            print(f"{sum(len(v) for v in found.values())} flagged row(s) not yet corrected and re-audited")
            return 1
        print("no stored result skips a violation")
        return 0
    log = []
    for name, rows in found.items():
        log += HANDLERS[name](rows)
        # The audit rows for corrected results are now stale. Drop them so a
        # resumed audit run re-checks exactly these rows against the new values.
        audit = pd.read_csv(ROOT / name)
        audit.drop(index=rows.index).to_csv(ROOT / name, index=False)
    if log:
        prior = pd.read_csv(LOG) if LOG.exists() else pd.DataFrame()
        pd.concat([prior, pd.DataFrame(log)], ignore_index=True).to_csv(LOG, index=False)
    for entry in log:
        print(f"{entry['file']} {entry['tag']} {entry['draw_index']} {entry['config']} "
              f"{entry['column']}: {entry['old']} -> {entry['new']}")
    print(f"corrected {len(log)} value(s); re-run tools/audit_bisection.py on the same "
          f"targets, which re-audits only these rows, then --check")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
