# PoB 中文本地化插件设计文档

**日期**: 2026-06-04
**状态**: 待实现
**方案**: B — 双字段数据注入 + UI 文件选择性补丁

---

## 1. 项目概述

### 1.1 目标

为 PathOfBuilding-PoE2 (社区版) 开发中文本地化插件，实现：

- 全界面中文翻译（天赋树、技能宝石、物品/词缀、UI 界面）
- 中英文动态切换
- 社区分发，其他用户可安装使用

### 1.2 核心约束

| 约束 | 说明 |
|------|------|
| **红线** | 永不修改 `data.*.name` 等英文逻辑字段 |
| **技术栈** | 运行时纯 Lua，维护工具 Python |
| **翻译来源** | PoeCharm2 的 66 个 CSV 文件（~66K 条） |
| **字体依赖** | 需要 PoeCharm 的 `SimpleGraphicExtend.dll` 支持 Unicode |

### 1.3 当前代码库现状

| 指标 | 数值 |
|------|------|
| PoB Lua 文件 | ~1,088 个 |
| `DrawString` 调用 | 174 处 |
| `Tooltip:AddLine` 调用 | 351 处 |
| 翻译 CSV 文件 | 66 个 |
| 翻译条目总数 | ~66,754 行 |
| 最大单文件 | `statDescriptions.csv` (42,766 行) |

---

## 2. 架构设计

### 2.1 整体流程

```
PoB 启动
  │
  ├─ Launch.lua
  │    └─ PLoadModule("Modules/Main")
  │
  ├─ Modules/Main.lua
  │    ├─ LoadModule("Modules/Data")       ← 数据加载
  │    ├─ LoadModule("Modules/Translate")  ← 新增：翻译模块
  │    └─ Translate:Init()                  ← 新增：注入 cnName
  │
  ├─ Modules/Translate.lua (核心模块)
  │    ├─ 加载 zhCN/*.lua 字典文件
  │    ├─ 注入 cnName / cnLabel 到数据对象
  │    └─ 提供 T(key) / Name(obj) / Label(l, cn) 查询函数
  │
  ├─ zhCN/ (翻译数据目录)
  │    ├─ gems.lua        — 技能宝石翻译 (~1,700 条)
  │    ├─ items.lua       — 物品基底翻译 (~5,500 条)
  │    ├─ stats.lua       — 词缀/属性描述翻译 (~43,600 条)
  │    ├─ tree.lua        — 天赋树翻译 (~11,000 条)
  │    ├─ ui.lua          — UI 界面翻译 (~2,000 条)
  │    └─ config.lua      — 配置选项翻译 (~1,800 条)
  │
  ├─ 修改的 UI 文件 (~11 个)
  │    └─ 渲染时用 Translate:Name(obj) 或 Translate:Label(l, cn)
  │
  └─ Python 工具链 (离线维护，不分发)
       └─ tools/csv2lua.py — CSV → Lua 字典转换
```

### 2.2 双字段分离策略

所有数据对象保留原始英文字段，新增 `cn` 前缀字段：

```lua
-- 注入前
gem.name = "Ancestral Cry"

-- 注入后
gem.name = "Ancestral Cry"       -- 逻辑键，永不改变
gem.cnName = "先祖战吼"           -- 显示字段，仅用于 UI
```

```lua
-- 标签类数据
stat.label = "Average Hit"
stat.cnLabel = "平均击中"
```

---

## 3. 核心模块：Translate.lua

### 3.1 模块结构

```lua
-- src/Modules/Translate.lua

local Translate = {
    enabled = true,    -- 语言开关：true=中文, false=英文
    dict = {},         -- 翻译字典（英文→中文映射）
    hasUnicode = false -- Unicode 字体支持标记
}

return Translate
```

### 3.2 初始化流程

```lua
function Translate:Init()
    -- Step 1: 检测字体支持
    self:CheckFontSupport()

    -- Step 2: 加载翻译字典
    self.dict = {}
    self:MergeDict(LoadModule("zhCN/gems"))
    self:MergeDict(LoadModule("zhCN/items"))
    self:MergeDict(LoadModule("zhCN/stats"))
    self:MergeDict(LoadModule("zhCN/tree"))
    self:MergeDict(LoadModule("zhCN/ui"))
    self:MergeDict(LoadModule("zhCN/config"))

    -- Step 3: 注入 cnName 到数据对象
    self:InjectGemNames()
    self:InjectItemBaseNames()
    self:InjectTreeNodes()
    self:InjectStatDescriptions()

    -- Step 4: 注入 UI 标签翻译
    self:InjectUILabels()

    ConPrintf("[Translate] Initialized: %d translations loaded", self:Count())
end
```

