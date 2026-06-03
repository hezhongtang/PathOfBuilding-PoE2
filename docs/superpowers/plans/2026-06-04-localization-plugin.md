# PoB Chinese Localization Plugin — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Chinese localization plugin for PathOfBuilding-PoE2 that injects translated names into data objects and modifies UI rendering to display them.

**Architecture:** Dual-field injection — add `cnName`/`cnLabel` fields to PoB's data objects, then modify ~11 UI rendering files to prefer the Chinese field when `Translate.enabled` is true. A Python tool (`csv2lua.py`) converts PoeCharm2's CSV translations into Lua dictionaries loaded at startup.

**Tech Stack:** Lua (LuaJIT runtime), Python 3 (build tool), CSV → Lua data pipeline

---

## File Structure

| Action | Path | Responsibility |
|--------|------|----------------|
| Create | `tools/csv2lua.py` | Convert CSV translations → Lua dictionaries |
| Create | `tests/test_csv2lua.py` | Unit tests for csv2lua |
| Create | `zhCN/gems.lua` | Gem skill translations (~1,700 entries) |
| Create | `zhCN/items.lua` | Item base + unique translations (~5,500 entries) |
| Create | `zhCN/stats.lua` | Stat description translations (~43,600 entries) |
| Create | `zhCN/tree.lua` | Passive tree node translations (~11,000 entries) |
| Create | `zhCN/ui.lua` | UI string translations (~2,000 entries) |
| Create | `zhCN/config.lua` | Config option translations (~1,800 entries) |
| Create | `src/Modules/Translate.lua` | Core translation module |
| Modify | `src/Modules/Main.lua:17-19` | Load Translate module after Data |
| Modify | `src/Classes/GemSelectControl.lua:448` | Display gem cnName in dropdown |
| Modify | `src/Classes/GemSelectControl.lua:625,636,654,664` | Set text to cnName on select |
| Modify | `src/Classes/GemSelectControl.lua:344-345` | Sort by cnName when enabled |
| Modify | `src/Modules/BuildDisplayStats.lua:10-263` | Add cnLabel to all stat entries |
| Modify | `src/Classes/CalcSectionControl.lua:236` | Use cnLabel for section headers |
| Modify | `src/Classes/PassiveTreeView.lua` | Display node cnName + cnSd in tooltips |
| Modify | `src/Classes/Tooltip.lua:111-134` | Translate tooltip text lines |
| Modify | `src/Modules/Build.lua:150,1779-1864` | Sidebar stat labels |
| Modify | `src/Classes/ConfigTab.lua` | Config option labels |
| Modify | `src/Classes/SkillsTab.lua` | Skill slot display names |
| Modify | `src/Classes/ItemsTab.lua` | Item name display |

---

## Task 1: Build csv2lua.py conversion tool

**Files:**
- Create: `tools/csv2lua.py`
- Create: `tests/test_csv2lua.py`

This is the data pipeline — it must work correctly before anything else.

- [ ] **Step 1: Write the test file**

