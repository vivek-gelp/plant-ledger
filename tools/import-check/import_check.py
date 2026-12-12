"""Fails when a folder imports against the one-way rule or reaches into another folder's internals.

Tiers, lowest first: shared, data/sources, features, apps, services/jobs.
A folder may import its own modules, and the public entry file of any folder in shared
or in a lower tier. Features may not import other features, so each can be deleted alone.
A folder's entry file is the top-level module named after it, or its only top-level module.
Tests (test_*.py) may wire several folders together but still use entry files only.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TIERS = {"shared": 0, "data/sources": 1, "features": 2, "apps": 3, "services/jobs": 4}
# Files allowed to cross tiers, each with its reason.
EXEMPT = {
    "apps/web/scripts/make_fixture.py": "build tool: runs the jobs to write the bundled sample data",
}


def entry_of(d):
    top = sorted(p.stem for p in d.glob("*.py") if not p.stem.startswith("test_") and p.stem != "conftest")
    named = d.name.replace("-", "_")
    if named in top:
        return named
    return top[0] if len(top) == 1 else None


def units(root=ROOT):
    """Every unit folder: (folder path, tier name, entry module name, internal module names)."""
    out = []
    for tier in TIERS:
        base = root / tier
        if not base.is_dir():
            continue
        for d in sorted(p for p in base.iterdir() if p.is_dir()):
            entry = entry_of(d)
            mods = {p.stem for p in d.rglob("*.py") if "node_modules" not in p.parts}
            out.append((d, tier, entry, mods - {entry}))
    return out


def imported_names(path):
    tree = ast.parse(path.read_text(), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.lineno, node.module.split(".")[0]


def check(root=ROOT):
    us = units(root)
    entries = {e: (d, t) for d, t, e, _ in us if e}
    internals = {}
    for d, t, _, mods in us:
        for m in mods:
            if not m.startswith("test_") and m != "conftest":
                internals.setdefault(m, d)
    problems = []
    for d, tier, entry, mods in us:
        own = mods | {entry}
        for f in d.rglob("*.py"):
            rel = str(f.relative_to(root))
            if "node_modules" in f.parts or rel in EXEMPT:
                continue
            is_test = f.stem.startswith("test_")
            for line, name in imported_names(f):
                if name in own:
                    continue
                where = f"{f.relative_to(root)}:{line}"
                if name in entries:
                    od, ot = entries[name]
                    if ot == "shared" or is_test:
                        continue
                    if tier == "shared" or TIERS[ot] > TIERS[tier]:
                        problems.append(f"{where}: {tier} may not import {od.relative_to(root)} (dependencies run one way)")
                    elif ot == tier == "features":
                        problems.append(f"{where}: feature imports another feature {od.relative_to(root)}")
                elif name in internals:
                    problems.append(f"{where}: imports {name}, an internal of {internals[name].relative_to(root)}; use its entry file")
    return problems


if __name__ == "__main__":
    found = check()
    for p in found:
        print(p)
    print(f"import check: {len(found)} problem(s)")
    sys.exit(1 if found else 0)