### 3.3 字典合并

```lua
function Translate:MergeDict(newDict)
    if not newDict then return end
    for k, v in pairs(newDict) do
        self.dict[k] = v
    end
end
```

### 3.4 查询函数

```lua
-- 通用翻译查询
function Translate:T(key)
    if not key or not self.enabled then return key end
    return self.dict[key] or key
end

-- 数据对象名称：优先 cnName
function Translate:Name(obj)
    if not obj then return "" end
    if not self.enabled then return obj.name or "" end
    return obj.cnName or obj.name or ""
end

-- 标签：优先 cnLabel
function Translate:Label(label, cnLabel)
    if not self.enabled then return label end
    return cnLabel or label
end
```

### 3.5 数据注入函数

```lua
function Translate:InjectGemNames()
    if not data.gems then return end
    for _, gem in pairs(data.gems) do
        if gem.name then
            gem.cnName = self.dict[gem.name] or gem.name
        end
    end
end

function Translate:InjectItemBaseNames()
    if not data.itemBases then return end
    for name, base in pairs(data.itemBases) do
        base.cnName = self.dict[name] or name
    end
end

function Translate:InjectTreeNodes()
    -- 天赋树通过 PassiveTree 类加载，存储在 data.nodes 中
    -- 每个节点有 .name 和 .sd (stat descriptions) 字段
    -- 注入 cnName 和 cnSd (翻译后的 stat descriptions 列表)
    -- 注意：天赋树按版本懒加载 (main:LoadTree)，需要在加载后注入
    -- 方案：hook main:LoadTree()，在 PassiveTree 构造完成后注入
    if not data.tree or not data.tree.nodes then return end
    for _, node in pairs(data.tree.nodes) do
        if node.name then
            node.cnName = self.dict[node.name] or node.name
        end
        -- sd 是 stat description 字符串数组
        if node.sd then
            node.cnSd = {}
            for i, desc in ipairs(node.sd) do
                node.cnSd[i] = self:T(desc)
            end
        end
    end
end

function Translate:InjectStatDescriptions()
    -- statDescriptions 有 42K+ 条，是 stat ID → 描述模板的映射
    -- CSV 中的翻译保留了 {0}, {1} 等占位符，格式与英文一致
    -- 示例："{0}% increased Physical Damage" → "{0}% 增加物理伤害"
    -- 注入方式：将翻译添加到 stat description 查找表中
    -- 作为 cn 前缀的备用描述，tooltip 构建时优先取中文版本
    -- 由于 stat description 系统复杂，Phase 3 中处理 tooltip 时实现
end
```

### 3.6 语言切换

```lua
function Translate:Toggle()
    self.enabled = not self.enabled
    -- PoB 的渲染是每帧执行的 (OnFrame)，不需要手动触发重绘
    -- cnName/cnLabel 已注入到数据对象中，Toggle 只翻转 enabled flag
    -- 下一帧渲染时所有 Translate:Name()/Translate:Label() 调用
    -- 自动根据新的 enabled 值返回对应语言文本
    ConPrintf("[Translate] Language: %s", self.enabled and "中文" or "English")
end
```

### 3.7 字体支持检测

```lua
function Translate:CheckFontSupport()
    -- PoB 已有此检测: Main.lua:285
    -- self.hasUnicode = type(_G.utf8) == "table"
    self.hasUnicode = (type(_G.utf8) == "table")
    if not self.hasUnicode then
        ConPrintf("[Translate] Warning: Unicode support not detected.")
        ConPrintf("[Translate] Install SimpleGraphicExtend.dll for Chinese font support.")
    end
    return self.hasUnicode
end
```

### 3.8 Main.lua 挂载点

在 `Main.lua` 中添加两行：

```lua
-- 原有代码
LoadModule("Modules/Data")
-- 新增翻译模块
LoadModule("Modules/Translate")
Translate:Init()
-- 原有代码继续
LoadModule("Modules/ModTools")
```

---

## 4. 翻译数据格式

### 4.1 CSV 格式（输入）

PoeCharm2 的 CSV 格式统一为：

```csv
"English Text","中文文本"
```

示例（`Gems_data.csv`）：

```csv
"Max Stages",最大阶数
"Lightning Surge",闪电奔腾
"Corpse Explosion",灵柩爆炸
```

### 4.2 Lua 字典格式（输出）