```python
# tests/test_csv2lua.py
import os
import tempfile
import pytest
from tools.csv2lua import csv_to_dict, lua_str, write_lua, merge_csvs


class TestCsvToDict:
    def test_basic_translation(self, tmp_path):
        csv_file = tmp_path / "test.csv"
        csv_file.write_text('"English Text","中文文本"\n', encoding="utf-8")
        result = csv_to_dict(str(csv_file))
        assert result == {"English Text": "中文文本"}

    def test_skips_empty_translation(self, tmp_path):
        csv_file = tmp_path / "test.csv"
        csv_file.write_text('"English Text",""\n"Another One","另一个"\n', encoding="utf-8")
        result = csv_to_dict(str(csv_file))
        assert result == {"Another One": "另一个"}

    def test_skips_empty_key(self, tmp_path):
        csv_file = tmp_path / "test.csv"
        csv_file.write_text('"","中文"\n"Valid","有效"\n', encoding="utf-8")
        result = csv_to_dict(str(csv_file))
        assert result == {"Valid": "有效"}

    def test_handles_quotes_in_values(self, tmp_path):
        csv_file = tmp_path / "test.csv"
        csv_file.write_text('"He said ""hello""","他说""你好"""\n', encoding="utf-8")
        result = csv_to_dict(str(csv_file))
        assert "hello" in list(result.keys())[0]


class TestLuaStr:
    def test_plain_string(self):
        assert lua_str("hello") == '"hello"'

    def test_escapes_backslash(self):
        assert lua_str("a\\b") == '"a\\\\b"'

    def test_escapes_quotes(self):
        assert lua_str('say "hi"') == '"say \\"hi\\""'

    def test_escapes_newline(self):
        assert lua_str("line1\nline2") == '"line1\\nline2"'


class TestWriteLua:
    def test_produces_valid_lua(self, tmp_path):
        lua_file = tmp_path / "test.lua"
        merged = {"Average Hit": "平均击中", "Life": "生命"}
        write_lua(str(lua_file), merged, ["test.csv"])
        content = lua_file.read_text(encoding="utf-8")
        assert content.startswith("-- auto-generated")
        assert '["Average Hit"]' in content
        assert "平均击中" in content
        assert '["Life"]' in content
        assert "生命" in content
        assert content.strip().endswith("}")

    def test_sorted_keys(self, tmp_path):
        lua_file = tmp_path / "test.lua"
        merged = {"Zebra": "斑马", "Apple": "苹果"}
        write_lua(str(lua_file), merged, ["test.csv"])
        content = lua_file.read_text(encoding="utf-8")
        apple_pos = content.index("Apple")
        zebra_pos = content.index("Zebra")
        assert apple_pos < zebra_pos


class TestMergeCsvs:
    def test_merges_multiple_files(self, tmp_path):
        (tmp_path / "a.csv").write_text('"Key1","值1"\n', encoding="utf-8")
        (tmp_path / "b.csv").write_text('"Key2","值2"\n', encoding="utf-8")
        result = merge_csvs(str(tmp_path), ["a.csv", "b.csv"])
        assert result["Key1"] == "值1"
        assert result["Key2"] == "值2"

    def test_later_file_overwrites(self, tmp_path):
        (tmp_path / "a.csv").write_text('"Key1","旧值"\n', encoding="utf-8")
        (tmp_path / "b.csv").write_text('"Key1","新值"\n', encoding="utf-8")
        result = merge_csvs(str(tmp_path), ["a.csv", "b.csv"])
        assert result["Key1"] == "新值"

    def test_skips_missing_file(self, tmp_path):
        (tmp_path / "a.csv").write_text('"Key1","值1"\n', encoding="utf-8")
        result = merge_csvs(str(tmp_path), ["a.csv", "nonexistent.csv"])
        assert result["Key1"] == "值1"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /Users/hesheng/Development/PathOfBuilding-PoE2 && python -m pytest tests/test_csv2lua.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'tools.csv2lua'`

- [ ] **Step 3: Write csv2lua.py implementation**

```python
#!/usr/bin/env python3
"""csv2lua.py — Convert PoeCharm2 translation CSVs to PoB Lua dictionaries.

Usage:
    python tools/csv2lua.py [CSV_DIR] [OUTPUT_DIR]

    CSV_DIR:    Path to PoeCharm2/Data/Translate/zh-rCN/ (default: ../PoeCharm2/Data/Translate/zh-rCN)
    OUTPUT_DIR: Where to write .lua files (default: zhCN)
"""

import csv
import os
import sys

# Mapping: output lua file name → list of source CSV files
MAPPINGS = {
    "gems": [
        "Gems_data.csv",
        "Gems_data.txt.csv",
        "Gems_tag.csv",
    ],
    "items": [
        "Items_Accessories.txt.csv",
        "Items_Armour.txt.csv",
        "Items_Flasks.txt.csv",
        "Items_Gems.csv",
        "Items_Gems.txt.csv",
        "Items_Jewels.txt.csv",
        "Items_Minions.csv",
        "Items_Oils.csv",
        "Items_Weapons.txt.csv",
        "Uniques.txt.csv",
    ],
    "stats": [
        "statDescriptions.csv",
        "stats_words_prefix.csv",
        "stats_words_suffix.csv",
    ],
    "tree": [
        "tree_sd.csv",
        "tree_dn.csv",
        "tree_rt.csv",
        "passiveTree.csv",
    ],
    "ui": [
        "GUI.csv",
        "Main.csv",
        "CalcSections.csv",
        "BuildDisplayStats.csv",
        "Help.csv",
        "NotesTab.csv",
        "PartyTab.csv",
        "SkillsTab.csv",
        "ItemsTab.csv",
        "CalcsTab.csv",
        "CompareTab.csv",
        "ConfigTab.csv",
        "ImportTab.csv",
        "TreeTab.csv",
    ],
    "config": [
        "ConfigOptions.csv",
        "Data.csv",
        "CalcSetup.csv",
        "CalcBreakdown.csv",
        "CalcDefence.csv",
        "CalcOffence.csv",
        "BuildDisplayStats.csv",
        "BuildListControl.csv",
        "CalcSections.csv",
    ],
}


def lua_str(s: str) -> str:
    """Escape a string for safe embedding in a Lua double-quoted string."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def csv_to_dict(csv_path: str) -> dict:
    """Read a CSV file and return {english: chinese} dict.

    Skips rows where key or value is empty.
    """
    result = {}
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) >= 2:
                key = row[0].strip()
                val = row[1].strip()
                if key and val:
                    result[key] = val
    return result


def merge_csvs(csv_dir: str, csv_files: list) -> dict:
    """Merge multiple CSV files into a single dict.

    Later files overwrite earlier ones for duplicate keys.
    Missing files are silently skipped.
    """
    merged = {}
    for csv_file in csv_files:
        csv_path = os.path.join(csv_dir, csv_file)
        if os.path.exists(csv_path):
            merged.update(csv_to_dict(csv_path))
    return merged


def write_lua(lua_path: str, merged: dict, sources: list):
    """Write a Lua dictionary file with sorted keys."""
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
    for name, csv_files in MAPPINGS.items():
        merged = merge_csvs(csv_dir, csv_files)
        existing_sources = [f for f in csv_files if os.path.exists(os.path.join(csv_dir, f))]
        lua_path = os.path.join(output_dir, f"{name}.lua")
        write_lua(lua_path, merged, existing_sources)
        total += len(merged)
        print(f"  {name}.lua: {len(merged)} entries from {len(existing_sources)} files")
    print(f"Total: {total} entries across {len(MAPPINGS)} files")


if __name__ == "__main__":
    csv_dir = sys.argv[1] if len(sys.argv) > 1 else "../PoeCharm2/Data/Translate/zh-rCN"
    output_dir = sys.argv[2] if len(sys.argv) > 2 else "zhCN"
    main(csv_dir, output_dir)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /Users/hesheng/Development/PathOfBuilding-PoE2 && python -m pytest tests/test_csv2lua.py -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add tools/csv2lua.py tests/test_csv2lua.py
git commit -m "feat: add csv2lua.py translation data converter with tests"
```

