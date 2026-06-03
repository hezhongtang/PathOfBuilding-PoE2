# PoB Chinese Localization Plugin Implementation Plan (v3)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **v3 revision:** Fixed two execution blockers from v2: `Translate:Init()` now runs inside `main:Init()` after `main:DetectUnicodeSupport()` instead of at `Main.lua` top level, and dictionaries are generated under `src/zhCN/` so `LoadModule("zhCN/...")` resolves in PoB's `src` runtime context.

> **v2 revision:** Rewritten after verifying every assumption against the real codebase. The core change: stat/mod/skill/monster descriptions are translated at the **template layer** (`StatDescriber.lua`, Task 5) instead of by full-string dictionary lookup (which would 100% miss every value-bearing line). See the design spec's "v1 → v2" appendix. All file/line references below are verified against the current tree.

**Goal:** Build a Chinese localization plugin for PathOfBuilding-PoE2 using a three-layer translation architecture: (A) inject `cnName`/`cnLabel`/`cnDn` into data objects for fixed names, (B) patch `StatDescriber` to swap English stat templates for Chinese ones before value substitution, (C) full-string lookup for fixed-value passive-tree descriptions.

**Architecture:** `src/Modules/Translate.lua` loads six generated dictionaries from `src/zhCN/`, injects display-only `cn*` fields after `main:DetectUnicodeSupport()`, and exposes `T`/`Name`/`NodeName`/`Label`/`TranslateTemplate` helpers. Dynamic stat text is translated once at the `StatDescriber` template layer; UI files only opt into translated display strings and never mutate English logic keys.

**Tech Stack:** Lua (LuaJIT runtime), Python 3 (build tool), CSV → Lua data pipeline

---

## Architecture facts (verified — do not re-derive)

| # | Fact | Evidence |
|---|------|----------|
| F1 | Descriptions are formatted via `desc.text:gsub("{(%d)}", …)` (template + value fill) | `src/Modules/StatDescriber.lua:277` |
| F2 | PoB modules expose themselves as **globals**; `LoadModule(...)` return is usually ignored | `src/Modules/Main.lua:20`, `main = new(...)` `:50` |
| F3 | `displayStats` is a **local**, returned as `build.displayStats` | `BuildDisplayStats.lua:10,263`; `Build.lua:310` |
| F4 | Tree renders `node.dn`; `node.dn` is ALSO used in logic (`dn=="Intelligence"`) | `PassiveTreeView.lua:1554`, `:558` |
| F5 | `node.sd = node.stats` — pre-formatted fixed-value strings | `PassiveTree.lua:196` |
| F6 | Gem dropdown `gemData` is a direct ref into `build.data.gems` | `GemSelectControl.lua:100,106` |
| F7 | PoB already detects Unicode → `main.unicode` | `Main.lua:287` |
| F8 | `Launch.lua` loads `Modules/Main` from the `src` runtime context | `Launch.lua:71`, `HeadlessWrapper.lua:124-132` |

---

## File Structure

| Action | Path | Responsibility |
|--------|------|----------------|
| Create | `tools/csv2lua.py` | Convert CSV translations → Lua dictionaries (preserve `{0}` placeholders) |
| Create | `tools/check_coverage.py` | Measure A/B/C match rates against real PoE2 data |
| Create | `tests/test_csv2lua.py` | Unit tests for csv2lua |
| Create | `src/zhCN/{gems,items,stats,tree,ui,config}.lua` | Translation dictionaries resolved by `LoadModule("zhCN/...")` |
| Create | `src/Modules/Translate.lua` | Core translation module (global) |
| Modify | `src/Modules/Main.lua:20,53-54` | `Translate = LoadModule(...)` + `Translate:Init()` inside `main:Init()` |
| Modify | `src/Modules/StatDescriber.lua:277` | **B-class core**: swap to Chinese template before fill |
| Modify | `src/Classes/GemSelectControl.lua:344,448,625,636,654,664` | Gem cnName in dropdown/select/sort |
| Modify | `src/Modules/Build.lua:310` | Inject `cnLabel` into `build.displayStats` |
| Modify | `src/Classes/CalcSectionControl.lua:246,248` | Section header via `Translate:Label` (label is also a logic key at :22) |
| Modify | `src/Modules/Build.lua:1779-1864` | Hardcoded sidebar labels via `Translate:T` |
| Modify | `src/Classes/PassiveTreeView.lua:1554,1556` | Node name via `NodeName`; `node.cnSd` for stats |
| Modify | `src/Modules/Main.lua:315` (`main:LoadTree`) | Inject tree nodes after load |
| Modify | `src/Classes/Tooltip.lua:119` | Per-line fallback translation |
| Modify | `src/Classes/ItemListControl.lua:128`, `ItemDBControl.lua:318` | Unique/relic item names in list rows (rarity-gated) |
| Modify | `src/Classes/ConfigTab.lua:160,544` | Config option labels via `Translate:T` |

---

## Task 1: Build csv2lua.py conversion tool

**Files:** Create `tools/csv2lua.py`, `tests/test_csv2lua.py`

This is the data pipeline — it must work before anything else. **Critical:** `{0}`/`{}`/`{:+d}` placeholders in B-class templates must pass through unchanged.

- [ ] **Step 1: Write the test file**

