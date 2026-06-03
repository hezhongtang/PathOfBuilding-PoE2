#!/usr/bin/env python3
"""check_coverage.py — Measure A/B/C translation match rates against PoB2 source data.

Reads the generated Lua dictionaries (src/zhCN/*.lua) and checks hit rates
against the actual English strings in PoB2's data files.

Usage: python3 tools/check_coverage.py [SRC_DIR] [DICT_DIR]
  SRC_DIR   — PathOfBuilding-PoE2 source root (default: .)
  DICT_DIR  — Generated Lua dictionaries (default: src/zhCN)

Exit code 0 if B-class >= 80%, else 1.
"""
import os
import re
import sys


def parse_lua_dict(path: str) -> dict[str, str]:
    """Parse a Lua return-table file into {key: value}.

    Only handles the simple [key] = value format produced by csv2lua.py.
    """
    result: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r'\s*\["(.+?)"\]\s*=\s*"(.*)",?\s*$', line)
            if m:
                result[m.group(1)] = m.group(2)
    return result


def _src_path(src_dir: str, *parts: str) -> str:
    """Resolve path under src_dir/src/ — all PoB2 Lua data lives there."""
    return os.path.join(src_dir, "src", *parts)


def extract_stat_templates(src_dir: str) -> set[str]:
    """Extract B-class template strings from StatDescriptions/*.lua.

    These are the `text` fields containing {0}/{} placeholders that
    StatDescriber uses as lookup keys before gsub fill.
    """
    templates: set[str] = set()
    stat_dir = _src_path(src_dir, "Data", "StatDescriptions")
    if not os.path.isdir(stat_dir):
        return templates

    for fname in os.listdir(stat_dir):
        if not fname.endswith(".lua"):
            continue
        with open(os.path.join(stat_dir, fname), encoding="utf-8") as f:
            content = f.read()
        # Match text="..." fields — these are the template strings
        for m in re.finditer(r'text\s*=\s*"((?:[^"\\]|\\.)*)"', content):
            text = m.group(1)
            # Only count templates with placeholders (B-class)
            if re.search(r'\{[0-9]*\}', text):
                templates.add(text)
    return templates


def extract_gem_names(src_dir: str) -> set[str]:
    """Extract A-class gem names from Data/Gems.lua."""
    names: set[str] = set()
    gems_path = _src_path(src_dir, "Data", "Gems.lua")
    if not os.path.isfile(gems_path):
        return names
    with open(gems_path, encoding="utf-8") as f:
        for m in re.finditer(r'\bname\s*=\s*"([^"]+)"', f.read()):
            names.add(m.group(1))
    return names


def extract_tree_node_names(src_dir: str) -> set[str]:
    """Extract A-class tree node names from the latest TreeData/*/tree.lua."""
    names: set[str] = set()
    tree_dir = _src_path(src_dir, "TreeData")
    if not os.path.isdir(tree_dir):
        return names

    # Pick the highest version directory that contains tree.lua
    versions = sorted(
        d for d in os.listdir(tree_dir)
        if os.path.isdir(os.path.join(tree_dir, d))
        and os.path.isfile(os.path.join(tree_dir, d, "tree.lua"))
    )
    if not versions:
        return names

    tree_path = os.path.join(tree_dir, versions[-1], "tree.lua")
    if not os.path.isfile(tree_path):
        return names

    with open(tree_path, encoding="utf-8") as f:
        for m in re.finditer(r'\bname\s*=\s*"([^"]+)"', f.read()):
            name = m.group(1)
            # Skip class/ascendancy names (uppercase words or single words)
            if name and not name.startswith("Art/"):
                names.add(name)
    return names


def extract_tree_stat_strings(src_dir: str) -> set[str]:
    """Extract C-class finished stat strings from tree node stats arrays."""
    strings: set[str] = set()
    tree_dir = _src_path(src_dir, "TreeData")
    if not os.path.isdir(tree_dir):
        return strings

    versions = sorted(
        d for d in os.listdir(tree_dir)
        if os.path.isdir(os.path.join(tree_dir, d))
        and os.path.isfile(os.path.join(tree_dir, d, "tree.lua"))
    )
    if not versions:
        return strings

    tree_path = os.path.join(tree_dir, versions[-1], "tree.lua")
    if not os.path.isfile(tree_path):
        return strings

    with open(tree_path, encoding="utf-8") as f:
        content = f.read()

    # Match stats={ [1]="...", [2]="...", } blocks (multiline, lazy)
    for m in re.finditer(r'stats=\{([\s\S]*?)\n\t\t\t\}', content):
        block = m.group(1)
        for sm in re.finditer(r'"([^"]+)"', block):
            strings.add(sm.group(1))
    return strings


