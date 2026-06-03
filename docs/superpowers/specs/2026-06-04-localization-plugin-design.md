# PoB 中文本地化插件设计文档

**日期**: 2026-06-03（v3 复核修订）
**状态**: 待实现
**方案**: C — 三层翻译架构（名称注入 + StatDescriber 模板补丁 + 成品整句回退）

> **v3 修订说明**：v2 继续对照真实启动流程后发现 2 个执行级风险：`Translate:Init()` 若放在 `Main.lua` 顶层会早于 `main = new(...)` 和 `main:DetectUnicodeSupport()`，导致读取 `main.unicode` 时崩溃；`LoadModule("zhCN/gems")` 的运行时查找目录是 `src/` 语境，因此字典必须安装到 `src/zhCN/`（或安装脚本必须把运行目录切到等价位置）。本版把加载与初始化拆开：顶层只 `Translate = LoadModule("Modules/Translate")`，初始化移入 `main:Init()` 的 Unicode 检测之后；所有字典输出路径改为 `src/zhCN/*.lua`。

> **v2 修订说明**：v1（方案 B「双字段注入 + UI 整句查字典」）经对照真实代码复核后发现 4 处会导致功能失效的硬伤，核心是**词缀/属性翻译注入层选错**——PoB 的描述文本是「填好数值的成品」（`15% increased ...`），而字典是「带 `{0}` 占位符的模板」，整句精确匹配会 100% miss 所有带数值条目（约占翻译量的 65%）。本版改为在 PoB 的描述格式化引擎 `StatDescriber.lua` 上做单点模板替换，从根本上解决占位符不匹配问题。所有代码引用均已对照当前代码库行号校验。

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
| **红线** | 永不修改 `data.*.name`、`node.dn`、`node.name` 等被用作**逻辑键/判断**的英文字段 |
| **技术栈** | 运行时纯 Lua，维护工具 Python |
| **翻译来源** | PoeCharm2 的 66 个 CSV 文件（~66K 条）；注意 PoeCharm2 源自 PoE1，**对 PoE2 数据的覆盖率必须实测**（见 §7.3） |
| **字体依赖** | 需要 PoeCharm 的 `SimpleGraphicExtend.dll` 支持 Unicode |

### 1.3 当前代码库现状（已校验）

| 指标 | 数值 | 来源 |
|------|------|------|
| PoB Lua 文件 | ~1,088 个 | — |
| `DrawString` 调用 | 174 处 | — |
| `Tooltip:AddLine` 调用 | 351 处 | `Tooltip.lua:111` |
| **描述格式化引擎** | `StatDescriber.lua`（319 行） | `Data.lua:616` 加载为 `data.describeStats` |
| **stat 模板文件** | `src/Data/StatDescriptions/*.lua` | `stat_descriptions.lua` 含 `{0}`/`{}`/`{:+d}` 占位符 |
| 翻译 CSV 文件 | 66 个 | `PoeCharm2/Data/Translate/zh-rCN/`（已确认存在） |
| 翻译条目总数 | ~66,754 行 | — |
| 模板类条目 | `statDescriptions.csv` 36,285 条含 `{0}`/`{}` | 给 StatDescriber 用 |

### 1.4 关键事实（决定架构的代码证据）