```python
# tests/test_csv2lua.py
import pytest
from tools.csv2lua import csv_to_dict, lua_str, write_lua, merge_csvs


class TestCsvToDict:
    def test_basic_translation(self, tmp_path):
        f = tmp_path / "test.csv"
        f.write_text('"English Text","中文文本"\n', encoding="utf-8")
        assert csv_to_dict(str(f)) == {"English Text": "中文文本"}

    def test_skips_empty_translation(self, tmp_path):
        f = tmp_path / "test.csv"
        f.write_text('"English Text",""\n"Another One","另一个"\n', encoding="utf-8")
        assert csv_to_dict(str(f)) == {"Another One": "另一个"}

    def test_skips_empty_key(self, tmp_path):
        f = tmp_path / "test.csv"
        f.write_text('"","中文"\n"Valid","有效"\n', encoding="utf-8")
        assert csv_to_dict(str(f)) == {"Valid": "有效"}

    def test_preserves_placeholders(self, tmp_path):
        # B-class templates MUST keep {0} intact on both sides
        f = tmp_path / "test.csv"
        f.write_text('"{0}% increased Fire Damage","火焰伤害提高 {0}%"\n', encoding="utf-8")
        result = csv_to_dict(str(f))
        assert result["{0}% increased Fire Damage"] == "火焰伤害提高 {0}%"

    def test_handles_quotes_in_values(self, tmp_path):
        f = tmp_path / "test.csv"
        f.write_text('"He said ""hello""","他说""你好"""\n', encoding="utf-8")
        assert "hello" in list(csv_to_dict(str(f)).keys())[0]


class TestLuaStr:
    def test_plain_string(self):
        assert lua_str("hello") == '"hello"'

    def test_escapes_backslash(self):
        assert lua_str("a\\b") == '"a\\\\b"'

    def test_escapes_quotes(self):
        assert lua_str('say "hi"') == '"say \\"hi\\""'

    def test_preserves_braces(self):
        # placeholders are NOT escaped
        assert lua_str("{0}% up") == '"{0}% up"'


class TestWriteLua:
    def test_produces_valid_lua(self, tmp_path):
        f = tmp_path / "test.lua"
        write_lua(str(f), {"Average Hit": "平均击中", "Life": "生命"}, ["test.csv"])
        c = f.read_text(encoding="utf-8")
        assert c.startswith("-- auto-generated")
        assert '["Average Hit"]' in c and "平均击中" in c
        assert c.strip().endswith("}")

    def test_sorted_keys(self, tmp_path):
        f = tmp_path / "test.lua"
        write_lua(str(f), {"Zebra": "斑马", "Apple": "苹果"}, ["test.csv"])
        c = f.read_text(encoding="utf-8")
        assert c.index("Apple") < c.index("Zebra")


class TestMergeCsvs:
    def test_merges_multiple_files(self, tmp_path):
        (tmp_path / "a.csv").write_text('"Key1","值1"\n', encoding="utf-8")
        (tmp_path / "b.csv").write_text('"Key2","值2"\n', encoding="utf-8")
        r = merge_csvs(str(tmp_path), ["a.csv", "b.csv"])
        assert r["Key1"] == "值1" and r["Key2"] == "值2"

    def test_later_file_overwrites(self, tmp_path):
        (tmp_path / "a.csv").write_text('"Key1","旧值"\n', encoding="utf-8")
        (tmp_path / "b.csv").write_text('"Key1","新值"\n', encoding="utf-8")
        assert merge_csvs(str(tmp_path), ["a.csv", "b.csv"])["Key1"] == "新值"

    def test_skips_missing_file(self, tmp_path):
        (tmp_path / "a.csv").write_text('"Key1","值1"\n', encoding="utf-8")
        assert merge_csvs(str(tmp_path), ["a.csv", "missing.csv"])["Key1"] == "值1"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /Users/hesheng/Development/PathOfBuilding-PoE2 && python3 -m pytest tests/test_csv2lua.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'tools.csv2lua'`

- [ ] **Step 3: Write csv2lua.py implementation**

```python
#!/usr/bin/env python3
"""csv2lua.py — Convert PoeCharm2 translation CSVs to PoB Lua dictionaries.

Usage: python3 tools/csv2lua.py [CSV_DIR] [OUTPUT_DIR]
NOTE: {0}/{}/{:+d} placeholders are preserved verbatim (B-class templates).
"""
import csv, os, sys

MAPPINGS = {
    "gems": ["Gems_data.csv", "Gems_data.txt.csv", "Gems_tag.csv"],
    "items": [
        "Items_Accessories.txt.csv", "Items_Armour.txt.csv", "Items_Flasks.txt.csv",
        "Items_Gems.csv", "Items_Gems.txt.csv", "Items_Jewels.txt.csv",
        "Items_Minions.csv", "Items_Oils.csv", "Items_Weapons.txt.csv", "Uniques.txt.csv",
    ],
    "stats": ["statDescriptions.csv", "stats_words_prefix.csv", "stats_words_suffix.csv"],
    "tree": ["tree_dn.csv", "tree_sd.csv", "tree_rt.csv", "passiveTree.csv"],
    "ui": [
        "GUI.csv", "Main.csv", "CalcSections.csv", "BuildDisplayStats.csv", "Help.csv",
        "NotesTab.csv", "PartyTab.csv", "SkillsTab.csv", "ItemsTab.csv", "CalcsTab.csv",
        "CompareTab.csv", "ConfigTab.csv", "ImportTab.csv", "TreeTab.csv",
    ],
    "config": [
        "ConfigOptions.csv", "Data.csv", "CalcSetup.csv", "CalcBreakdown.csv",
        "CalcDefence.csv", "CalcOffence.csv", "BuildDisplayStats.csv",
        "BuildListControl.csv", "CalcSections.csv",
    ],
}


def lua_str(s: str) -> str:
    """Escape for a Lua double-quoted string. Braces are left untouched."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def csv_to_dict(csv_path: str) -> dict:
    """Read a CSV into {english: chinese}, skipping rows with empty key/value."""
    result = {}
    with open(csv_path, "r", encoding="utf-8") as f:
        for row in csv.reader(f):
            if len(row) >= 2:
                key, val = row[0].strip(), row[1].strip()
                if key and val:
                    result[key] = val
    return result


def merge_csvs(csv_dir: str, csv_files: list) -> dict:
    """Merge CSVs into one dict; later files win; missing files skipped."""
    merged = {}
    for name in csv_files:
        path = os.path.join(csv_dir, name)
        if os.path.exists(path):
            merged.update(csv_to_dict(path))
    return merged


def write_lua(lua_path: str, merged: dict, sources: list):
    with open(lua_path, "w", encoding="utf-8") as out:
        out.write("-- auto-generated by csv2lua.py\n")
        out.write(f"-- sources: {', '.join(sources)}\n")
        out.write(f"-- entries: {len(merged)}\n")
        out.write("return {\n")
        for key in sorted(merged.keys()):
            out.write(f"    [{lua_str(key)}] = {lua_str(merged[key])},\n")
        out.write("}\n")


def main(csv_dir: str, output_dir: str):
    os.makedirs(output_dir, exist_ok=True)
    total = 0
    for name, files in MAPPINGS.items():
        merged = merge_csvs(csv_dir, files)
        present = [f for f in files if os.path.exists(os.path.join(csv_dir, f))]
        write_lua(os.path.join(output_dir, f"{name}.lua"), merged, present)
        total += len(merged)
        print(f"  {name}.lua: {len(merged)} entries from {len(present)} files")
    print(f"Total: {total} entries across {len(MAPPINGS)} files")


if __name__ == "__main__":
    csv_dir = sys.argv[1] if len(sys.argv) > 1 else "../PoeCharm2/Data/Translate/zh-rCN"
    output_dir = sys.argv[2] if len(sys.argv) > 2 else "src/zhCN"
    main(csv_dir, output_dir)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/hesheng/Development/PathOfBuilding-PoE2 && python3 -m pytest tests/test_csv2lua.py -v`
