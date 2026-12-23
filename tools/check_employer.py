"""Fail if any shipped file names the maintainer's employer.

The employer is never written in this repository, not even in the checks that
look for it. It is recognised by the SHA-256 of its upper-cased short name, the
same way saturationpoint's tools/check_ships.py does it, so this guard keeps
working while the public tree stays free of the name. Every word of two to six
letters in every tracked text file is hashed and compared.

    python tools/check_employer.py              # scan the tree (CI)
    python tools/check_employer.py --self-test  # prove both guards still catch it

The self-test builds the real name at runtime from an encoded form, writes it
into a scratch file, and checks that this scanner and tariff-explorer's README
overclaim guard both catch it. CHECK_EMPLOYER_SHA256 points both guards at a
stand-in name instead.
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EMPLOYER_SHA256 = os.environ.get(
    "CHECK_EMPLOYER_SHA256",
    "cd23052ed4265b148e1d8c14f842d150d348fcd3a52ee838872651cc8ad8520c")
TEXT_EXT = {".py", ".md", ".csv", ".json", ".cff", ".toml", ".yml", ".yaml", ".txt", ".sh",
            ".sha256", ".cfg", ".ini"}
TEXT_NAMES = {"NOTICE", "LICENSE", "MANIFEST", ".zenodo.json", ".gitignore"}
WORD = re.compile(r"\b[A-Za-z]{2,6}\b")


def is_employer(word: str) -> bool:
    return hashlib.sha256(word.upper().encode()).hexdigest() == EMPLOYER_SHA256


def findings(text: str) -> list[int]:
    """Line numbers (1-based) whose words include the employer's short name."""
    hits = []
    for i, line in enumerate(text.splitlines(), 1):
        if any(is_employer(w) for w in set(WORD.findall(line))):
            hits.append(i)
    return hits


def tracked_files(root: Path) -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True,
                             check=True).stdout.decode()
        paths = [root / p for p in out.split("\0") if p]
    except (OSError, subprocess.CalledProcessError):
        paths = [p for p in root.rglob("*") if ".git" not in p.relative_to(root).parts]
    return [p for p in paths if p.is_file() and (p.suffix in TEXT_EXT or p.name in TEXT_NAMES)]


def scan(root: Path) -> list[str]:
    # Paths and line numbers only: printing the matched word would put the name
    # in a public CI log.
    out = []
    for p in tracked_files(root):
        text = p.read_text(encoding="utf-8", errors="replace")
        out += [f"{p.relative_to(root).as_posix()}:{n}" for n in findings(text)]
    return out


def _decoded_name() -> str:
    # The real short name, XOR-encoded so it never appears in the source.
    return bytes(b ^ 0x2A for b in bytes.fromhex("7a7a66")).decode()


def _overclaim_guard():
    path = ROOT / "tariff-explorer" / "tools" / "check_claims.py"
    spec = importlib.util.spec_from_file_location("tariff_check_claims", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def self_test() -> list[str]:
    errors = []
    name = _decoded_name()
    if not is_employer(name):
        errors.append("self-test: the encoded name no longer matches EMPLOYER_SHA256")
    if findings("Interconnection screens on a synthetic feeder.\n"):
        errors.append("self-test: clean text was flagged")
    for text in (f"Not affiliated with {name} Electric Utilities.\n",
                 f"see {name.lower()}'s tariff\n",
                 f"utility,{name},PA\n"):
        if findings(text) != [1]:
            errors.append(f"self-test: a spelling of the name was not caught ({len(text)} chars)")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "README.md").write_text("clean\n")
        (root / "data.csv").write_text(f"utility\nACME\n{name} Electric\n")
        (root / "figure.png").write_bytes(name.encode())  # binary files are not scanned
        if scan(root) != ["data.csv:3"]:
            errors.append(f"self-test: the tree scan returned {scan(root)}, expected data.csv:3")
    guard = _overclaim_guard()
    if not guard.employer_overclaim(f"These are {name}'s actual residential rates."):
        errors.append("self-test: tariff-explorer's overclaim guard missed the name")
    if not guard.employer_overclaim(f"these are {name.lower()}\u2019s actual rates"):
        errors.append("self-test: tariff-explorer's overclaim guard missed a curly apostrophe")
    if guard.employer_overclaim("These are ACME's actual rates."):
        errors.append("self-test: tariff-explorer's overclaim guard flagged another name")
    return errors


def main() -> int:
    if "--self-test" in sys.argv:
        errors = self_test()
        for e in errors:
            print(e)
        if not errors:
            print("employer guard self-test: both guards catch the name; clean text passes")
        return 1 if errors else 0
    hits = scan(ROOT)
    if hits:
        print("The maintainer's employer is named on these lines (word not printed):")
        for h in hits:
            print(f"  {h}")
        return 1
    print(f"no employer reference in {len(tracked_files(ROOT))} tracked text files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
