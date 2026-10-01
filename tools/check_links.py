"""Fail if any relative link or image in the repository's Markdown is broken.

Added when the long-form method narrative moved from each README into docs/,
which silently broke every relative link it contained. Nothing else in the
build would have noticed. External URLs are not fetched (CI should not depend
on third-party uptime); only paths inside the repository are checked.

    python tools/check_links.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
SKIP_DIRS = {".git", ".venv", ".venv-verify", "node_modules"}


def main() -> int:
    broken, checked = [], 0
    for md in sorted(ROOT.rglob("*.md")):
        if any(part in SKIP_DIRS for part in md.parts):
            continue
        text = md.read_text(encoding="utf-8")
        # Ignore links inside fenced code blocks.
        text = re.sub(r"```.*?```", "", text, flags=re.S)
        for target in LINK.findall(text):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                continue
            path = target.split("#", 1)[0]
            if not path:
                continue
            checked += 1
            if not (md.parent / path).resolve().exists():
                broken.append(f"{md.relative_to(ROOT)}: {target}")
    # Every committed figure must be shown somewhere a reader will see it. All
    # 18 figures were once invisible: produced, verified, and embedded nowhere.
    shown = set()
    for md in ROOT.rglob("*.md"):
        if any(part in SKIP_DIRS for part in md.parts):
            continue
        for target in LINK.findall(md.read_text(encoding="utf-8")):
            if not re.match(r"^[a-z][a-z0-9+.-]*:", target):
                shown.add((md.parent / target.split("#", 1)[0]).resolve())
    for png in sorted(ROOT.glob("*/figures/*.png")):
        if png.resolve() not in shown:
            broken.append(f"{png.relative_to(ROOT)}: figure exists but is shown nowhere")

    if broken:
        print(f"{len(broken)} broken relative link(s) or orphaned figure(s):")
        for b in broken:
            print("  -", b)
        return 1
    print(f"all {checked} relative links resolve; every figure is shown")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