Expected: All tests PASS (including `test_preserves_placeholders`)

- [ ] **Step 5: Commit**

```bash
git add tools/csv2lua.py tests/test_csv2lua.py
git commit -m "feat: add csv2lua.py translation converter (preserves {0} templates)"
```

---

## Task 2: Generate dictionaries + verify match rates

**Files:** Create `src/zhCN/*.lua`, `tools/check_coverage.py`

> A big dictionary is worthless if its keys don't match real PoE2 data. PoeCharm2 is a PoE1 tool, so the B-class (`{0}` template) match rate is the make-or-break metric.

- [ ] **Step 1: Run csv2lua.py against PoeCharm2 data**

Run: `cd /Users/hesheng/Development/PathOfBuilding-PoE2 && python3 tools/csv2lua.py /Users/hesheng/Development/PoeCharm2/Data/Translate/zh-rCN src/zhCN`
Expected: per-file counts, ~65,600 total.

- [ ] **Step 2: Verify a generated file is valid Lua and keeps placeholders**

Run:
```bash
cd /Users/hesheng/Development/PathOfBuilding-PoE2 && python3 - <<'PY'
from pathlib import Path
stats = Path("src/zhCN/stats.lua").read_text(encoding="utf-8")
gems = Path("src/zhCN/gems.lua").read_text(encoding="utf-8")
assert '["Ice Nova"]' in gems and "冰霜新星" in gems
assert "{0}" in stats
print("generated dictionaries smoke check passed")
PY
```
Expected: `generated dictionaries smoke check passed`.

- [ ] **Step 3: Write & run check_coverage.py (match-rate self-test)**

```python
#!/usr/bin/env python3
"""check_coverage.py — report dictionary hit rates against real PoE2 source data.

A-class: gem/item base names; B-class: StatDescriptions templates; C-class: tree node sd.
Exits non-zero if A < 95%, B < 80%, or C < 90%.
"""
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]


def unescape_lua_string(s: str) -> str:
    out = []
    i = 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            nxt = s[i + 1]
            if nxt == "n":
                out.append("\n")
            else:
                out.append(nxt)
            i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def load_lua_dict(path):
    text = Path(path).read_text(encoding="utf-8")
    out = {}
    for k, v in re.findall(r'\["((?:[^"\\]|\\.)*)"\]\s*=\s*"((?:[^"\\]|\\.)*)"', text):
        out[unescape_lua_string(k)] = unescape_lua_string(v)
    return out


def quoted_strings(pattern, text):
    return [unescape_lua_string(x) for x in re.findall(pattern, text)]


def real_gem_names():
    return set(quoted_strings(r'name\s*=\s*"((?:[^"\\]|\\.)*)"', (ROOT / "src/Data/Gems.lua").read_text(encoding="utf-8")))


def real_item_base_names():
    names = set()
    for path in (ROOT / "src/Data/Bases").glob("*.lua"):
        names.update(quoted_strings(r'itemBases\["((?:[^"\\]|\\.)*)"\]', path.read_text(encoding="utf-8")))
    return names


def real_stat_templates():
    texts = set()
    for path in (ROOT / "src/Data/StatDescriptions").rglob("*.lua"):
        texts.update(quoted_strings(r'text\s*=\s*"((?:[^"\\]|\\.)*)"', path.read_text(encoding="utf-8")))
    return texts


def real_tree_strings():
    names, stats = set(), set()
    for path in (ROOT / "src/TreeData").glob("*/tree.lua"):
        text = path.read_text(encoding="utf-8")
        names.update(quoted_strings(r'name\s*=\s*"((?:[^"\\]|\\.)*)"', text))
        for block in re.findall(r'stats=\{(.*?)\}', text, flags=re.S):
            stats.update(quoted_strings(r'"((?:[^"\\]|\\.)*)"', block))
    return names, stats


def report(label, real_keys, dicts, threshold):
    hits = sum(1 for key in real_keys if any(key in d for d in dicts))
    total = max(len(real_keys), 1)
    rate = hits / total
    print(f"{label}: {hits}/{total} = {rate:.1%} (threshold {threshold:.0%})")
    return rate >= threshold


if __name__ == "__main__":
    zh = ROOT / (sys.argv[1] if len(sys.argv) > 1 else "src/zhCN")
    gems = load_lua_dict(zh / "gems.lua")
    items = load_lua_dict(zh / "items.lua")
    stats = load_lua_dict(zh / "stats.lua")
    tree = load_lua_dict(zh / "tree.lua")
    ui = load_lua_dict(zh / "ui.lua")
    config = load_lua_dict(zh / "config.lua")

    tree_names, tree_stats = real_tree_strings()
    ok = [
        report("A gem names", real_gem_names(), [gems, ui, config], 0.95),
        report("A item bases", real_item_base_names(), [items, ui, config], 0.95),
        report("B stat templates", real_stat_templates(), [stats], 0.80),
        report("C passive tree strings", tree_names | tree_stats, [tree, stats], 0.90),
    ]
    sys.exit(0 if all(ok) else 1)
```