| # | 事实 | 证据 | 设计影响 |
|---|------|------|---------|
| F1 | 描述文本经 `StatDescriber` 用 `desc.text:gsub("{(%d)}", …)` 填入数值 | `StatDescriber.lua:277` | 词缀翻译必须 hook **模板层**（填值前），不能查成品 |
| F2 | PoB 模块靠**全局变量**暴露，`LoadModule(...)` 不接返回值 | `Main.lua:20`、`main = new(...)` `:50` | `Translate` 必须设为全局，否则 `Translate:Init()` 崩溃 |
| F3 | `displayStats` 是 `BuildDisplayStats.lua` 的 **local**，经 `return` 暴露为 `build.displayStats` | `BuildDisplayStats.lua:10,263`、`Build.lua:310` | 注入路径是 `build.displayStats`，时机是 build 创建时（非启动时） |
| F4 | 天赋树渲染节点名用 `node.dn`，且 `node.dn` 被用作逻辑判断 | `PassiveTreeView.lua:1554`、`:558`（`dn=="Intelligence"`） | 绝不覆盖 `dn`；用独立 `cnDn`，仅渲染处取值 |
| F5 | `node.sd = node.stats`，是**预格式化的固定数值字符串** | `PassiveTree.lua:196` | 天赋描述不走 StatDescriber，用成品整句查 `tree_sd.csv` |
| F6 | gem 下拉的 `gemData` 直接是 `build.data.gems` 的对象引用 | `GemSelectControl.lua:100,106` | 注入 `data.gems` 的 `cnName` 对下拉可见 |
| F7 | PoB 已有 Unicode 检测 `main:DetectUnicodeSupport()` → `main.unicode` | `Main.lua:287` | 复用，勿重复造轮子 |
| F8 | `Launch.lua` 用 `PLoadModule("Modules/Main")`，模块路径按 `src/` 语境解析 | `Launch.lua:71`；`HeadlessWrapper.lua:124-132` | 字典应位于 `src/zhCN/*.lua`，`LoadModule("zhCN/gems")` 才稳定 |

---

## 2. 架构设计

### 2.1 三层翻译机制（核心）

翻译文本按 PoB 的处理方式分三类，对应三种注入机制：

| 类别 | 内容 | PoB 处理方式 | 翻译机制 | 数据源 |
|------|------|------------|---------|--------|
| **A. 名称类** | 宝石名、物品基底名、UI 标签、天赋节点名 | 直接渲染固定字符串 | 注入 `cnName`/`cnLabel`/`cnDn` + 渲染处取值（带字典 fallback） | `Gems_*.csv`、`Items_*.csv`、`*Tab.csv`、`tree_dn.csv` |
| **B. 可变数值描述** | 装备词缀、技能 stat、怪物 stat | `StatDescriber` 用 `{0}` 模板填值 | **StatDescriber 模板 hook**：填值前把英文模板换成中文模板 | `statDescriptions.csv`（36K 模板） |
| **C. 固定数值描述** | 天赋树节点描述 `node.sd` | 预格式化成品字符串 | 成品整句查字典（数值固定，可精确匹配） | `tree_sd.csv`（成品翻译） |

> **关键洞察**：v1 把 B 类也当 C 类处理（整句查字典），但 B 类的数值是运行时填入的变量（装备词缀有数值范围），成品字符串无法穷举。只有在 `StatDescriber` 取出英文模板、填值**之前**替换为中文模板，才能复用 PoB 的填值逻辑。A、B、C 三类的字典 key 空间互不重叠（A=名称、B=带`{0}`、C=带固定数字），可合并到同一 `dict` 表。

### 2.2 整体流程

```
PoB 启动 (Launch.lua → PLoadModule("Modules/Main"))
  │
  ├─ Modules/Main.lua
  │    ├─ LoadModule("Modules/Data")              ← data.gems / data.itemBases / data.describeStats
  │    ├─ Translate = LoadModule("Modules/Translate")  ← 新增：捕获返回值赋全局 (F2)，仅加载不初始化
  │    ├─ ...(ModTools/ItemTools/CalcTools/BuildSiteTools)
  │    └─ main:Init()
  │         ├─ self:DetectUnicodeSupport()
  │         └─ Translate:Init()                     ← 新增：此时 main.unicode 已可读，注入名称类 cnName/cnLabel
  │
  ├─ Modules/Translate.lua (核心模块，全局)
  │    ├─ 加载 zhCN/*.lua 合并为 self.dict
  │    ├─ 注入 A 类名称 (cnName/cnLabel/cnDn) 到 data 对象
  │    └─ 提供 T() / Name() / Label() / TranslateTemplate() 查询函数
  │
  ├─ Modules/StatDescriber.lua (源码补丁，B 类核心)
  │    └─ :277 填值前：desc.text → 中文模板 (Translate.dict[desc.text])
  │
  ├─ Modules/Build.lua (C3 注入点)
  │    └─ :310 LoadModule("BuildDisplayStats") 后：注入 build.displayStats 的 cnLabel
  │
  ├─ Classes/PassiveTree*.lua (C 类 + A 类节点名)
  │    └─ 节点名渲染取 cnDn；node.sd 整句查 tree_sd 成品
  │
  ├─ src/zhCN/ (翻译数据，6 个 .lua；LoadModule 路径为 zhCN/xxx)
  │    ├─ gems.lua / items.lua / ui.lua / config.lua   — A 类名称
  │    ├─ stats.lua                                      — B 类模板（含 {0}）
  │    └─ tree.lua                                       — A 类节点名 + C 类成品 sd
  │
  └─ tools/csv2lua.py (离线维护，含匹配率自检)
```