---

## Task 2: Generate Lua dictionary files

**Files:**
- Create: `zhCN/gems.lua`
- Create: `zhCN/items.lua`
- Create: `zhCN/stats.lua`
- Create: `zhCN/tree.lua`
- Create: `zhCN/ui.lua`
- Create: `zhCN/config.lua`

- [ ] **Step 1: Run csv2lua.py against PoeCharm2 data**

Run: `cd /Users/hesheng/Development/PathOfBuilding-PoE2 && python tools/csv2lua.py /Users/hesheng/Development/PoeCharm2/Data/Translate/zh-rCN zhCN`
Expected: Console output showing entry counts for each file:
```
  gems.lua: ~1700 entries from 3 files
  items.lua: ~5500 entries from 10 files
  stats.lua: ~43600 entries from 3 files
  tree.lua: ~11000 entries from 4 files
  ui.lua: ~2000 entries from 14 files
  config.lua: ~1800 entries from 9 files
  Total: ~65600 entries across 6 files
```

- [ ] **Step 2: Verify a generated file is valid Lua**

Run: `head -20 zhCN/gems.lua`
Expected: Valid Lua table syntax:
```lua
-- auto-generated by csv2lua.py
-- sources: Gems_data.csv, Gems_data.txt.csv, Gems_tag.csv
-- entries: 1700
return {
    ["1 explosion"] = "1 爆炸",
    ...
```

Run: `lua -e "local t = dofile('zhCN/gems.lua'); print(t['Corpse Explosion'])"`
Expected: `灵柩爆炸` (or similar Chinese text if the key exists)

- [ ] **Step 3: Verify total entry count matches source**

Run: `cd /Users/hesheng/Development/PathOfBuilding-PoE2 && python -c "
import sys; sys.path.insert(0, '.')
from tools.csv2lua import csv_to_dict
import os
csv_dir = '/Users/hesheng/Development/PoeCharm2/Data/Translate/zh-rCN'
total = 0
for f in os.listdir(csv_dir):
    if f.endswith('.csv'):
        d = csv_to_dict(os.path.join(csv_dir, f))
        total += len(d)
        print(f'  {f}: {len(d)}')
print(f'Total CSV entries: {total}')
"`

- [ ] **Step 4: Commit**

```bash
git add zhCN/
git commit -m "feat: add Chinese translation dictionaries from PoeCharm2 CSV data"
```

---

## Task 3: Create Translate.lua core module

**Files:**
- Create: `src/Modules/Translate.lua`

- [ ] **Step 1: Write the Translate module**