`csv2lua.py` 将 CSV 转为 Lua 表：

```lua
-- zhCN/gems.lua
-- auto-generated by csv2lua.py from Gems_data.csv, Gems_data.txt.csv, Gems_tag.csv
return {
    ["Max Stages"] = "最大阶数",
    ["Lightning Surge"] = "闪电奔腾",
    ["Corpse Explosion"] = "灵柩爆炸",
    -- ... 1700 entries total
}
```

### 4.3 字典文件与 CSV 映射

| Lua 文件 | 来源 CSV 文件 | 预计条目 |
|----------|--------------|---------|
| `zhCN/gems.lua` | `Gems_data.csv`, `Gems_data.txt.csv`, `Gems_tag.csv` | ~1,700 |
| `zhCN/items.lua` | `Items_Accessories.txt.csv`, `Items_Armour.txt.csv`, `Items_Flasks.txt.csv`, `Items_Gems.csv`, `Items_Gems.txt.csv`, `Items_Jewels.txt.csv`, `Items_Minions.csv`, `Items_Oils.csv`, `Items_Weapons.txt.csv`, `Uniques.txt.csv` | ~5,500 |
| `zhCN/stats.lua` | `statDescriptions.csv`, `stats_words_prefix.csv`, `stats_words_suffix.csv` | ~43,600 |
| `zhCN/tree.lua` | `tree_sd.csv`, `tree_dn.csv`, `tree_rt.csv`, `passiveTree.csv` | ~11,000 |
| `zhCN/ui.lua` | `GUI.csv`, `Main.csv`, `CalcSections.csv`, `BuildDisplayStats.csv`, `Help.csv`, `NotesTab.csv`, `PartyTab.csv`, `SkillsTab.csv`, `ItemsTab.csv`, `CalcsTab.csv`, `CompareTab.csv`, `ConfigTab.csv`, `ImportTab.csv`, `TreeTab.csv` | ~2,000 |
| `zhCN/config.lua` | `ConfigOptions.csv`, `Data.csv`, `CalcSetup.csv`, `CalcBreakdown.csv`, `CalcDefence.csv`, `CalcOffence.csv`, `BuildDisplayStats.csv`, `BuildListControl.csv`, `CalcSections.csv` | ~1,800 |

---

## 5. csv2lua.py 转换工具

### 5.1 功能

- 读取 PoeCharm2 `Data/Translate/zh-rCN/` 下的 CSV 文件
- 合并同类 CSV 为一个 Lua 文件
- 处理特殊字符转义（引号、反斜杠）
- 跳过空翻译行
- 生成带注释的 Lua 文件

### 5.2 核心逻辑

```python
#!/usr/bin/env python3
"""csv2lua.py — 将 PoeCharm2 翻译 CSV 转为 PoB Lua 字典"""

import csv
import os
import sys

# 合并映射：Lua 输出文件 → 源 CSV 文件列表
MAPPINGS = {
    "gems": ["Gems_data.csv", "Gems_data.txt.csv", "Gems_tag.csv"],
    "items": [
        "Items_Accessories.txt.csv", "Items_Armour.txt.csv",
        "Items_Flasks.txt.csv", "Items_Gems.csv", "Items_Gems.txt.csv",
        "Items_Jewels.txt.csv", "Items_Minions.csv", "Items_Oils.csv",
        "Items_Weapons.txt.csv", "Uniques.txt.csv"
    ],
    "stats": ["statDescriptions.csv", "stats_words_prefix.csv", "stats_words_suffix.csv"],
    "tree": ["tree_sd.csv", "tree_dn.csv", "tree_rt.csv", "passiveTree.csv"],
    "ui": [
        "GUI.csv", "Main.csv", "CalcSections.csv", "BuildDisplayStats.csv",
        "Help.csv", "NotesTab.csv", "PartyTab.csv", "SkillsTab.csv",
        "ItemsTab.csv", "CalcsTab.csv", "CompareTab.csv", "ConfigTab.csv",
        "ImportTab.csv", "TreeTab.csv"
    ],
    "config": [
        "ConfigOptions.csv", "Data.csv", "CalcSetup.csv", "CalcBreakdown.csv",
        "CalcDefence.csv", "CalcOffence.csv", "BuildDisplayStats.csv",
        "BuildListControl.csv", "CalcSections.csv"
    ],
}


def lua_str(s: str) -> str:
    """转义字符串为 Lua 格式"""
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{s}"'


def csv_to_dict(csv_path: str) -> dict:
    """读取 CSV 文件为字典"""
    result = {}
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) >= 2 and row[0].strip() and row[1].strip():
                result[row[0].strip()] = row[1].strip()
    return result


def write_lua(lua_path: str, merged: dict, sources: list):
    """写入 Lua 字典文件"""
    with open(lua_path, "w", encoding="utf-8") as out:
        out.write(f"-- auto-generated by csv2lua.py\n")
        out.write(f"-- sources: {', '.join(sources)}\n")
        out.write(f"-- entries: {len(merged)}\n")
        out.write("return {\n")
        for key in sorted(merged.keys()):
            out.write(f"    [{lua_str(key)}] = {lua_str(merged[key])},\n")
        out.write("}\n")


def main(csv_dir: str, output_dir: str):
    os.makedirs(output_dir, exist_ok=True)
    for name, csv_files in MAPPINGS.items():
        merged = {}
        sources = []
        for csv_file in csv_files:
            csv_path = os.path.join(csv_dir, csv_file)
            if os.path.exists(csv_path):
                merged.update(csv_to_dict(csv_path))
                sources.append(csv_file)
        lua_path = os.path.join(output_dir, f"{name}.lua")
        write_lua(lua_path, merged, sources)
        print(f"  {name}.lua: {len(merged)} entries from {len(sources)} files")


if __name__ == "__main__":
    csv_dir = sys.argv[1] if len(sys.argv) > 1 else "../PoeCharm2/Data/Translate/zh-rCN"
    output_dir = sys.argv[2] if len(sys.argv) > 2 else "zhCN"
    main(csv_dir, output_dir)
```