Run: `cd /Users/hesheng/Development/PathOfBuilding-PoE2 && python3 tools/check_coverage.py src/zhCN`
Expected: all four lines meet their thresholds. If B-class fails, stop after committing the coverage script and add a follow-up Task 2A to normalize PoE1/PoE2 placeholder/key differences before touching Lua UI files.

- [ ] **Step 4: Commit**

```bash
git add src/zhCN/ tools/check_coverage.py
git commit -m "feat: add Chinese dictionaries + coverage self-test"
```

---

## Task 3: Create Translate.lua core module

**Files:** Create `src/Modules/Translate.lua`

- [ ] **Step 1: Write the module** (global-friendly per F2; three-tier fallback per H3; no Unicode re-detection per F7)

```lua
-- Path of Building — Module: Translate
-- Chinese localization. Loads dictionaries, injects cnName/cnLabel/cnDn,
-- and serves template translation to StatDescriber.

local Translate = {
    enabled = true,
    dict = {},
}

function Translate:Init()
    self.dict = {}
    self:LoadDict("zhCN/gems")
    self:LoadDict("zhCN/items")
    self:LoadDict("zhCN/stats")   -- B-class templates ({0})
    self:LoadDict("zhCN/tree")    -- A node names + C finished sd
    self:LoadDict("zhCN/ui")
    self:LoadDict("zhCN/config")
    ConPrintf("[Translate] Loaded %d translations", self:Count())

    self:InjectGemNames()
    self:InjectItemBaseNames()
    -- displayStats: injected at build creation (Build.lua:310) — see Task 7
    -- tree nodes: injected after main:LoadTree — see Task 9
    -- mods/skills/monsters: handled live by StatDescriber — see Task 5

    if not main.unicode then  -- F7: reuse PoB's detection, don't re-implement
        ConPrintf("[Translate] Unicode off; install SimpleGraphicExtend.dll for Chinese.")
    end
end

function Translate:LoadDict(path)
    local ok, result = pcall(LoadModule, path)
    if ok and type(result) == "table" then
        for k, v in pairs(result) do self.dict[k] = v end
    else
        ConPrintf("[Translate] Warning: failed to load %s", path)
    end
end

function Translate:Count()
    local n = 0; for _ in pairs(self.dict) do n = n + 1 end; return n
end

-- generic finished-string lookup (C-class + fixed UI text)
function Translate:T(key)
    if not key or not self.enabled then return key end
    return self.dict[key] or key
end

-- data object display name: cnName -> dict -> english
function Translate:Name(obj)
    if not obj then return "" end
    if not self.enabled then return obj.name or "" end
    return obj.cnName or self.dict[obj.name] or obj.name or ""
end

-- passive node display name (NEVER overwrite node.dn, F4)
function Translate:NodeName(node)
    if not node then return "" end
    if not self.enabled then return node.dn or "" end
    return node.cnDn or self.dict[node.dn] or node.dn or ""
end

-- label: cnLabel -> dict -> label
function Translate:Label(label, cnLabel)
    if not self.enabled then return label end
    return cnLabel or self.dict[label] or label
end

-- B-class: swap English stat template for Chinese, preserving {0} (StatDescriber, Task 5)
function Translate:TranslateTemplate(template)
    if not template or not self.enabled then return template end
    return self.dict[template] or template
end

function Translate:Toggle()
    self.enabled = not self.enabled
    self:InvalidateActiveBuild()
    ConPrintf("[Translate] Language: %s", self.enabled and "中文" or "English")
end

function Translate:InvalidateActiveBuild()
    -- Only the BUILD mode exposes calcsTab; LIST mode has nothing to recompute.
    local build = main and main.modes and main.mode and main.modes[main.mode]
    if build and build.calcsTab then
        build.modFlag = true    -- PRIMARY recompute trigger (Build.lua sets self.modFlag in 8 places)
        build.buildFlag = true  -- rebuild displayed output
        if build.itemsTab and build.itemsTab.displayItemTooltip then
            build.itemsTab.displayItemTooltip:Clear()  -- drop cached item tooltip
        end
    end
    -- NOTE: build.calcsTab.modFlag / build.treeTab.modFlag do NOT exist as read flags;
    -- modFlag lives on the build itself (verified: CalcsTab has no modFlag field).
end

------ Injection ------

function Translate:InjectGemNames()
    if not data.gems then return end
    local count = 0
    for _, gem in pairs(data.gems) do
        if gem.name then
            local cn = self.dict[gem.name]
            if cn and cn ~= gem.name then gem.cnName = cn; count = count + 1 end
        end
    end
    ConPrintf("[Translate] Injected %d gem names", count)
end

function Translate:InjectItemBaseNames()
    if not data.itemBases then return end
    local count = 0
    for name, base in pairs(data.itemBases) do
        local cn = self.dict[name]
        if cn and cn ~= name then base.cnName = cn; count = count + 1 end
    end
    ConPrintf("[Translate] Injected %d item base names", count)
end

-- displayStats lives on the build (F3); caller passes build.displayStats (Task 7)
function Translate:InjectDisplayStatLabels(displayStats)
    if type(displayStats) ~= "table" then return end
    for _, stat in ipairs(displayStats) do
        if stat.label then
            local cn = self.dict[stat.label]
            if cn and cn ~= stat.label then stat.cnLabel = cn end
        end
    end
end

-- per-tree, after LoadTree (F4/F5): cnDn for names, cnSd for finished stat lines
function Translate:InjectTreeNodes(treeObj)
    if not treeObj or not treeObj.nodes then return end
    local count = 0
    for _, node in pairs(treeObj.nodes) do
        if node.dn then
            local cn = self.dict[node.dn]
            if cn and cn ~= node.dn then node.cnDn = cn; count = count + 1 end
        end
        if node.sd then
            node.cnSd = {}
            for i, line in ipairs(node.sd) do node.cnSd[i] = self.dict[line] or line end
        end
    end
    ConPrintf("[Translate] Injected %d node names", count)
end

return Translate
```