```lua
-- Path of Building
--
-- Module: Translate
-- Chinese localization module.
-- Loads translation dictionaries and injects cnName/cnLabel fields into data objects.
--

local Translate = {
    enabled = true,
    dict = {},
    hasUnicode = false,
}

function Translate:Init()
    -- Detect Unicode support (requires SimpleGraphicExtend.dll from PoeCharm)
    self.hasUnicode = (type(_G.utf8) == "table")
    if not self.hasUnicode then
        ConPrintf("[Translate] Warning: Unicode support not detected.")
        ConPrintf("[Translate] Chinese characters may not render correctly.")
    end

    -- Load all translation dictionaries
    self.dict = {}
    self:LoadDict("zhCN/gems")
    self:LoadDict("zhCN/items")
    self:LoadDict("zhCN/stats")
    self:LoadDict("zhCN/tree")
    self:LoadDict("zhCN/ui")
    self:LoadDict("zhCN/config")

    ConPrintf("[Translate] Loaded %d translations", self:Count())

    -- Inject cnName / cnLabel into data objects
    self:InjectGemNames()
    self:InjectItemBaseNames()

    -- Note: Tree nodes are loaded lazily via main:LoadTree().
    -- They will be injected when the tree is first loaded.
    -- See Task 8 for the hook mechanism.
end

function Translate:LoadDict(path)
    local ok, result = pcall(function()
        return LoadModule(path)
    end)
    if ok and type(result) == "table" then
        for k, v in pairs(result) do
            self.dict[k] = v
        end
    else
        ConPrintf("[Translate] Warning: Failed to load dictionary: %s", path)
    end
end

function Translate:Count()
    local n = 0
    for _ in pairs(self.dict) do n = n + 1 end
    return n
end

--- Translate a generic string key.
function Translate:T(key)
    if not key or not self.enabled then return key end
    return self.dict[key] or key
end

--- Get display name for a data object. Returns cnName (if enabled) or name.
function Translate:Name(obj)
    if not obj then return "" end
    if not self.enabled then return obj.name or "" end
    return obj.cnName or obj.name or ""
end

--- Get display label. Returns cnLabel (if enabled) or label.
function Translate:Label(label, cnLabel)
    if not self.enabled then return label end
    return cnLabel or label
end

--- Toggle language between Chinese and English.
function Translate:Toggle()
    self.enabled = not self.enabled
    ConPrintf("[Translate] Language: %s", self.enabled and "中文" or "English")
end

------ Data Injection Functions ------

function Translate:InjectGemNames()
    if not data.gems then return end
    local count = 0
    for _, gem in pairs(data.gems) do
        if gem.name then
            local cn = self.dict[gem.name]
            if cn and cn ~= gem.name then
                gem.cnName = cn
                count = count + 1
            end
        end
    end
    ConPrintf("[Translate] Injected %d gem names", count)
end

function Translate:InjectItemBaseNames()
    if not data.itemBases then return end
    local count = 0
    for name, base in pairs(data.itemBases) do
        local cn = self.dict[name]
        if cn and cn ~= name then
            base.cnName = cn
            count = count + 1
        end
    end
    ConPrintf("[Translate] Injected %d item base names", count)
end

function Translate:InjectTreeNodeNames()
    -- Called after a passive tree is loaded.
    -- Injects cnName and cnSd into tree nodes.
    if not data.tree or not data.tree.nodes then return end
    local count = 0
    for _, node in pairs(data.tree.nodes) do
        if node.name then
            local cn = self.dict[node.name]
            if cn and cn ~= node.name then
                node.cnName = cn
                count = count + 1
            end
        end
        if node.sd then
            node.cnSd = {}
            for i, desc in ipairs(node.sd) do
                node.cnSd[i] = self:T(desc)
            end
        end
    end
    ConPrintf("[Translate] Injected %d tree node names", count)
end

return Translate
```

- [ ] **Step 2: Verify module loads without errors**

This will be verified in Task 4 when we hook it into Main.lua.

- [ ] **Step 3: Commit**

```bash
git add src/Modules/Translate.lua
git commit -m "feat: add Translate.lua core localization module"
```

---

## Task 4: Hook Translate into Main.lua + smoke test

**Files:**
- Modify: `src/Modules/Main.lua` (lines 17-19)

- [ ] **Step 1: Add Translate loading after Data module**

Open `src/Modules/Main.lua`. After line 20 (`LoadModule("Modules/Data")`), add:

```lua
LoadModule("Modules/Data")
LoadModule("Modules/Translate")   -- <-- add this line
```

Then after line 24 (`LoadModule("Modules/BuildSiteTools")`), add the init call:

```lua
LoadModule("Modules/BuildSiteTools")
Translate:Init()                    -- <-- add this line
```

The resulting section should look like:

```lua
LoadModule("GameVersions")
LoadModule("Modules/Common")
LoadModule("Modules/CalcFormat")
LoadModule("Modules/Data")
LoadModule("Modules/Translate")
LoadModule("Modules/ModTools")
LoadModule("Modules/ItemTools")
LoadModule("Modules/CalcTools")
LoadModule("Modules/BuildSiteTools")
Translate:Init()
```

- [ ] **Step 2: Smoke test — run PoB and check console**

Run: Launch PathOfBuilding.exe (or the appropriate runtime)

Expected console output:
```
[Translate] Loaded 65600 translations
[Translate] Injected XXX gem names
[Translate] Injected XXX item base names
```

If the application crashes, check the error message — it will indicate which dictionary file failed to load.

If it loads but shows no Chinese text, that's expected — we haven't modified any rendering code yet.

- [ ] **Step 3: Verify no regressions**