def measure_hit_rate(needles: set[str], haystack: dict[str, str]) -> tuple[int, int, list[str]]:
    """Return (hits, total, sample_misses) for needles found in haystack keys."""
    hits = sum(1 for n in needles if n in haystack)
    misses = [n for n in needles if n not in haystack]
    sample = misses[:10]
    return hits, len(needles), sample


def main(src_dir: str, dict_dir: str) -> int:
    # Load dictionaries
    dicts: dict[str, dict[str, str]] = {}
    for name in ("stats", "gems", "items", "tree", "ui", "config"):
        path = os.path.join(dict_dir, f"{name}.lua")
        if os.path.isfile(path):
            dicts[name] = parse_lua_dict(path)
            print(f"  Loaded {name}.lua: {len(dicts[name])} entries")

    if not dicts:
        print("ERROR: No dictionary files found in", dict_dir)
        return 2

    # --- B-class: StatDescriber templates ---
    print("\n=== B-class: StatDescriber templates (critical gate) ===")
    templates = extract_stat_templates(src_dir)
    print(f"  PoB2 source templates with placeholders: {len(templates)}")
    if templates:
        hits, total, sample_misses = measure_hit_rate(templates, dicts.get("stats", {}))
        pct = hits / total * 100 if total else 0
        print(f"  Match: {hits}/{total} = {pct:.1f}%")
        if sample_misses:
            print(f"  Sample misses:")
            for s in sample_misses:
                print(f"    - {s[:100]!r}")

    # --- A-class: Gem names ---
    print("\n=== A-class: Name injection (gems + tree nodes) ===")
    gem_names = extract_gem_names(src_dir)
    if gem_names:
        hits, total, sample_misses = measure_hit_rate(gem_names, dicts.get("gems", {}))
        pct = hits / total * 100 if total else 0
        print(f"  Gem names: {hits}/{total} = {pct:.1f}%")
        if sample_misses:
            print(f"  Sample misses:")
            for s in sample_misses[:5]:
                print(f"    - {s!r}")

    tree_names = extract_tree_node_names(src_dir)
    if tree_names:
        hits, total, sample_misses = measure_hit_rate(tree_names, dicts.get("tree", {}))
        pct = hits / total * 100 if total else 0
        print(f"  Tree node names: {hits}/{total} = {pct:.1f}%")
        if sample_misses:
            print(f"  Sample misses:")
            for s in sample_misses[:5]:
                print(f"    - {s!r}")

    # --- C-class: Finished tree stat strings ---
    print("\n=== C-class: Finished string lookup (tree stats) ===")
    tree_stats = extract_tree_stat_strings(src_dir)
    print(f"  PoB2 tree stat strings: {len(tree_stats)}")
    if tree_stats:
        hits, total, sample_misses = measure_hit_rate(tree_stats, dicts.get("tree", {}))
        pct = hits / total * 100 if total else 0
        print(f"  Match: {hits}/{total} = {pct:.1f}%")
        if sample_misses:
            print(f"  Sample misses:")
            for s in sample_misses[:5]:
                print(f"    - {s[:100]!r}")

    # --- Gate check ---
    print("\n=== GATE CHECK ===")
    if templates:
        b_pct = sum(1 for t in templates if t in dicts.get("stats", {})) / len(templates) * 100
        if b_pct >= 80:
            print(f"  B-class {b_pct:.1f}% >= 80% → PASS ✓")
            return 0
        else:
            print(f"  B-class {b_pct:.1f}% < 80% → FAIL ✗")
            print("  Action: StatDescriber approach may need adjustment.")
            return 1
    else:
        print("  No templates found — cannot evaluate gate")
        return 2


if __name__ == "__main__":
    src_dir = sys.argv[1] if len(sys.argv) > 1 else "."
    dict_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(src_dir, "src", "zhCN")
    # Source data is under src_dir/src/; dict is under src_dir/src/zhCN/
    sys.exit(main(src_dir, dict_dir))