- [ ] **Step 2:** Verified in Task 4 (hooked into Main.lua).

- [ ] **Step 3: Commit**

```bash
git add src/Modules/Translate.lua
git commit -m "feat: add Translate.lua core module (3-tier fallback, template API)"
```

---

## Task 4: Hook Translate into Main.lua + smoke test

**Files:** Modify `src/Modules/Main.lua:20,53-54`

- [ ] **Step 1: Load as a GLOBAL after Data** (F2/F8)

`Main.lua` lines 17-24 currently read:
```lua
LoadModule("GameVersions")
LoadModule("Modules/Common")
LoadModule("Modules/CalcFormat")
LoadModule("Modules/Data")
LoadModule("Modules/ModTools")
LoadModule("Modules/ItemTools")
LoadModule("Modules/CalcTools")
LoadModule("Modules/BuildSiteTools")
```

Change to:
```lua
LoadModule("Modules/Data")
Translate = LoadModule("Modules/Translate")   -- <-- assign to GLOBAL (critical)
LoadModule("Modules/ModTools")
LoadModule("Modules/ItemTools")
LoadModule("Modules/CalcTools")
LoadModule("Modules/BuildSiteTools")
```

> Do NOT write a bare `LoadModule("Modules/Translate")` — the module returns its table and PoB won't bind it to a global automatically, so later calls would index nil.

- [ ] **Step 2: Initialize after Unicode detection inside `main:Init()`**

`Main.lua` lines 52-54 currently read:
```lua
function main:Init()
    self:DetectUnicodeSupport()
    self.modes = { }
```

Change to:
```lua
function main:Init()
    self:DetectUnicodeSupport()
    Translate:Init()  -- main.unicode is available; data is already built
    self.modes = { }
```

- [ ] **Step 3: Smoke test — run PoB and check console**

Run: Launch PathOfBuilding (runtime).
Expected:
```
[Translate] Loaded ~65600 translations
[Translate] Injected XXXX gem names
[Translate] Injected XXXX item base names
```
No Chinese text appears yet (no rendering changed). If it crashes, the console names the failing dictionary.

- [ ] **Step 4: Verify no regressions** — full English functionality intact.

- [ ] **Step 5: Commit**

```bash
git add src/Modules/Main.lua
git commit -m "feat: hook Translate global into Main.lua startup"
```

---

## Task 5: StatDescriber template patch (B-class — highest value)

**Files:** Modify `src/Modules/StatDescriber.lua:277`

> This single patch translates ALL mods/skills/monster stats — the bulk of in-game text. It replaces v1's broken Task 8 (`self:T(desc)` on dynamic lines) and most of v1's Task 9 (tooltip full-string lookup).

- [ ] **Step 1: Swap the template before value substitution**

In `src/Modules/StatDescriber.lua`, the formatting function returned at `:227` builds each line at `:277`:

```lua
        -- current (line ~272-277):
        local desc = matchLimit(descriptor.description[1], val, quality)
        if desc then
            for _, spec in ipairs(desc) do
                applySpecial(val, spec)
            end
            local statDesc = desc.text:gsub("{(%d)}", function(n)
                ...
```

Insert the template swap so `desc.text` is replaced **before** the gsub chain:

```lua
        local desc = matchLimit(descriptor.description[1], val, quality)
        if desc then
            for _, spec in ipairs(desc) do
                applySpecial(val, spec)
            end
            local template = desc.text
            if Translate and Translate.enabled then          -- <-- add
                template = Translate:TranslateTemplate(desc.text)  -- <-- add
            end                                              -- <-- add
            local statDesc = template:gsub("{(%d)}", function(n)   -- <-- desc.text -> template
                ... -- ALL subsequent :gsub("{}"...), :gsub("{:%+?d}"...) chains unchanged
```

> Only the variable feeding the first `:gsub` changes (`desc.text` → `template`). The placeholder-fill logic is reused verbatim, so numbers/ranges format identically.

- [ ] **Step 2: Verify — run PoB and inspect mod text**

1. Launch PoB, load a build with items/skills.
2. Hover an item or open the calc breakdown.
3. Expected: mod lines like "火焰伤害提高 25%" with the number correctly filled.
4. Toggle `Translate.enabled=false` (or Ctrl+L after Task 12) → English returns.
5. Lines whose template isn't in the dict stay English (safe fallback).

