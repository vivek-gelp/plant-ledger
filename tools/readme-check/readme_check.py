"""Fails if a code folder has no README.md or one missing a required heading (framework rule)."""
import sys
from pathlib import Path

HEADINGS = ["## Purpose", "## Inputs", "## Outputs", "## How to run and test", "## Depends on",
            "## How it fails", "## Data freshness", "## Owner and status"]
ROOTS = ["data/sources", "data/schema", "layers", "features", "apps", "services/api", "services/jobs", "shared", "tools"]


def folders(root: Path):
    for r in ROOTS:
        base = root / r
        if not base.exists():
            continue
        if r in ("data/schema",):
            yield base
            continue
        for d in sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith((".", "__"))):
            yield d


def main(root: str = ".") -> int:
    bad = []
    for d in folders(Path(root)):
        f = d / "README.md"
        if not f.exists():
            bad.append(f"{d}: no README.md")
            continue
        text = f.read_text()
        bad += [f"{d}: missing '{h}'" for h in HEADINGS if h not in text]
    print("\n".join(bad) or "all folder READMEs complete")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