### 2.3 名称类双字段策略（A 类）

所有 A 类数据对象保留原始英文字段，新增 `cn` 前缀字段；查询函数带**字典 fallback**，降低对「注入命中」的硬依赖：

```lua
gem.name   = "Ice Nova"   -- 逻辑键，永不改变
gem.cnName = "冰霜新星"    -- 显示字段，仅 UI 用

node.dn    = "Lightning Damage"  -- 逻辑键（被 dn=="Intelligence" 等判断使用，永不改变，F4）
node.cnDn  = "闪电伤害"           -- 显示字段，仅在 PassiveTreeView:1554 渲染处取值
```

---

## 3. 核心模块：Translate.lua

### 3.1 模块结构与全局化（修正 F2）

```lua
-- src/Modules/Translate.lua
local Translate = {
    enabled = true,    -- 语言开关：true=中文, false=英文
    dict = {},         -- 翻译字典（英文→中文 / 模板→模板 / 成品→成品）
}
-- 末尾 return Translate；由 Main.lua 用 `Translate = LoadModule(...)` 捕获为全局
return Translate
```

> **v1 缺陷**：v1 用 `local Translate` + `return Translate`，但 Main.lua 直接 `Translate:Init()` 会因 `Translate` 为 nil 崩溃。修正：挂载点必须 `Translate = LoadModule("Modules/Translate")`（见 §3.8）。
>
> **v2 缺陷**：`Translate:Init()` 不能放在 Main.lua 顶层；顶层执行时 `main` 尚未创建，`main.unicode` 也尚未检测。初始化必须放进 `main:Init()`，紧跟 `self:DetectUnicodeSupport()` 之后。

### 3.2 初始化流程

```lua
function Translate:Init()
    -- Step 1: 加载翻译字典（合并 A/B/C 三类到同一表）
    self.dict = {}
    self:LoadDict("zhCN/gems")
    self:LoadDict("zhCN/items")
    self:LoadDict("zhCN/stats")    -- B 类模板（含 {0}）
    self:LoadDict("zhCN/tree")     -- A 类节点名 + C 类成品 sd
    self:LoadDict("zhCN/ui")
    self:LoadDict("zhCN/config")
    ConPrintf("[Translate] Loaded %d translations", self:Count())

    -- Step 2: 注入 A 类名称（启动时 data 已构建完成）
    self:InjectGemNames()       -- data.gems   (F6)
    self:InjectItemBaseNames()  -- data.itemBases

    -- 注意：
    -- · displayStats 的 cnLabel 在 build 创建时注入（Build.lua:310 后），非此处 (F3)
    -- · 天赋节点 cnDn / cnSd 在 main:LoadTree 后注入（懒加载，F5）
    -- · 词缀/技能/怪物描述无需注入，由 StatDescriber 运行时模板替换（B 类）
end

function Translate:LoadDict(path)
    local ok, result = pcall(LoadModule, path)
    if ok and type(result) == "table" then
        for k, v in pairs(result) do self.dict[k] = v end
    else
        ConPrintf("[Translate] Warning: failed to load dictionary: %s", path)
    end
end

function Translate:Count()
    local n = 0
    for _ in pairs(self.dict) do n = n + 1 end
    return n
end
```

> **v1 缺陷已删除**：v1 在 `Init()` 里调 `CheckFontSupport()` 重复检测 Unicode，并有一个空的 `InjectStatDescriptions()`（注释「Phase 3 处理」但从未实现）。本版删除二者——字体检测复用 `main.unicode`（§9），描述翻译由 StatDescriber 承担。

### 3.3 查询函数（带字典 fallback，修正 H3）