---

## 6. UI 文件修改清单

### 6.1 修改原则

每个修改遵循统一模式：

1. 在渲染文本时，调用 `Translate:Name(obj)` 或 `Translate:Label(label, cnLabel)`
2. 不修改任何计算逻辑
3. 使用 `if Translate.enabled` 做语言判断，保证英文模式完全不受影响

### 6.2 修改清单

| # | 文件 | 修改点 | 修改类型 |
|---|------|--------|---------|
| 1 | `Modules/Main.lua` | 添加 Translate 模块加载 (2 行) | 入口挂载 |
| 2 | `Classes/Tooltip.lua` | `AddLine()` 中对传入 text 做翻译查找 | 函数拦截 |
| 3 | `Classes/PassiveTreeView.lua` | 节点名渲染 + 节点 tooltip | cnName 取值 |
| 4 | `Classes/SkillsTab.lua` | 技能槽名 + 技能 tooltip 文本 | cnName 取值 |
| 5 | `Classes/ItemsTab.lua` | 物品名 + 物品 tooltip 文本 | cnName 取值 |
| 6 | `Classes/GemSelectControl.lua` | 下拉列表中的宝石名显示 | cnName 取值 |
| 7 | `Classes/ItemListControl.lua` | 下拉列表中的物品名显示 | cnName 取值 |
| 8 | `Classes/CalcSectionControl.lua` | 属性标签 ("Player modifiers:" 等) | cnLabel 取值 |
| 9 | `Classes/ConfigTab.lua` | 配置选项下拉文本 | cnLabel 取值 |
| 10 | `Modules/Build.lua` | 侧栏统计标签 ("LIFE", "ARMOUR" 等) | cnLabel 取值 |
| 11 | `Modules/BuildDisplayStats.lua` | 统计显示 label 字段 | cnLabel 注入 |

### 6.3 修改模式示例

**模式 A：数据对象名称替换**

```lua
-- 修改前 (CalcSectionControl.lua)
DrawString(x, y, "LEFT", 16, "VAR BOLD", subSec.label)

-- 修改后
DrawString(x, y, "LEFT", 16, "VAR BOLD", Translate:Label(subSec.label, subSec.cnLabel))
```

**模式 B：数据对象字段注入**

```lua
-- 修改前 (BuildDisplayStats.lua)
{ stat = "AverageHit", label = "Average Hit", fmt = ".1f" }

-- 修改后
{ stat = "AverageHit", label = "Average Hit", cnLabel = "平均击中", fmt = ".1f" }
```

**模式 C：动态名称取值**

```lua
-- 修改前 (GemSelectControl.lua)
DrawString(x, y, "LEFT", 16, "VAR", gem.name)

-- 修改后
DrawString(x, y, "LEFT", 16, "VAR", Translate:Name(gem))
```

---

## 7. 字体方案

### 7.1 依赖