Confirm: All PoB functionality works normally in English mode. Toggle `Translate.enabled = false` in the module and restart if needed to verify.

- [ ] **Step 4: Commit**

```bash
git add src/Modules/Main.lua
git commit -m "feat: hook Translate module into Main.lua startup"
```

---

## Task 5: Gem name display — GemSelectControl

**Files:**
- Modify: `src/Classes/GemSelectControl.lua`

This task makes gem names appear in Chinese in the dropdown selector.

- [ ] **Step 1: Modify the dropdown display text (line ~448)**

Find (around line 448):
```lua
local gemText = gemData and gemData.name or "<No matches>"
```

Replace with:
```lua
local gemText = gemData and Translate:Name(gemData) or "<No matches>"
```

- [ ] **Step 2: Modify text setting on gem selection (lines ~625, 636, 654, 664)**

Find all occurrences of:
```lua
self:SetText(self.gems[self.list[self.selIndex]].name)
```

Replace each with:
```lua
self:SetText(Translate:Name(self.gems[self.list[self.selIndex]]))
```

There are approximately 4 occurrences. Find them with:
Run: `grep -n 'self:SetText(self.gems\[self.list\[self.selIndex\]\].name)' src/Classes/GemSelectControl.lua`

- [ ] **Step 3: Modify sort comparison to use cnName when enabled (lines ~344-345)**

Find:
```lua
local nameA = (self.gems[a] and self.gems[a].name) or a
local nameB = (self.gems[b] and self.gems[b].name) or b
```

Replace with:
```lua
local nameA = (self.gems[a] and Translate:Name(self.gems[a])) or a
local nameB = (self.gems[b] and Translate:Name(self.gems[b])) or b
```

- [ ] **Step 4: Verify — run PoB and open the gem selector**

1. Launch PoB
2. Open a build, go to Skills tab
3. Click on a gem slot to open the dropdown
4. Expected: Gem names should appear in Chinese (e.g., "冰霜脉冲" instead of "Ice Nova")
5. Search should still work by typing (both English and Chinese if Unicode supported)

- [ ] **Step 5: Commit**

```bash
git add src/Classes/GemSelectControl.lua
git commit -m "feat: display Chinese gem names in GemSelectControl dropdown"
```

---

## Task 6: BuildDisplayStats label injection + display

**Files:**
- Modify: `src/Modules/BuildDisplayStats.lua`
- Modify: `src/Classes/CalcSectionControl.lua`

This task translates sidebar stat labels like "Average Hit" → "平均击中".

- [ ] **Step 1: Add cnLabel to BuildDisplayStats entries**

We need to add a `cnLabel` field to each entry in the `displayStats` table. Instead of manually editing 263 lines, we'll leverage the existing `ui.lua` dictionary at runtime.

Open `src/Classes/CalcSectionControl.lua`. Find where `subSec.label` is rendered (around line 236):

```lua
DrawString(x + 3, lineY + 3, "LEFT", 16, "VAR BOLD", textColor..subSec.label..":")
```

Replace with:
```lua
local displayLabel = Translate:Label(subSec.label, subSec.cnLabel)
DrawString(x + 3, lineY + 3, "LEFT", 16, "VAR BOLD", textColor..displayLabel..":")
```

Find the second occurrence where subSec.data.extra is rendered (same area):
```lua
local x = x + 3 + DrawStringWidth(16, "VAR BOLD", subSec.label) + 10
```

Replace with:
```lua
local x = x + 3 + DrawStringWidth(16, "VAR BOLD", displayLabel) + 10
```

- [ ] **Step 2: Inject cnLabel into displayStats at startup**

In `src/Modules/Translate.lua`, add to the `Init()` function (after `InjectItemBaseNames()`):

```lua
self:InjectDisplayStatLabels()
```

Add the function:

```lua
function Translate:InjectDisplayStatLabels()
    if not displayStats then return end
    local count = 0
    for _, stat in ipairs(displayStats) do
        if stat.label then
            local cn = self.dict[stat.label]
            if cn and cn ~= stat.label then
                stat.cnLabel = cn
                count = count + 1
            end
        end
    end
    ConPrintf("[Translate] Injected %d display stat labels", count)
end
```

Note: `displayStats` is a local in `BuildDisplayStats.lua` but is returned. In `Data.lua` it's loaded and stored. Check the exact variable path — it may be `data.displayStats` or loaded differently. Verify by searching:

Run: `grep -rn "displayStats" src/Modules/Data.lua | head -5`

Adjust the function to use the correct path (e.g., `data.displayStats` instead of just `displayStats`).

- [ ] **Step 3: Verify — run PoB and check sidebar stats**

1. Launch PoB with a build
2. Look at the sidebar (left panel) stat labels
3. Expected: Labels like "Average Hit" should show as "平均击中" when Translate.enabled is true

- [ ] **Step 4: Commit**