```lua
--- 通用字符串翻译（成品整句查找，用于 C 类与固定 UI 文本）
function Translate:T(key)
    if not key or not self.enabled then return key end
    return self.dict[key] or key
end

--- 数据对象显示名：cnName → 字典 → 英文（三级 fallback）
function Translate:Name(obj)
    if not obj then return "" end
    if not self.enabled then return obj.name or "" end
    return obj.cnName or self.dict[obj.name] or obj.name or ""
end

--- 天赋节点显示名：cnDn → 字典 → dn（dn 永不被覆盖，F4）
function Translate:NodeName(node)
    if not node then return "" end
    if not self.enabled then return node.dn or "" end
    return node.cnDn or self.dict[node.dn] or node.dn or ""
end

--- 标签：cnLabel → 字典 → label
function Translate:Label(label, cnLabel)
    if not self.enabled then return label end
    return cnLabel or self.dict[label] or label
end
```

> `Name`/`NodeName`/`Label` 即使对象未被成功注入 `cn*` 字段，仍会再查一次字典，因此不依赖「注入循环命中」这一脆弱前提。

### 3.4 模板翻译（B 类，供 StatDescriber 调用）

```lua
--- 把英文 stat 模板换成中文模板（保留 {0}/{}/{:+d} 占位符原样）。
--- StatDescriber 在填值前调用，填值逻辑完全复用 PoB 原实现。
function Translate:TranslateTemplate(template)
    if not template or not self.enabled then return template end
    return self.dict[template] or template
end
```

### 3.5 名称注入函数（A 类）

```lua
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

--- displayStats 的 cnLabel —— 由 Build.lua:310 后调用，传入 build.displayStats（F3）
function Translate:InjectDisplayStatLabels(displayStats)
    if type(displayStats) ~= "table" then return end
    for _, stat in ipairs(displayStats) do
        if stat.label then
            local cn = self.dict[stat.label]
            if cn and cn ~= stat.label then stat.cnLabel = cn end
        end
    end
end

--- 天赋节点 cnDn + cnSd —— 由 main:LoadTree 后对单棵树调用（F4/F5）
function Translate:InjectTreeNodes(treeObj)
    if not treeObj or not treeObj.nodes then return end
    local count = 0
    for _, node in pairs(treeObj.nodes) do
        if node.dn then
            local cn = self.dict[node.dn]      -- A 类节点名 → cnDn（不覆盖 dn）
            if cn and cn ~= node.dn then node.cnDn = cn; count = count + 1 end
        end
        if node.sd then                         -- C 类成品 sd 整句查 tree_sd
            node.cnSd = {}
            for i, line in ipairs(node.sd) do
                node.cnSd[i] = self.dict[line] or line
            end
        end
    end
    ConPrintf("[Translate] Injected %d node names (tree %s)", count, treeObj.treeVersion or "?")
end
```

### 3.6 语言切换

```lua
function Translate:Toggle()
    self.enabled = not self.enabled
    self:InvalidateActiveBuild()  -- 标记当前 build 重算 + 清 tooltip 缓存
    ConPrintf("[Translate] Language: %s", self.enabled and "中文" or "English")
end

-- 仅 BUILD 模式有 calcsTab；切换后强制重算并清缓存（字段均已对照源码校验）
function Translate:InvalidateActiveBuild()
    local build = main and main.modes and main.mode and main.modes[main.mode]
    if build and build.calcsTab then
        build.modFlag = true    -- 主重算标志（Build.lua 内 8 处设置 self.modFlag）
        build.buildFlag = true  -- 重建输出显示
        if build.itemsTab and build.itemsTab.displayItemTooltip then
            build.itemsTab.displayItemTooltip:Clear()
        end
    end
end
```

> 名称/标签类（cnName/cnDn/cnLabel）切换后下一帧渲染自动生效；但已算好的词缀与已缓存 tooltip 需经上面的重算标志刷新。`build.calcsTab.modFlag`/`treeTab.modFlag` 并非有效读取字段——`modFlag` 在 build 本体上。

### 3.8 Main.lua 挂载点（修正 F2/F8）

`Main.lua:20` 后加载全局模块；`main:Init()` 内 `self:DetectUnicodeSupport()` 后初始化：

```lua
LoadModule("Modules/Data")
Translate = LoadModule("Modules/Translate")  -- 捕获返回值赋全局（关键）；此处不 Init
LoadModule("Modules/ModTools")
LoadModule("Modules/ItemTools")
LoadModule("Modules/CalcTools")
LoadModule("Modules/BuildSiteTools")
```