| 组件 | 来源 | 用途 |
|------|------|------|
| `SimpleGraphicExtend.dll` | PoeCharm2 | 扩展 SimpleGraphic 引擎支持 Unicode/中文字符 |
| `FZ_ZY.ttf` | PoeCharm2 `Data/Fonts/` | 方正中文字体 |

### 7.2 部署

- `SimpleGraphicExtend.dll` → 复制到 PoB `runtime/` 目录
- `FZ_ZY.ttf` → 复制到 PoB `runtime/SimpleGraphic/Fonts/` 目录

### 7.3 检测

`Translate:CheckFontSupport()` 在初始化时检测 `_G.utf8` 全局表是否存在（PoeCharm 扩展的 Unicode 支持标记）。若未检测到，输出警告但不阻止运行。

### 7.4 兼容性

- 无 `SimpleGraphicExtend.dll` 时：翻译功能正常注入数据，但中文字符可能显示为方块或缺失
- 有 DLL 时：完整中文渲染

---

## 8. 安装与分发

### 8.1 目录结构

```
PoB-Chinese-Plugin/
├── install.lua              -- 安装说明/脚本
├── src/
│   └── Modules/
│       └── Translate.lua    -- 核心翻译模块
├── zhCN/                    -- 翻译字典 (6 个 .lua 文件)
│   ├── gems.lua
│   ├── items.lua
│   ├── stats.lua
│   ├── tree.lua
│   ├── ui.lua
│   └── config.lua
├── runtime/
│   ├── SimpleGraphicExtend.dll
│   └── SimpleGraphic/
│       └── Fonts/
│           └── FZ_ZY.ttf
├── tools/
│   └── csv2lua.py           -- CSV→Lua 转换工具
└── README.md
```

### 8.2 安装步骤

1. 下载 Release 包
2. 解压到 PoB 根目录（文件自动合并到正确位置）
3. 运行 PoB — 翻译模块自动加载

### 8.3 卸载

删除以下文件即可恢复英文：
- `src/Modules/Translate.lua`
- `zhCN/` 目录
- `Main.lua` 中添加的 2 行代码

---

## 9. 实施阶段

### Phase 1：基础设施

1. 编写 `csv2lua.py` 转换工具
2. 生成 6 个 Lua 字典文件
3. 创建 `Translate.lua` 核心模块
4. 在 `Main.lua` 挂载并验证加载

### Phase 2：数据注入

5. 实现 `InjectGemNames()` — 技能宝石名翻译
6. 实现 `InjectItemBaseNames()` — 物品基底名翻译
7. 实现 `InjectTreeNodes()` — 天赋节点名翻译
8. 实现 `InjectStatDescriptions()` — 词缀描述翻译
9. 实现 `InjectUILabels()` — UI 标签翻译

### Phase 3：UI 显示

10. 修改 `GemSelectControl.lua` — 技能选择器
11. 修改 `ItemListControl.lua` — 物品选择器
12. 修改 `PassiveTreeView.lua` — 天赋树显示
13. 修改 `SkillsTab.lua` — 技能面板
14. 修改 `ItemsTab.lua` — 物品面板
15. 修改 `Tooltip.lua` — 物品/技能 tooltip
16. 修改 `CalcSectionControl.lua` — 计算面板标签
17. 修改 `Build.lua` — 侧栏统计
18. 修改 `BuildDisplayStats.lua` — 统计标签
19. 修改 `ConfigTab.lua` — 配置选项

### Phase 4：完善

20. 实现语言切换功能
21. 字体支持检测与提示
22. 测试所有翻译场景
23. 编写安装脚本和 README

---

## 10. 风险与缓解

| 风险 | 影响 | 缓解措施 |
|------|------|---------|
| 上游 PoB 更新导致合并冲突 | 需手动合并修改的 11 个文件 | 使用 Git merge，逐文件解决；修改尽量小而集中 |
| `SimpleGraphicExtend.dll` 版本不兼容 | 中文字符无法渲染 | 提供 DLL 版本兼容性说明；检测并提示用户 |
| CSV 翻译数据不完整 | 部分文本仍显示英文 | 回退机制：`cnName or name` 保证英文兜底 |
| PoB 数据结构变化 | cnName 注入失败 | Translate.lua 中对每个注入点做 nil 检查 |
| 性能影响 | 66K 条字典加载时间 | Lua 表查找 O(1)；仅初始化时加载一次 |
| stat description 动态模板 | 含 `{0}` 等占位符，翻译后格式可能不匹配 | 保留模板占位符，仅翻译固定文本部分 |
