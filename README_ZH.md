# Path of Building (PoE2) — 中文本地化插件

## 安装

1. 安装 [PathOfBuilding-PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2)
2. 获取 `SimpleGraphicExtend.dll`（PoeCharm2 项目提供），放入 PoB `runtime/` 目录
3. 获取中文字体文件（如 `FZ_ZY.ttf`），放入 `runtime/SimpleGraphic/Fonts/`
4. 复制 `src/zhCN/` 目录到 PoB 的 `src/zhCN/`
5. 复制 `src/Modules/Translate.lua` 到 PoB 的 `src/Modules/`
6. 运行补丁安装脚本（见下方），或按 `docs/superpowers/plans/` 中的说明手动修改源码

### 快速安装

```bash
python3 tools/install.py /path/to/PathOfBuilding
```

此脚本会自动备份并修改 PoB 源码文件（Main.lua、StatDescriber.lua 等）。

## 使用

- 启动后自动加载中文翻译
- 按 `Ctrl+L` 随时切换中英文
- 如果没有安装 `SimpleGraphicExtend.dll`，翻译数据仍会加载，但中文字符可能无法正确渲染

## 更新翻译数据

翻译数据来源于 [PoeCharm2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) 项目：

```bash
# 从 PoeCharm2 CSV 生成 Lua 字典
python3 tools/csv2lua.py /path/to/PoeCharm2/Data/Translate/zh-rCN src/zhCN

# 验证匹配率
python3 tools/check_coverage.py
```

## 架构

三层翻译架构：

| 层级 | 方法 | 覆盖范围 |
|------|------|----------|
| A-class | `cnName`/`cnDn`/`cnLabel` 字段注入 | 宝石名、物品基础名、天赋节点名 |
| B-class | StatDescriber 模板替换（`{0}` 占位符） | 所有词缀、技能描述、怪物属性 |
| C-class | 完整字符串查找 | 天赋节点固定描述、UI 标签 |

### 覆盖率

| 类别 | 匹配率 | 说明 |
|------|--------|------|
| B-class (StatDescriber 模板) | 81.5% | 通过 80% 门控 |
| A-class (天赋节点名) | 93.8% | 高覆盖 |
| A-class (宝石名) | 36.9% | PoE2 新增技能较多 |
| C-class (完成串) | 17.6% | 作为 fallback 层 |

## 致谢

- 翻译数据来源于 **PoeCharm2** 项目
- 基于三层的翻译架构设计，确保不修改任何游戏逻辑字段
