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
        f = tmp_path / "test.csv"
        f.write_text('"{0}% increased Fire Damage","火焰伤害提高 {0}%"\n', encoding="utf-8")
        result = csv_to_dict(str(f))
        assert result["{0}% increased Fire Damage"] == "火焰伤害提高 {0}%"

    def test_handles_quotes_in_values(self, tmp_path):
        f = tmp_path / "test.csv"
        f.write_text('"He said ""hello""","他说""你好"""\n', encoding="utf-8")
        result = csv_to_dict(str(f))
        assert result == {'He said "hello"': '他说"你好"'}

    def test_handles_utf8_bom(self, tmp_path):
        f = tmp_path / "bom.csv"
        f.write_bytes(b'\xef\xbb\xbf"Hello","\xe4\xbd\xa0\xe5\xa5\xbd"\n')
        assert csv_to_dict(str(f)) == {"Hello": "你好"}


class TestLuaStr:
    def test_plain_string(self):
        assert lua_str("hello") == '"hello"'

    def test_escapes_backslash(self):
        assert lua_str("a\\b") == '"a\\\\b"'

    def test_escapes_quotes(self):
        assert lua_str('say "hi"') == '"say \\"hi\\""'

    def test_preserves_braces(self):
        assert lua_str("{0}% up") == '"{0}% up"'


class TestWriteLua:
    def test_produces_valid_lua(self, tmp_path):
        f = tmp_path / "test.lua"
        write_lua(str(f), {"Average Hit": "平均击中", "Life": "生命"}, ["test.csv"])
        c = f.read_text(encoding="utf-8")
        assert c.startswith("-- auto-generated")
        assert '["Average Hit"]' in c and "平均击中" in c
        assert c.endswith("}\n")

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