```lua
function main:Init()
    self:DetectUnicodeSupport()
    Translate:Init()                          -- main.unicode 已可读；data 已构建
    self.modes = { }
    ...
end
```

字典文件生成到 `src/zhCN/*.lua`，运行时仍用 `LoadModule("zhCN/gems")` 等短路径加载。

---

## 4. StatDescriber 模板补丁（B 类核心，新增）

### 4.1 原理

`StatDescriber.lua` 返回的格式化函数在 `:277` 处取出英文模板 `desc.text`（如 `"{0}% increased Fire Damage"`），用一连串 `gsub` 把 `{0}`/`{}`/`{:+d}`/`{0:+d}` 替换为实际数值。**只需在 gsub 之前把 `desc.text` 换成中文模板**，填值逻辑完全不动。

### 4.2 补丁（`src/Modules/StatDescriber.lua:277` 前插入 2 行）

```lua
        -- 原 :277
        -- local statDesc = desc.text:gsub("{(%d)}", function(n) ...

        -- 改为：
        local template = desc.text
        if Translate and Translate.enabled then
            template = Translate:TranslateTemplate(desc.text)
        end
        local statDesc = template:gsub("{(%d)}", function(n)
            ... -- 后续所有 gsub 链保持原样
```

### 4.3 覆盖范围与优势

- **单点覆盖**：所有词缀、技能 stat、怪物 stat、装备隐式/显式 mod 都经此函数 → 一处补丁全覆盖。
- **占位符安全**：中文模板保留 `{0}` 等占位符（PoeCharm2 的 `statDescriptions.csv` 已是此格式），数值由 PoB 原逻辑填入，格式完全一致。
- **替代 v1 的两处错误方案**：v1 的 Task 8（`node.cnSd[i]=self:T(desc)` 对动态描述）与 Task 9（Tooltip 整句查词缀）大部分不再需要——Tooltip 退化为仅翻译固定 UI 文本兜底（§8）。

### 4.4 占位符格式风险（重要）

PoeCharm2 源自 PoE1，其 `statDescriptions.csv` 的占位符约定（`{0}` 等）须与 **PoE2 PoB 的 `desc.text`** 完全一致才能命中。PoB 还存在 `{}`、`{:+d}`、`{0:+d}` 等变体。**必须用 §7.3 的匹配率自检脚本实测命中率**；若命中率偏低，需在 csv2lua 中做占位符归一化映射。

---

## 5. 翻译数据格式

### 5.1 三类 key 示例（已实测）

```csv
# A 类名称（Gems/Items/tree_dn）
"Ice Nova",冰霜新星
"Nailed Fist",拳钉

# B 类模板（statDescriptions.csv，含占位符）
"{0}% increased Implicit Modifier magnitudes","基底词缀幅度提高 {0}%"
"Socketed Golem Skills have {0}% increased Attack and Cast Speed","插槽内魔像技能攻击和施法速度加快 {0}%"

# C 类成品（tree_sd.csv，数值写死）
"25% increased Lightning Damage","闪电伤害提高 25%"
"+15% to Lightning Resistance","+15% 闪电抗性"
```

### 5.2 Lua 字典格式（输出）

```lua
-- zhCN/stats.lua  (B 类，保留占位符)
return {
    ["{0}% increased Fire Damage"] = "火焰伤害提高 {0}%",
    -- ...
}
```

### 5.3 字典文件与 CSV 映射

| Lua 文件 | 类别 | 来源 CSV | 预计条目 |
|----------|------|---------|---------|
| `src/zhCN/gems.lua` | A | `Gems_data.csv`, `Gems_data.txt.csv`, `Gems_tag.csv` | ~1,700 |
| `src/zhCN/items.lua` | A | `Items_*.csv`（10 个）, `Uniques.txt.csv` | ~5,500 |
| `src/zhCN/stats.lua` | **B** | `statDescriptions.csv`, `stats_words_prefix.csv`, `stats_words_suffix.csv` | ~43,600 |
| `src/zhCN/tree.lua` | A+C | `tree_dn.csv`(A名), `tree_sd.csv`(C成品), `tree_rt.csv`, `passiveTree.csv` | ~11,000 |
| `src/zhCN/ui.lua` | A | `GUI.csv`, `Main.csv`, `*Tab.csv`（14 个） | ~2,000 |
| `src/zhCN/config.lua` | A | `ConfigOptions.csv`, `Data.csv`, `Calc*.csv`（9 个） | ~1,800 |

