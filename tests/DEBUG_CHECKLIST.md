# Localization Debug Checklist

## Prerequisites
- [ ] `cp PoeCharm2/SimpleGraphicExtend.dll runtime/`
- [ ] `cp PoeCharm2/Data/Fonts/FZ_ZY.ttf runtime/SimpleGraphic/Fonts/`

## Launch
- [ ] PoB starts without Lua error
- [ ] Console shows `[Translate] Loaded XXXXX translations`
- [ ] Console shows `[Translate] Injected XXXX gem names`

## B-class — Stat Descriptions
- [ ] Hover item → mod lines show Chinese with correct numbers (e.g. `火焰伤害提高 25%`)
- [ ] Unmatched templates stay English (no `{0}` leaking to UI)
- [ ] Skill tooltip descriptions in Chinese

## A-class — Names
- [ ] Gem dropdown shows Chinese names (e.g. `冰霜新星`)
- [ ] Gem search by English still works
- [ ] Tree node hover → name in Chinese
- [ ] Tree node allocation still works (click)
- [ ] Intelligence/Dexterity/Strength allocation works (logic keys intact)

## Sidebar
- [ ] LIFE / ARMOUR / EVASION / ENERGY SHIELD / BLOCK / RESISTS → Chinese
- [ ] Section headers in Calcs tab → Chinese
- [ ] Row labels (Mana, Life, etc.) in Calcs → Chinese
- [ ] Collapse/expand sections still works

## Items & Config
- [ ] UNIQUE item names in list → Chinese
- [ ] RARE item names → NOT translated (kept original)
- [ ] Config tab checkboxes → Chinese labels
- [ ] Config search by English still works

## Tooltip
- [ ] Fixed lines (e.g. "Right click to remove") → translated
- [ ] Equipping/Removing block breaks render correctly (no formatting glitch)

## Ctrl+L Toggle
- [ ] Ctrl+L → switches to English
- [ ] Ctrl+L again → switches back to Chinese
- [ ] No crash during switch
- [ ] Stat values correct after switch (not zeroed)

## Ctrl+C on Tree Node
- [ ] Paste result → node name is Chinese
- [ ] Paste result → stat lines are Chinese (not mixed)

## Regression — English Mode
- [ ] Ctrl+L to English → all UI back to normal
- [ ] Add/remove skill works
- [ ] Equip/unequip item works
- [ ] Tree allocate/deallocate works
- [ ] Calcs output correct

---

## Failure → Report

```
Step: ___
What happened: ___
Console error (if any): ___
```