- [ ] **Step 3: Commit**

```bash
git add src/Modules/StatDescriber.lua
git commit -m "feat: translate stat templates in StatDescriber before value fill"
```

---

## Task 6: Gem name display — GemSelectControl

**Files:** Modify `src/Classes/GemSelectControl.lua` (lines verified: 344, 448, 625, 636, 654, 664)

- [ ] **Step 1: Dropdown display (line 448)**

```lua
-- before: local gemText = gemData and gemData.name or "<No matches>"
local gemText = gemData and Translate:Name(gemData) or "<No matches>"
```

- [ ] **Step 2: Text on selection (lines 625, 636, 654, 664 — 4 occurrences)**

```lua
-- before: self:SetText(self.gems[self.list[self.selIndex]].name)
self:SetText(Translate:Name(self.gems[self.list[self.selIndex]]))
```

Find all: `grep -n 'self:SetText(self.gems\[self.list\[self.selIndex\]\].name)' src/Classes/GemSelectControl.lua`

- [ ] **Step 3: Sort by display name (lines 344-345)**

```lua
-- before:
-- local nameA = (self.gems[a] and self.gems[a].name) or a
-- local nameB = (self.gems[b] and self.gems[b].name) or b
local nameA = (self.gems[a] and Translate:Name(self.gems[a])) or a
local nameB = (self.gems[b] and Translate:Name(self.gems[b])) or b
```

> `self.gems[gemId]` is a direct ref to `build.data.gems[gemId]` (F6), so the `cnName` injected in Task 3 is visible here.

- [ ] **Step 4: Verify** — Skills tab → open a gem slot → names show in Chinese; typing still searches (English always; Chinese if Unicode).

- [ ] **Step 5: Commit**

```bash
git add src/Classes/GemSelectControl.lua
git commit -m "feat: display Chinese gem names in GemSelectControl"
```

---

## Task 7: displayStats labels (correct path + timing)

**Files:** Modify `src/Modules/Build.lua:310`, `src/Classes/CalcSectionControl.lua:246`

> Fixes v1's double bug: `displayStats` is `build.displayStats` (not a global / not `data.displayStats`, F3), and must be injected when the build is created, not at startup.

- [ ] **Step 1: Inject cnLabel right after the build loads displayStats (Build.lua:310)**

```lua
-- current:
self.displayStats, self.minionDisplayStats, self.extraSaveStats = LoadModule("Modules/BuildDisplayStats")
-- add:
if Translate then
    Translate:InjectDisplayStatLabels(self.displayStats)
    Translate:InjectDisplayStatLabels(self.minionDisplayStats)
end
```

- [ ] **Step 2: Render the label via Translate:Label (CalcSectionControl.lua:246)**

```lua
-- before (:246): DrawString(x+3, lineY+3, "LEFT", 16, "VAR BOLD", textColor..subSec.label..":")
local displayLabel = Translate:Label(subSec.label, subSec.cnLabel)
DrawString(x + 3, lineY + 3, "LEFT", 16, "VAR BOLD", textColor..displayLabel..":")
```

Also update the width measurement in the same block (:248):
```lua
-- before (:248): ...DrawStringWidth(16, "VAR BOLD", subSec.label) + 10
local x = x + 3 + DrawStringWidth(16, "VAR BOLD", displayLabel) + 10
```

> `subSec.label` is also used as a logic key (`:22` builds `subSec.id` from it), so never overwrite `label` — only read `cnLabel` alongside it. The collapsed-section header at `:240` (`"^8"..subSec.label`) can take the same `displayLabel` treatment.

- [ ] **Step 3: Verify** — sidebar stat labels (e.g., "Average Hit" → "平均击中") in Chinese.

- [ ] **Step 4: Commit**

```bash
git add src/Modules/Build.lua src/Classes/CalcSectionControl.lua
git commit -m "feat: translate displayStats labels (build-scoped injection)"
```

---

## Task 8: Build.lua hardcoded sidebar labels

**Files:** Modify `src/Modules/Build.lua` (~1779-1864)

- [ ] **Step 1: Find hardcoded labels**

Run: `grep -n 'DrawString.*"LIFE"\|"ARMOUR"\|"EVASION"\|"ENERGY SHIELD"\|"BLOCK"\|"RESISTS"\|"DODGE"\|"WARD"' src/Modules/Build.lua`

- [ ] **Step 2: Wrap each with Translate:T()**

```lua
-- before: DrawString(..., "VAR BOLD", "LIFE")
DrawString(..., "VAR BOLD", Translate:T("LIFE"))
```

Repeat for each label found. Ensure `LIFE`/`ARMOUR`/etc. exist as keys in `ui.lua`/`config.lua` (else they stay English — acceptable).

- [ ] **Step 3: Verify** — character/monster panel labels in Chinese.

- [ ] **Step 4: Commit**

```bash
git add src/Modules/Build.lua
git commit -m "feat: translate hardcoded sidebar labels in Build.lua"
```

---

## Task 9: Passive tree node display

**Files:** Modify `src/Modules/Main.lua:315` (`main:LoadTree`), `src/Classes/PassiveTreeView.lua:1554`

> Fixes v1's field error: the tree renders `node.dn` (not `node.name`), and `node.dn` is used in logic (`dn=="Intelligence"`, F4) so it must NOT be overwritten. Names go to `node.cnDn`; finished stat lines (`node.sd`, F5) go to `node.cnSd` and are translated by full-string lookup against `tree_sd`.

- [ ] **Step 1: Inject after the tree is built (Main.lua:315)**