---

## 6. UI 文件修改清单（精简修正版）

### 6.1 修改原则

1. 名称类调 `Translate:Name/NodeName/Label`，描述类靠 StatDescriber 补丁自动覆盖。
2. 不修改任何计算逻辑；不覆盖被用作逻辑判断的英文字段（`dn`、`name`）。
3. 所有取值函数内部判断 `enabled`，英文模式零影响。

### 6.2 修改清单（已校验行号）

| # | 文件 | 修改点 | 类型 |
|---|------|--------|------|
| 1 | `Modules/Main.lua:20` + `main:Init()`（:53） | `Translate = LoadModule(...)`（顶层加载）+ `Translate:Init()`（`DetectUnicodeSupport` 后） | 入口（F2/F8） |
| 2 | `Modules/StatDescriber.lua:277` | 填值前替换中文模板（2 行） | **B 类核心** |
| 3 | `Modules/Build.lua:310` | `LoadModule("BuildDisplayStats")` 后注入 `cnLabel` | C3 注入时机 |
| 4 | `Classes/CalcSectionControl.lua:246,248`（折叠态另见 `:240`） | section header 取 `Translate:Label(subSec.label, subSec.cnLabel)`。注意 `:22` 用 `subSec.label` 生成 id，故 label 是逻辑键，只能旁路不可覆盖 | A 标签 |
| 5 | `Classes/GemSelectControl.lua:344,448,625,636,654,664` | 下拉/选中/排序取 `Translate:Name(gemData)` | A 名称 |
| 6 | `Classes/PassiveTreeView.lua:1554,1556` | 节点名渲染取 `Translate:NodeName(node)`；node.sd 用 `node.cnSd` | A+C |
| 7 | ~~`SkillsTab.lua`~~ | 技能槽宝石名走 `GemSelectControl`（`:747`），**已由 #5 覆盖**，无需单独改 | — |
| 8 | `Classes/ItemListControl.lua:128`, `ItemDBControl.lua:318` | `GetRowValue` 对 UNIQUE/RELIC 取 `Translate:T(item.name)`；rare/magic 随机名**不译** | A 名称 |
| 9 | `Classes/ConfigTab.lua:160,544` | `varData.label`（来自 `ConfigOptions`）包 `Translate:T()` | A 标签 |
| 10 | `Modules/Build.lua:1779-1864` | 硬编码 `"LIFE"/"ARMOUR"…` 包 `Translate:T()` | A 文本 |
| 11 | `Classes/Tooltip.lua:119` | **逐行**翻译（拆 `\n` 循环内），仅兜底固定 UI 文本 | A 兜底（H1） |

> 相比 v1 的 11 文件「整句查字典」，本版把词缀/技能/怪物描述（最大头）收敛到 #2 单点补丁，#6/#11 大幅简化。

### 6.3 修改模式示例

```lua
-- 模式 A：节点名（PassiveTreeView.lua:1554，绝不改 node.dn 本身）
-- 改前：local nodeName = node.dn
local nodeName = Translate:NodeName(node)

-- 模式 B：标签（CalcSectionControl.lua:246，宽度测量 :248）
-- 改前：DrawString(x+3, lineY+3, "LEFT", 16, "VAR BOLD", textColor..subSec.label..":")
local displayLabel = Translate:Label(subSec.label, subSec.cnLabel)
DrawString(x+3, lineY+3, "LEFT", 16, "VAR BOLD", textColor..displayLabel..":")

-- 模式 C：宝石名（GemSelectControl.lua:448）
-- 改前：local gemText = gemData and gemData.name or "<No matches>"
local gemText = gemData and Translate:Name(gemData) or "<No matches>"
```

### 6.4 Tooltip 逐行翻译（修正 H1）

`Tooltip:AddLine(size, text, font, background)`（`:111`）内部按 `\n` 拆行（`:119`）。翻译应在拆行循环内对每行 `line` 进行，而非对整个 `text`：

