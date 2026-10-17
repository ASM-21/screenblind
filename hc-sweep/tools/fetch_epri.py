"""Fetch EPRI's public test circuits at a pinned commit and verify every byte.

    python tools/fetch_epri.py            # fetch if needed, then verify
    python tools/fetch_epri.py --verify   # verify only; exit 1 on any mismatch

The circuits come from the DSS-Extensions mirror of the OpenDSS repository
(BSD license, EPRI). Only the test-circuit directory and the license file are
checked out, with git's sparse checkout, into data/epri/, which is not
committed. data/epri_manifest.sha256 is committed and lists the SHA-256 of
every file; a result in this repository is tied to those exact bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hcsweep.epri import COMMIT, DATA_DIR, LICENSE_FILE, MANIFEST, REPO_URL, SUBDIR  # noqa: E402


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def files(root: Path) -> list[Path]:
    out = sorted(p for p in (root / SUBDIR).rglob("*") if p.is_file())
    return [root / LICENSE_FILE] + out


def manifest_lines(root: Path) -> list[str]:
    return [f"{sha256(p)}  {p.relative_to(root).as_posix()}" for p in files(root)]


def verify(root: Path = DATA_DIR) -> list[str]:
    """Problems found, empty if every file matches the manifest exactly."""
    if not MANIFEST.exists():
        return [f"missing manifest {MANIFEST}"]
    want = {}
    for line in MANIFEST.read_text().splitlines():
        digest, rel = line.split("  ", 1)
        want[rel] = digest
    problems = []
    for rel, digest in want.items():
        p = root / rel
        if not p.exists():
            problems.append(f"missing {rel}")
        elif sha256(p) != digest:
            problems.append(f"changed {rel}")
    have = {p.relative_to(root).as_posix() for p in files(root)} if (root / SUBDIR).exists() else set()
    problems += [f"unexpected {rel}" for rel in sorted(have - set(want))]
    return problems


def fetch(root: Path = DATA_DIR):
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "tst"
        run = lambda *a: subprocess.run(a, cwd=repo, check=True, capture_output=True)  # noqa: E731
        repo.mkdir()
        run("git", "init", "-q")
        run("git", "remote", "add", "origin", REPO_URL)
        run("git", "config", "core.sparseCheckout", "true")
        (repo / ".git" / "info" / "sparse-checkout").write_text(f"/{LICENSE_FILE}\n/{SUBDIR}/\n")
        run("git", "fetch", "-q", "--depth", "1", "origin", COMMIT)
        run("git", "checkout", "-q", "FETCH_HEAD")
        if root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True)
        shutil.copy2(repo / LICENSE_FILE, root / LICENSE_FILE)
        shutil.copytree(repo / SUBDIR, root / SUBDIR)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--verify", action="store_true", help="verify only, do not fetch")
    ap.add_argument("--write-manifest", action="store_true",
                    help="record the fetched files as the manifest (maintainers only)")
    args = ap.parse_args(argv)

    if not args.verify and verify():
        print(f"fetching {REPO_URL} at {COMMIT[:12]}")
        fetch()
    if args.write_manifest:
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text("\n".join(manifest_lines(DATA_DIR)) + "\n")
        print(f"wrote {MANIFEST}")
    problems = verify()
    if problems:
        print("EPRI circuits do not match the manifest:")
        for p in problems[:20]:
            print("  " + p)
        return 1
    n = len(MANIFEST.read_text().splitlines())
    print(f"EPRI circuits verified: {n} files match data/epri_manifest.sha256 (commit {COMMIT[:12]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
