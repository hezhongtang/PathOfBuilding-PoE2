#!/usr/bin/env python3
"""install.py — Apply Chinese localization patches to a PathOfBuilding-PoE2 installation.

Usage: python3 tools/install.py <pob_root>

This script modifies PoB source files to integrate the Translate module.
It backs up originals with .bak extension and is idempotent (re-running is safe).
"""
import os
import re
import shutil
import sys


def backup(path: str) -> str:
    """Create .bak backup if not already present."""
    bak = path + ".bak"
    if not os.path.exists(bak):
        shutil.copy2(path, bak)
        print(f"  Backed up: {bak}")
    return bak


def is_patched(content: str, marker: str) -> bool:
    """Check if a patch marker already exists in the content."""
    return marker in content


def patch_file(path: str, patches: list[tuple[str, str, str]]) -> None:
    """Apply a list of (old, new, marker) patches to a file."""
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    changed = False
    for old, new, marker in patches:
        if is_patched(content, marker):
            print(f"  Already patched: {marker}")
            continue
        if old not in content:
            print(f"  WARNING: pattern not found for {marker}")
            continue
        content = content.replace(old, new, 1)
        changed = True
        print(f"  Patched: {marker}")

    if changed:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)


def main(pob_root: str) -> int:
    src = os.path.join(pob_root, "src")
    if not os.path.isdir(src):
        print(f"ERROR: {src} is not a directory")
        return 1

    modules = os.path.join(src, "Modules")
    classes = os.path.join(src, "Classes")

    # --- Copy Translate.lua and zhCN/ ---
    translate_src = os.path.join("src", "Modules", "Translate.lua")
    translate_dst = os.path.join(modules, "Translate.lua")
    if os.path.isfile(translate_src):
        os.makedirs(os.path.dirname(translate_dst), exist_ok=True)
        shutil.copy2(translate_src, translate_dst)
        print(f"  Copied: Translate.lua")

    zhcn_src = os.path.join("src", "zhCN")
    zhcn_dst = os.path.join(src, "zhCN")
    if os.path.isdir(zhcn_src):
        if os.path.exists(zhcn_dst):
            shutil.rmtree(zhcn_dst)
        shutil.copytree(zhcn_src, zhcn_dst)
        print(f"  Copied: zhCN/ ({len(os.listdir(zhcn_dst))} files)")

    # --- Patch Main.lua ---
    main_lua = os.path.join(modules, "Main.lua")
    if os.path.isfile(main_lua):
        backup(main_lua)
        patch_file(main_lua, [
            # Task 4: Load Translate as global
            (
                'LoadModule("Modules/Data")\nLoadModule("Modules/ModTools")',
                'LoadModule("Modules/Data")\nTranslate = LoadModule("Modules/Translate")\nLoadModule("Modules/ModTools")',
                "Translate = LoadModule",
            ),
            # Task 4: Init after Unicode detection
            (
                'self:DetectUnicodeSupport()\n\tself.modes = { }',
                'self:DetectUnicodeSupport()\n\tTranslate:Init()\n\tself.modes = { }',
                "Translate:Init()",
            ),
            # Task 9: Inject tree nodes after load
            (
                'self.tree[treeVersion] = new("PassiveTree", treeVersion)\n\t\treturn self.tree[treeVersion]',
                'self.tree[treeVersion] = new("PassiveTree", treeVersion)\n\t\tif Translate then Translate:InjectTreeNodes(self.tree[treeVersion]) end\n\t\treturn self.tree[treeVersion]',
                "Translate:InjectTreeNodes",
            ),
            # Task 12: Ctrl+L toggle
            (
                'function main:OnKeyDown(key, doubleClick)\n\tt_insert(self.inputEvents',
                'function main:OnKeyDown(key, doubleClick)\n\tif key == "l" and IsKeyDown("CTRL") and Translate then\n\t\tTranslate:Toggle()\n\t\treturn\n\tend\n\tt_insert(self.inputEvents',
                'Translate:Toggle()',
            ),
        ])
    else:
        print(f"  WARNING: {main_lua} not found")

    # --- Patch StatDescriber.lua ---
    statdesc = os.path.join(modules, "StatDescriber.lua")
    if os.path.isfile(statdesc):
        backup(statdesc)
        patch_file(statdesc, [
            (
                'local statDesc = desc.text:gsub("{(%d)}"',
                'local template = desc.text\n\t\t\tif Translate and Translate.enabled then\n\t\t\t\ttemplate = Translate:TranslateTemplate(desc.text)\n\t\t\tend\n\t\t\tlocal statDesc = template:gsub("{(%d)}"',
                "Translate:TranslateTemplate",
            ),
        ])

    # --- Patch Build.lua ---
    build_lua = os.path.join(modules, "Build.lua")
    if os.path.isfile(build_lua):
        backup(build_lua)
        with open(build_lua, "r", encoding="utf-8") as f:
            content = f.read()

        changed = False

        # Task 7: Inject displayStats labels
        marker7 = "Translate:InjectDisplayStatLabels"
        if marker7 not in content:
            old = 'self.displayStats, self.minionDisplayStats, self.extraSaveStats = LoadModule("Modules/BuildDisplayStats")'
            if old in content:
                new = old + '\n\tif Translate then\n\t\tTranslate:InjectDisplayStatLabels(self.displayStats)\n\t\tTranslate:InjectDisplayStatLabels(self.minionDisplayStats)\n\tend'
                content = content.replace(old, new, 1)
                changed = True
                print(f"  Patched: {marker7}")

        # Task 8: Sidebar labels
        for label in ["LIFE", "ENERGY SHIELD", "ARMOUR", "EVASION", "BLOCK", "RESISTS"]:
            marker8 = f'Translate:T("{label}")'
            if marker8 not in content:
                # LabelControl with color code prefix
                content = content.replace(
                    f'.."{label}")',
                    f'..Translate:T("{label}"))',
                )
                # DrawStringWidth
                content = content.replace(
                    f'"VAR BOLD", "{label}")',
                    f'"VAR BOLD", Translate:T("{label}"))',
                )
                changed = True

        if changed:
            with open(build_lua, "w", encoding="utf-8") as f:
                f.write(content)
            print(f"  Patched: Build.lua labels")
        else:
            print(f"  Already patched: Build.lua")

    # --- Patch GemSelectControl.lua ---
    gem_ctrl = os.path.join(classes, "GemSelectControl.lua")
    if os.path.isfile(gem_ctrl):
        backup(gem_ctrl)
        with open(gem_ctrl, "r", encoding="utf-8") as f:
            content = f.read()

        changed = False
        if "Translate:Name(gemData)" not in content:
            content = content.replace(
                'gemData and gemData.name or "<No matches>"',
                'gemData and Translate:Name(gemData) or "<No matches>"',
            )
            content = content.replace(
                '.gems[a].name) or a',
                '.gems[a])) or a',
            )
            content = content.replace(
                '.gems[b].name) or b',
                '.gems[b])) or b',
            )
            content = content.replace(
                'self.gems[self.list[self.selIndex]].name)',
                'Translate:Name(self.gems[self.list[self.selIndex]]))',
            )
            changed = True

        if changed:
            with open(gem_ctrl, "w", encoding="utf-8") as f:
                f.write(content)
            print(f"  Patched: GemSelectControl.lua")
        else:
            print(f"  Already patched: GemSelectControl.lua")

    # --- Summary ---
    print("\nInstallation complete!")
    print("  - Press Ctrl+L in PoB to toggle Chinese/English")
    print("  - Backups saved with .bak extension")
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: python3 {sys.argv[0]} <pob_root>")
        sys.exit(1)
    sys.exit(main(sys.argv[1]))