```lua
for line in s_gmatch(text .. "\n", "([^\n]*)\n") do
    if Translate and Translate.enabled then line = Translate:T(line) end  -- 逐行兜底
    ... -- 原 wrap/insert 逻辑
end
```

> 词缀正文已由 StatDescriber 译好后传入，此处 `T()` 只兜底「整行固定 UI 文本」（如 "Right click to remove"）。

---

## 7. csv2lua.py 转换工具

### 7.1 功能

- 读取 PoeCharm2 `Data/Translate/zh-rCN/` 的 CSV，按 §5.3 合并为 `src/zhCN/` 下 6 个 Lua 文件
- 处理转义（引号、反斜杠、换行）；跳过空行
- **保留 `{0}` 等占位符原样**（B 类模板不可破坏）
- 生成带条目数注释的 Lua 文件
- **匹配率自检**（§7.3）

### 7.2 核心逻辑

（实现见 plan Task 1；与 v1 一致，重点是 B 类占位符不做任何改写。）

### 7.3 匹配率自检（新增，应对 PoE1→PoE2 风险）

生成字典后，必须实测三类命中率，否则可能「字典很大但实际全 fallback 英文」：

```python
# tools/check_coverage.py（伪逻辑）
# A 类：data.gems / data.itemBases 的 name 在 gems/items 字典命中比例
# B 类：抽样 src/Data/StatDescriptions/*.lua 的 desc.text，在 stats 字典命中比例
# C 类：抽样某棵 tree 的 node.sd，在 tree 字典命中比例
# 输出每类命中率；B 类 < 80% 时提示需占位符归一化
```

期望阈值：A ≥ 95%、C ≥ 90%、B ≥ 80%（B 受 PoE1/PoE2 模板差异影响最大）。

---

## 8. 字体方案

### 8.1 依赖

| 组件 | 来源 | 用途 |
|------|------|------|
| `SimpleGraphicExtend.dll` | PoeCharm2 | 扩展 SimpleGraphic 支持 Unicode |
| `FZ_ZY.ttf` | PoeCharm2 `Data/Fonts/` | 方正中文字体 |

### 8.2 部署

- `SimpleGraphicExtend.dll` → PoB `runtime/`
- `FZ_ZY.ttf` → PoB `runtime/SimpleGraphic/Fonts/`

### 8.3 检测（复用 PoB，修正 H2）

**不新增检测**。PoB 已在 `main:Init` 调 `main:DetectUnicodeSupport()`（`Main.lua:287`：`self.unicode = type(_G.utf8) == "table"`）。插件直接读 `main.unicode`：

```lua
-- 在需要的位置（如 Init 末尾或首帧）
if not main.unicode then
    ConPrintf("[Translate] Unicode 未启用，请安装 SimpleGraphicExtend.dll 以正确显示中文。")
end
```

### 8.4 兼容性

- 无 DLL：翻译数据仍注入，但中文可能显示为方块；红线保证英文逻辑不受影响。
- 有 DLL：完整中文渲染。

---

## 9. 安装与分发

### 9.1 目录结构

```
PoB-Chinese-Plugin/
├── src/Modules/Translate.lua        -- 核心模块
├── src/zhCN/                         -- 6 个字典 .lua（运行时 LoadModule 路径）
├── patches/                          -- 源码补丁（StatDescriber/Main/Build/...）
│   └── *.patch  或  安装脚本自动应用
├── runtime/SimpleGraphicExtend.dll
├── runtime/SimpleGraphic/Fonts/FZ_ZY.ttf
├── tools/csv2lua.py
├── tools/check_coverage.py
└── README_ZH.md
```

> v2 强调：本插件除拷贝文件外，还需对 PoB 源码打补丁（Main/StatDescriber/Build/PassiveTreeView 等），故分发应含补丁或自动安装脚本，而非纯文件覆盖。

### 9.2 安装步骤

1. 下载 Release 包
2. 拷贝 `runtime/` 字体与 DLL、`src/zhCN/`、`src/Modules/Translate.lua`
3. 应用源码补丁（脚本自动或手动按 §6.2）
4. 运行 PoB — 自动加载，`Ctrl+L` 切换语言

### 9.3 卸载

还原补丁文件 + 删除 `Translate.lua`、`src/zhCN/` 即恢复英文。

---

## 10. 实施阶段

