"""Tests for check_coverage.py — coverage measurement tool."""
import os
import pathlib
import sys

import pytest

# Make tools importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tools.check_coverage import (
    _src_path,
    extract_gem_names,
    extract_stat_templates,
    extract_tree_node_names,
    extract_tree_stat_strings,
    measure_hit_rate,
    parse_lua_dict,
)


class TestParseLuaDict:
    def test_basic_key_value(self, tmp_path: pathlib.Path):
        lua_file = tmp_path / "test.lua"
        lua_file.write_text(
            '-- comment\nreturn {\n    ["hello"] = "world",\n    ["foo"] = "bar",\n}\n',
            encoding="utf-8",
        )
        result = parse_lua_dict(str(lua_file))
        assert result == {"hello": "world", "foo": "bar"}

    def test_empty_file(self, tmp_path: pathlib.Path):
        lua_file = tmp_path / "empty.lua"
        lua_file.write_text("return {\n}\n", encoding="utf-8")
        assert parse_lua_dict(str(lua_file)) == {}

    def test_preserves_braces(self, tmp_path: pathlib.Path):
        lua_file = tmp_path / "braces.lua"
        lua_file.write_text(
            'return {\n    ["{0}% increased Fire"] = "火焰伤害提高 {0}%",\n}\n',
            encoding="utf-8",
        )
        result = parse_lua_dict(str(lua_file))
        assert result["{0}% increased Fire"] == "火焰伤害提高 {0}%"

    def test_backslash_in_value(self, tmp_path: pathlib.Path):
        lua_file = tmp_path / "bs.lua"
        lua_file.write_text(
            'return {\n    ["multi\\nline"] = "多行",\n}\n',
            encoding="utf-8",
        )
        result = parse_lua_dict(str(lua_file))
        assert "multi\\nline" in result

    def test_skips_non_entry_lines(self, tmp_path: pathlib.Path):
        lua_file = tmp_path / "mixed.lua"
        lua_file.write_text(
            "-- header comment\nreturn {\n"
            '    ["key1"] = "val1",\n'
            "    -- inline comment\n"
            '    ["key2"] = "val2",\n'
            "}\n",
            encoding="utf-8",
        )
        result = parse_lua_dict(str(lua_file))
        assert result == {"key1": "val1", "key2": "val2"}


class TestMeasureHitRate:
    def test_perfect_match(self):
        haystack = {"a": "1", "b": "2", "c": "3"}
        hits, total, misses = measure_hit_rate({"a", "b"}, haystack)
        assert hits == 2
        assert total == 2
        assert misses == []

    def test_no_match(self):
        hits, total, misses = measure_hit_rate({"x", "y"}, {"a": "1"})
        assert hits == 0
        assert total == 2
        assert len(misses) == 2

    def test_partial_match(self):
        haystack = {"a": "1", "c": "3"}
        hits, total, misses = measure_hit_rate({"a", "b", "c"}, haystack)
        assert hits == 2
        assert total == 3
        assert misses == ["b"]

    def test_empty_needles(self):
        hits, total, misses = measure_hit_rate(set(), {"a": "1"})
        assert hits == 0
        assert total == 0
        assert misses == []


class TestExtractStatTemplates:
    def test_extracts_placeholder_templates(self, tmp_path: pathlib.Path):
        # _src_path adds src/ prefix, so create under tmp_path/src/Data/StatDescriptions
        stat_dir = tmp_path / "src" / "Data" / "StatDescriptions"
        stat_dir.mkdir(parents=True)
        (stat_dir / "test.lua").write_text(
            'return {\n'
            '  text="{0}% increased Fire Damage",\n'
            '  text="No placeholder here",\n'
            '  text="{1}% more Cold Damage",\n'
            '}\n',
            encoding="utf-8",
        )
        templates = extract_stat_templates(str(tmp_path))
        # Only templates with {0}/{1}/{} should be extracted
        assert "{0}% increased Fire Damage" in templates
        assert "{1}% more Cold Damage" in templates
        assert "No placeholder here" not in templates

    def test_missing_dir_returns_empty(self, tmp_path: pathlib.Path):
        assert extract_stat_templates(str(tmp_path)) == set()


class TestExtractGemNames:
    def test_extracts_names(self, tmp_path: pathlib.Path):
        gems_dir = tmp_path / "src" / "Data"
        gems_dir.mkdir(parents=True)
        (gems_dir / "Gems.lua").write_text(
            'return {\n'
            '  ["Gem/FireBall"] = { name = "Fireball" },\n'
            '  ["Gem/IceNova"] = { name = "Ice Nova" },\n'
            '}\n',
            encoding="utf-8",
        )
        names = extract_gem_names(str(tmp_path))
        assert names == {"Fireball", "Ice Nova"}


class TestExtractTreeNodeNames:
    def test_extracts_node_names(self, tmp_path: pathlib.Path):
        tree_dir = tmp_path / "src" / "TreeData" / "0_1"
        tree_dir.mkdir(parents=True)
        (tree_dir / "tree.lua").write_text(
            'return {\n'
            '  [1] = { name = "Accuracy" },\n'
            '  [2] = { name = "Life" },\n'
            '}\n',
            encoding="utf-8",
        )
        names = extract_tree_node_names(str(tmp_path))
        assert "Accuracy" in names
        assert "Life" in names


class TestSrcPath:
    def test_resolves_under_src(self):
        result = _src_path("/project", "Data", "Gems.lua")
        assert result == os.path.join("/project", "src", "Data", "Gems.lua")
