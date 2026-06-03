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

    if not main.unicode then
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
    if not label or not self.enabled then return label end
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
        build.modFlag = true
        build.buildFlag = true
        if build.itemsTab and build.itemsTab.displayItemTooltip then
            build.itemsTab.displayItemTooltip:Clear()
        end
    end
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