### Phase 1：基础设施
1. `csv2lua.py` + 单元测试
2. 生成 6 个字典 + **匹配率自检**（卡 B 类命中率）
3. `Translate.lua`（全局化 + 三类查询 + 名称注入）
4. Main.lua 挂载（`Translate = LoadModule`，`main:Init()` 内 `Translate:Init()`）+ 冒烟测试

### Phase 2：描述翻译（B 类，最大价值）
5. **StatDescriber.lua 模板补丁**（词缀/技能/怪物全覆盖）

### Phase 3：名称与标签（A 类）
6. GemSelectControl（宝石名）
7. Build.lua:310 + CalcSectionControl（displayStats 标签）
8. Build.lua 硬编码侧栏标签
9. PassiveTreeView（节点 cnDn + node.cnSd）+ main:LoadTree 注入 hook
10. SkillsTab / ItemsTab / ConfigTab
11. Tooltip 逐行兜底

### Phase 4：完善
12. 语言切换（Ctrl+L，核对冲突）+ 切换重绘
13. 字体提示（复用 main.unicode）
14. 全场景测试
15. 安装脚本 + README

---

## 11. 风险与缓解（更新）

| 风险 | 影响 | 缓解 |
|------|------|------|
| **B 类占位符格式 PoE1≠PoE2** | 词缀大面积不命中 | §7.3 匹配率自检；必要时 csv2lua 做占位符归一化 |
| 字典目录放错 | 启动时 6 个字典全加载失败 | 固定生成/安装到 `src/zhCN/`；`LoadModule("zhCN/...")` 从 `src` 语境解析 |
| `Translate:Init()` 过早 | 启动即因 `main`/`main.unicode` 为空崩溃 | 顶层只加载模块，初始化移入 `main:Init()` 的 Unicode 检测之后 |
| 上游 PoB 更新冲突 | 需重打补丁 | 补丁小而集中（StatDescriber 仅 2 行）；用 Git 逐文件合并 |
| `SimpleGraphicExtend.dll` 版本不兼容 | 中文无法渲染 | 提供版本说明；复用 `main.unicode` 检测并提示 |
| 名称未命中 | 部分仍英文 | 三级 fallback `cnName→dict→英文` 兜底 |
| PoB 数据结构变化 | 注入失败 | 每个注入点 nil 检查 + 查询函数 fallback |
| build 级 displayStats 时机 | 标签不译 | 注入移至 `Build.lua:310` 后（F3） |
| Toggle 后缓存未刷新 | 切换不即时生效 | Toggle 触发脏标记/重绘（plan Task 12） |
| 启动性能（66K 字典 + 注入遍历） | 启动延迟 | 字典 O(1) 查找；注入仅启动一次；实测启动耗时 |

---

## 附录：v1 → v2 关键变更对照

| v1（方案 B） | v2（方案 C） | 原因 |
|---|---|---|
| 词缀/技能/天赋描述整句查字典 | B 类走 StatDescriber 模板 hook；C 类（天赋）才整句查 | v1 对带数值成品查模板字典 100% miss（F1） |
| `local Translate` + `Translate:Init()` | `Translate = LoadModule(...)` 全局化 | v1 必崩（F2） |
| 顶层 `Translate:Init()` | `main:Init()` 中 `self:DetectUnicodeSupport()` 后初始化 | v2 会早于 `main` 创建而崩溃 |
| 根目录 `zhCN/` | `src/zhCN/` | `LoadModule` 按程序工作目录/脚本目录解析 |
| `InjectDisplayStatLabels` 查全局/`data.displayStats`，启动时注入 | 查 `build.displayStats`，build 创建时注入 | 路径+时机双错（F3） |
| 渲染 `node.name`，`Translate:Name` 取 cnName | 渲染 `node.dn`，`NodeName` 取 cnDn，dn 不覆盖 | 渲染字段错位 + dn 被逻辑判断占用（F4） |
| `CheckFontSupport` 自检 Unicode | 复用 `main.unicode` | 重复造轮子（F7） |
| 空 `InjectStatDescriptions`（占位） | 删除，由 StatDescriber 承担 | v1 自评「all consistent」是假阳性（M3） |
| 无匹配率验证 | 新增 `check_coverage.py` | PoeCharm2 源自 PoE1，覆盖率必须实测 |