```lua
function main:LoadTree(treeVersion)
    if self.tree[treeVersion] then
        ...
    elseif isValueInTable(treeVersionList, treeVersion) then
        data.setJewelRadiiGlobally(treeVersion)
        self.tree[treeVersion] = new("PassiveTree", treeVersion)
        if Translate then Translate:InjectTreeNodes(self.tree[treeVersion]) end  -- <-- add
        return self.tree[treeVersion]
    end
```

- [ ] **Step 2: Render node name via NodeName (PassiveTreeView.lua:1554)**

```lua
-- before: local nodeName = node.dn
local nodeName = Translate:NodeName(node)
-- the colored variant at :1556 then uses nodeName as-is:
--   nodeName = "^xF8E6CA" .. node.dn   ->   "^xF8E6CA" .. Translate:NodeName(node)
```

- [ ] **Step 3: Use cnSd for stat lines in the node tooltip**

Find where `node.sd` is iterated for tooltip text (e.g. near `:1487-1490`). Replace the iterated source:
```lua
local sd = (Translate and Translate.enabled and node.cnSd) or node.sd
for index, line in ipairs(sd) do
    ...
```

> Leave `node.dn:lower()` search (`:1480`) and the `dn=="Intelligence"` logic (`:558-562`) UNCHANGED — those are logic, not display.

- [ ] **Step 4: Verify** — Tree tab: node names + stat lines in Chinese on hover; allocation still works; attribute nodes (Int/Dex/Str) behave correctly.

- [ ] **Step 5: Commit**

```bash
git add src/Modules/Main.lua src/Classes/PassiveTreeView.lua
git commit -m "feat: translate passive tree node names (cnDn) and stats (cnSd)"
```

---

## Task 10: Item list/DB names + Config labels (verified anchors)

> **Scope correction (verified against source):**
> - SkillsTab gem names render through a `GemSelectControl` (`SkillsTab.lua:747`) — **already covered by Task 6**; SkillsTab needs no separate gem-name edit.
> - Item names render through `ItemListControl`/`ItemDBControl` (`ItemsTab.lua:322,347`), **not** ItemsTab directly.
> - **Red line:** `gemInstance.nameSpec` and rare/magic `item.name` are user-entered / randomly-generated text — NEVER translate them. Only fixed strings (unique names, base names, UI labels) get translated.

**Files:** Modify `src/Classes/ItemListControl.lua:128`, `src/Classes/ItemDBControl.lua:318`, `src/Classes/ConfigTab.lua:160,544`

- [ ] **Step 1: ItemListControl — translate unique/relic names in GetRowValue (:128)**

`GetRowValue` (line ~128) currently returns:
```lua
return colorCodes[item.rarity] .. item.name .. used
```
Translate ONLY UNIQUE/RELIC items (their `item.name` is a real unique name present in `Uniques.txt.csv`); leave rare/magic/normal names untouched:
```lua
local displayName = item.name
if Translate and Translate.enabled and (item.rarity == "UNIQUE" or item.rarity == "RELIC") then
    displayName = Translate:T(item.name)
end
return colorCodes[item.rarity] .. displayName .. used
```

- [ ] **Step 2: ItemDBControl — same treatment in its GetRowValue (:318)**

```lua
-- before: return colorCodes[item.rarity] .. item.name
local displayName = item.name
if Translate and Translate.enabled and (item.rarity == "UNIQUE" or item.rarity == "RELIC") then
    displayName = Translate:T(item.name)
end
return colorCodes[item.rarity] .. displayName
```

> Item **base** names (weapon/armour bases) are injected as `cnName` in Task 3 and surface through tooltips (Tasks 5/11). This task only covers the unique/relic names shown in the item lists.

- [ ] **Step 3: ConfigTab — wrap the fixed option labels (:160, :544)**

`varData.label` comes from `LoadModule("Modules/ConfigOptions")` (`ConfigTab.lua:13`) — a fixed UI string. Wrap it where controls are built:
```lua
-- line ~160 (CheckBoxControl):  ...varData.label...   ->  Translate:T(varData.label)
-- line ~544 (LabelControl):     "^7"..varData.label   ->  "^7"..Translate:T(varData.label)
```
No `cnLabel` injection needed — `varData.label` is a plain string keyed in `config.lua`/`ui.lua`.

- [ ] **Step 4: Verify**
1. Items tab: saved/equipped **unique** items show Chinese names; **rare** items keep their rolled names (not translated).
2. Unique/Rare DB lists: unique names in Chinese.
3. Config tab: option labels + checkbox labels in Chinese.

- [ ] **Step 5: Commit**

```bash
git add src/Classes/ItemListControl.lua src/Classes/ItemDBControl.lua src/Classes/ConfigTab.lua
git commit -m "feat: translate unique item names in lists + config labels"
```

---

## Task 11: Tooltip per-line fallback

**Files:** Modify `src/Classes/Tooltip.lua:119`

> Most mod text is already Chinese (translated by StatDescriber before it reaches AddLine). This task only adds a per-line fallback for fixed UI lines. Translate INSIDE the `\n` split loop, not the whole `text` (H1).

- [ ] **Step 1: Per-line translation in the split loop (line 119)**

```lua
function TooltipClass:AddLine(size, text, font, background)
    if text then
        local fontToUse = main.showFlavourText and (font or "VAR") or "VAR"
        for line in s_gmatch(text .. "\n", "([^\n]*)\n") do
            if Translate and Translate.enabled then line = Translate:T(line) end  -- <-- add
            ... -- existing Equipping/Removing + wrap/insert logic, using `line`
        end
    end
end
```

- [ ] **Step 2: Verify** — item/skill tooltips: fixed lines (e.g., "Right click to remove") localized; mod lines already Chinese from Task 5; no crashes/garbling.

- [ ] **Step 3: Commit**

```bash
git add src/Classes/Tooltip.lua
git commit -m "feat: per-line fallback translation in Tooltip:AddLine"
```