```bash
git add src/Modules/Translate.lua src/Classes/CalcSectionControl.lua
git commit -m "feat: translate sidebar stat labels via cnLabel injection"
```

---

## Task 7: Build.lua sidebar labels

**Files:**
- Modify: `src/Modules/Build.lua`

This translates hardcoded sidebar labels like "LIFE", "ARMOUR", "EVASION" etc.

- [ ] **Step 1: Identify all hardcoded label strings**

Run: `grep -n 'DrawString.*"LIFE"\|"ARMOUR"\|"EVASION"\|"ENERGY SHIELD"\|"BLOCK"\|"RESISTS"\|"DODGE"\|"WARD"' src/Modules/Build.lua`

These are around lines 1779-1864 in the monster stats section.

- [ ] **Step 2: Replace each hardcoded string with Translate:T() call**

For each hardcoded label, replace:
```lua
DrawString(xPos + (labelWidth / 2), yPos, "CENTER_X", 16, "VAR BOLD", "LIFE")
```
with:
```lua
DrawString(xPos + (labelWidth / 2), yPos, "CENTER_X", 16, "VAR BOLD", Translate:T("LIFE"))
```

Repeat for: "ENERGY SHIELD", "ARMOUR", "EVASION", "BLOCK", "RESISTS", "DODGE", "WARD", and any other hardcoded stat labels found in step 1.

Note: The exact line numbers may vary. Use the grep output from step 1 to find them all.

- [ ] **Step 3: Verify — run PoB and check sidebar**

1. Launch PoB with a build
2. Look at the character panel / monster stats sidebar
3. Expected: Labels should show Chinese translations when enabled

- [ ] **Step 4: Commit**

```bash
git add src/Modules/Build.lua
git commit -m "feat: translate hardcoded sidebar labels in Build.lua"
```

---

## Task 8: Passive tree node display

**Files:**
- Modify: `src/Classes/PassiveTreeView.lua`

This translates passive tree node names and stat descriptions in the tree view and tooltips.

- [ ] **Step 1: Hook tree node injection into tree loading**

The passive tree is loaded lazily via `main:LoadTree(treeVersion)` in `Main.lua:315`. We need to inject cnName after the tree loads.

In `src/Modules/Main.lua`, find the `main:LoadTree` function (around line 315):

```lua
function main:LoadTree(treeVersion)
    if self.tree[treeVersion] then
        data.setJewelRadiiGlobally(treeVersion)
        return self.tree[treeVersion]
    elseif isValueInTable(treeVersionList, treeVersion) then
        data.setJewelRadiiGlobally(treeVersion)
        self.tree[treeVersion] = new("PassiveTree", treeVersion)
        return self.tree[treeVersion]
    end
```

After the `self.tree[treeVersion] = new("PassiveTree", treeVersion)` line, add:

```lua
        self.tree[treeVersion] = new("PassiveTree", treeVersion)
        Translate:InjectTreeNodeNamesForTree(self.tree[treeVersion])  -- <-- add
        return self.tree[treeVersion]
```

Add the tree-specific injection function to `Translate.lua`:

```lua
function Translate:InjectTreeNodeNamesForTree(treeObj)
    if not treeObj or not treeObj.nodes then return end
    local count = 0
    for _, node in pairs(treeObj.nodes) do
        if node.name then
            local cn = self.dict[node.name]
            if cn and cn ~= node.name then
                node.cnName = cn
                count = count + 1
            end
        end
        if node.sd then
            node.cnSd = {}
            for i, desc in ipairs(node.sd) do
                node.cnSd[i] = self:T(desc)
            end
        end
    end
    ConPrintf("[Translate] Injected %d tree node names for version %s", count, treeObj.version or "?")
end
```

- [ ] **Step 2: Modify PassiveTreeView to display cnName**

Run: `grep -n 'node\.name\|\.sd\[' src/Classes/PassiveTreeView.lua | head -20`

For each place where `node.name` is rendered (typically in tooltip building or node label drawing), replace:
```lua
-- rendering node name
DrawString(x, y, "LEFT", 16, "VAR", node.name)

-- with
DrawString(x, y, "LEFT", 16, "VAR", Translate:Name(node))
```

For stat descriptions in tooltips, replace:
```lua
-- rendering node.sd entries
for _, line in ipairs(node.sd) do

-- with
local sd = (Translate.enabled and node.cnSd) or node.sd
for _, line in ipairs(sd) do
```

The exact locations depend on the PassiveTreeView code structure. Search and identify each occurrence.

- [ ] **Step 3: Verify — run PoB and hover over passive tree nodes**

1. Launch PoB, go to Tree tab
2. Hover over passive nodes
3. Expected: Node names and stat descriptions should appear in Chinese
4. Allocating/deallocating nodes should still work correctly

- [ ] **Step 4: Commit**

```bash
git add src/Modules/Main.lua src/Modules/Translate.lua src/Classes/PassiveTreeView.lua
git commit -m "feat: translate passive tree node names and stat descriptions"
```

---

## Task 9: Tooltip text translation

**Files:**
- Modify: `src/Classes/Tooltip.lua`

This is the largest-impact change — `Tooltip:AddLine()` is called 351 times across the codebase. Translating at this single point covers all tooltips.

- [ ] **Step 1: Modify TooltipClass:AddLine to translate text**

Open `src/Classes/Tooltip.lua`. Find the `AddLine` function (line 111):

```lua
function TooltipClass:AddLine(size, text, font, background)
    if text then
        local fontToUse
        if main.showFlavourText then
            fontToUse = font or "VAR"
        else
            fontToUse = "VAR"
        end
```

After `if text then`, add translation:

```lua
function TooltipClass:AddLine(size, text, font, background)
    if text then
        -- Translate text if localization is enabled
        if Translate and Translate.enabled then
            text = Translate:TranslateTooltipText(text)
        end
        local fontToUse
```

- [ ] **Step 2: Add the tooltip text translation helper to Translate.lua**

Add to `src/Modules/Translate.lua`:

```lua
--- Translate tooltip text, preserving PoB color codes (^xRRGGBB, ^0-^9).
function Translate:TranslateTooltipText(text)
    if not text or not self.enabled then return text end

    -- PoB uses ^X color codes. We need to:
    -- 1. Strip color codes to get the plain text
    -- 2. Look up the plain text in the dictionary
    -- 3. If found, replace the plain portion with translation, keeping color codes
    --
    -- For simple cases (text is just a translatable string with optional color prefix):
    local plain = text:gsub("%^%d", ""):gsub("%^x%x%x%x%x%x", "")
    local cn = self.dict[plain]

    if cn then
        -- Re-apply any leading color code from original text
        local colorPrefix = text:match("^(%^%d)") or text:match("^(%^x%x%x%x%x%x)") or ""
        return colorPrefix .. cn
    end

    return text
end
```

Note: This is a simplified implementation that handles the common case of color code + plain text. Complex cases (text with embedded color changes, dynamic values) will fall through untranslated, which is safe — they just show in English.

- [ ] **Step 3: Verify — run PoB and check item tooltips**

1. Launch PoB with a build that has items equipped
2. Hover over items in the Items tab
3. Expected: Some tooltip lines should show Chinese translations
4. Stat descriptions and mod text may or may not translate depending on CSV coverage
5. Verify no crashes or garbled text

- [ ] **Step 4: Commit**

```bash
git add src/Classes/Tooltip.lua src/Modules/Translate.lua
git commit -m "feat: add tooltip text translation in AddLine"
```

---

## Task 10: SkillsTab + ItemsTab + ConfigTab

**Files:**
- Modify: `src/Classes/SkillsTab.lua`
- Modify: `src/Classes/ItemsTab.lua`
- Modify: `src/Classes/ConfigTab.lua`

These tabs display skill names, item names, and config option labels.

- [ ] **Step 1: SkillsTab — translate skill slot display names**

Run: `grep -n 'gemData\.name\|gem\.name\|skill\.name' src/Classes/SkillsTab.lua | head -15`

For each place where gem/skill names are displayed, wrap with `Translate:Name()`:
```lua
-- Before
DrawString(x, y, "LEFT", 16, "VAR", gemData.name)

-- After
DrawString(x, y, "LEFT", 16, "VAR", Translate:Name(gemData))
```

- [ ] **Step 2: ItemsTab — translate item display names**

Run: `grep -n 'item\.name\|baseName\|itemBase\.name' src/Classes/ItemsTab.lua | head -15`

For item name display, replace with `Translate:Name()`:
```lua
-- Before
DrawString(x, y, "LEFT", 16, "VAR", item.name)

-- After
DrawString(x, y, "LEFT", 16, "VAR", Translate:Name(item))
```

For item base names in dropdowns/lists, use `Translate:Name()` on the itemBase object.

- [ ] **Step 3: ConfigTab — translate config option labels**

Run: `grep -n '\.label\|DrawString.*"Enemy .*\|DrawString.*"Player' src/Classes/ConfigTab.lua | head -15`

Config options use a list of options with labels. Inject cnLabel similar to BuildDisplayStats:

Add to `Translate.lua` Init():
```lua
self:InjectConfigOptionLabels()
```

```lua
function Translate:InjectConfigOptionLabels()
    local count = 0
    -- Config options are stored in the calcs environment
    -- Search for the specific data structure and inject cnLabel
    if data.configOptions then
        for _, opt in ipairs(data.configOptions) do
            if opt.label then
                local cn = self.dict[opt.label]
                if cn and cn ~= opt.label then
                    opt.cnLabel = cn
                    count = count + 1
                end
            end
            if opt.options then
                for _, sub in ipairs(opt.options) do
                    if sub.label then
                        local cn = self.dict[sub.label]
                        if cn and cn ~= sub.label then
                            sub.cnLabel = cn
                            count = count + 1
                        end
                    end
                end
            end
        end
    end
    ConPrintf("[Translate] Injected %d config option labels", count)
end
```