---

## Task 12: Language toggle + font hint

**Files:** Modify `src/Modules/Main.lua` (`main:OnKeyDown` at :491)

- [ ] **Step 1: Verify Ctrl+L is free**

Run: `cd /Users/hesheng/Development/PathOfBuilding-PoE2 && rg -n 'key == "l"|IsKeyDown\\("CTRL"\\)' src/Modules/Main.lua src/Classes`
Expected: no existing `key == "l" and IsKeyDown("CTRL")` binding.

- [ ] **Step 2: Add the shortcut in main:OnKeyDown (:491)**

```lua
function main:OnKeyDown(key, doubleClick)
    if key == "l" and IsKeyDown("CTRL") and Translate then
        Translate:Toggle()
        return
    end
    t_insert(self.inputEvents, { type = "KeyDown", key = key, doubleClick = doubleClick })
end
```

- [ ] **Step 3: Verify invalidation is already in `Translate:Toggle()`**

Confirm `src/Modules/Translate.lua` contains this function from Task 3:
```lua
function Translate:InvalidateActiveBuild()
    -- Only the BUILD mode exposes calcsTab; LIST mode has nothing to recompute.
    local build = main and main.modes and main.mode and main.modes[main.mode]
    if build and build.calcsTab then
        build.modFlag = true    -- PRIMARY recompute trigger (Build.lua sets self.modFlag in 8 places)
        build.buildFlag = true  -- rebuild displayed output
        if build.itemsTab and build.itemsTab.displayItemTooltip then
            build.itemsTab.displayItemTooltip:Clear()  -- drop cached item tooltip
        end
    end
    -- NOTE: build.calcsTab.modFlag / build.treeTab.modFlag do NOT exist as read flags;
    -- modFlag lives on the build itself (verified: CalcsTab has no modFlag field).
end
```

- [ ] **Step 4: Verify** — Ctrl+L flips console language line AND UI text switches without restart.

- [ ] **Step 5: Commit**

```bash
git add src/Modules/Main.lua
git commit -m "feat: Ctrl+L language toggle with redraw"
```

---

## Task 13: Install script + README

**Files:** Create `README_ZH.md`, `tools/install.py`

> Because this plugin patches PoB source (Main/StatDescriber/Build/PassiveTreeView/CalcSectionControl/GemSelectControl/Tooltip/Tabs), distribution must apply patches, not just copy files.

- [ ] **Step 1: Write README_ZH.md**

```markdown
# Path of Building (PoE2) — 中文本地化插件

## 安装
1. 安装 PathOfBuilding-PoE2
2. `SimpleGraphicExtend.dll` → PoB `runtime/`
3. `FZ_ZY.ttf` → PoB `runtime/SimpleGraphic/Fonts/`
4. `src/zhCN/` → PoB `src/zhCN/`
5. `src/Modules/Translate.lua` → PoB `src/Modules/`
6. 运行 `python3 tools/install.py`（自动应用源码补丁）或按补丁说明手动修改

## 使用
- 启动后自动中文；`Ctrl+L` 切换中英文

## 更新翻译
`python3 tools/csv2lua.py /path/to/PoeCharm2/Data/Translate/zh-rCN src/zhCN`
`python3 tools/check_coverage.py src/zhCN`   # 验证命中率

## 字体依赖
中文需 PoeCharm2 的 `SimpleGraphicExtend.dll`（为 SimpleGraphic 加 Unicode 支持）。
无此 DLL 时翻译仍加载，但中文可能无法正确渲染。

## 致谢
翻译数据来源于 PoeCharm2 项目。
```

- [ ] **Step 2: install.py applies the source patches idempotently** (insert markers so re-runs don't double-patch; back up originals).

- [ ] **Step 3: Commit**

```bash
git add README_ZH.md tools/install.py
git commit -m "docs: add Chinese plugin README + patch installer"
```

---

## Self-Review

### Spec Coverage

| Spec Section | Task |
|---|---|
| §3 Translate.lua (global, 3-tier fallback) | Task 3, 4 |
| §4 StatDescriber template patch (B-class) | Task 5 |
| §5 / §7 csv2lua + dictionaries + coverage | Task 1, 2 |
| §6 UI modifications | Tasks 6-11 |
| §8 Font detection (reuse main.unicode) | Task 3 (Init), Task 13 (README) |
| Language switching | Task 12 |
| Install + distribution (patches) | Task 13 |

### Honest gaps (verify at implementation time — not yet pinned)

- **B-class match rate (Task 2):** the single biggest risk. PoeCharm2 is a PoE1 tool; if `statDescriptions.csv` placeholder format diverges from PoE2 `desc.text`, hit rate drops and Task 5 silently falls back to English. The coverage gate (≥80%) catches this; a normalization map may be required.
- **ConfigTab structure (Task 10 Step 3):** option-label data path not pinned; grep before editing.
- **Toggle redraw (Task 12 Step 3):** exact recompute flag not pinned; grep `buildFlag`/`modFlag`.
- **SkillsTab/ItemsTab name fields (Task 10):** exact `.name` render sites found via grep at impl time.

### Type Consistency (real, not assumed)

- `Translate:Name(obj)` / `:NodeName(node)` / `:Label(l,cn)` / `:T(k)` / `:TranslateTemplate(t)` → all return `string`.
- `gem.cnName` (Task 3) read in Task 6; `stat.cnLabel` (Task 3) read in Task 7; `node.cnDn`/`node.cnSd` (Task 3) read in Task 9.
- `node.dn`, `gem.name`, `data.itemBases` keys — read-only logic fields, never written. ✓
- B-class needs NO injected field — it intercepts at format time (Task 5). This is why v1's empty `InjectStatDescriptions` is correctly gone.