Verify the exact data structure by searching:
Run: `grep -rn "configOption\|ConfigOption" src/Modules/Data.lua | head -5`

- [ ] **Step 4: Verify — run PoB and check all three tabs**

1. Skills tab: gem names in slots should be Chinese
2. Items tab: item names should be Chinese
3. Config tab: option labels and dropdown options should be Chinese

- [ ] **Step 5: Commit**

```bash
git add src/Classes/SkillsTab.lua src/Classes/ItemsTab.lua src/Classes/ConfigTab.lua src/Modules/Translate.lua
git commit -m "feat: translate skill, item, and config display names"
```

---

## Task 11: Language toggle + font detection polish

**Files:**
- Modify: `src/Modules/Translate.lua`
- Modify: `src/Modules/Main.lua`

- [ ] **Step 1: Add keyboard shortcut for language toggle**

In `src/Modules/Main.lua`, find the `OnKeyDown` handler. Add a shortcut (e.g., Ctrl+L):

Find the section where key handlers are defined. Add before any existing key handler:
```lua
-- Toggle translation language
if key == "l" and IsKeyDown("CTRL") then
    Translate:Toggle()
    return
end
```

- [ ] **Step 2: Verify toggle works**

1. Launch PoB
2. Press Ctrl+L
3. Expected: Console shows `[Translate] Language: English`
4. Press Ctrl+L again
5. Expected: Console shows `[Translate] Language: 中文` and UI text switches

- [ ] **Step 3: Commit**

```bash
git add src/Modules/Translate.lua src/Modules/Main.lua
git commit -m "feat: add Ctrl+L language toggle shortcut"
```

---

## Task 12: Install script + README

**Files:**
- Create: `install.md`
- Create: `tools/install.py` (or `install.sh`)

- [ ] **Step 1: Write README with install instructions**

Create `README_ZH.md` at project root with:

```markdown
# Path of Building (PoE2) — 中文本地化插件

## 安装

1. 确保已安装 PathOfBuilding-PoE2
2. 将 `SimpleGraphicExtend.dll` 复制到 PoB 的 `runtime/` 目录
3. 将 `FZ_ZY.ttf` 复制到 PoB 的 `runtime/SimpleGraphic/Fonts/` 目录
4. 将 `zhCN/` 目录复制到 PoB 根目录
5. 将 `src/Modules/Translate.lua` 复制到 PoB 的 `src/Modules/` 目录
6. 按照补丁说明修改 `src/Modules/Main.lua`（添加 2 行代码）

## 使用

- 启动 PoB 后自动显示中文界面
- 按 `Ctrl+L` 可切换中英文

## 更新翻译数据

```bash
python tools/csv2lua.py /path/to/PoeCharm2/Data/Translate/zh-rCN zhCN
```

## 字体依赖

中文显示需要 PoeCharm2 的 `SimpleGraphicExtend.dll`。该 DLL 为 SimpleGraphic 引擎添加 Unicode 支持。
无此 DLL 时，翻译数据仍会加载，但中文字符可能无法正确渲染。

## 致谢

翻译数据来源于 [PoeCharm2](https://github.com/) 项目。
```

- [ ] **Step 2: Commit**

```bash
git add README_ZH.md
git commit -m "docs: add Chinese plugin README with install instructions"
```

---

## Self-Review

### Spec Coverage

| Spec Section | Task |
|---|---|
| 3. Translate.lua core module | Task 3 |
| 4. csv2lua.py + dictionary format | Task 1, 2 |
| 5. UI file modifications (11 files) | Tasks 5-10 |
| 6. Font detection | Task 3 (CheckFontSupport), Task 12 (README) |
| 7. Language switching | Task 11 |
| 8. Install + distribution | Task 12 |
| 9. Implementation phases | All tasks follow Phase 1-4 order |

### Placeholder Scan

- Task 8, Step 2: "Search and identify each occurrence" — the exact line numbers depend on PassiveTreeView code. The grep command is provided to find them. This is acceptable since the exact locations must be verified at implementation time.
- Task 10, Step 3: Config option data structure path needs verification. The grep command is provided. Acceptable.

### Type Consistency

- `Translate:Name(obj)` returns `string` — used consistently in Tasks 5, 7, 8, 10
- `Translate:Label(label, cnLabel)` returns `string` — used in Task 6
- `Translate:T(key)` returns `string` — used in Tasks 7, 8, 9
- `gem.cnName` field injected in `InjectGemNames()` — read in Task 5 via `Translate:Name()`
- `stat.cnLabel` field injected in `InjectDisplayStatLabels()` — read in Task 6
- All consistent.
