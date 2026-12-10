"""core 模块自测：python -m unittest discover -s tests -v

覆盖：
- rule_data -> YAML 生成
- 生成结果能被 organize 的 Config.from_string 解析
- simulate 不写入 YAML
- 数字扩展名自动加引号
- 目标文件夹无效的规则能报错
"""

import sys
import unittest
from pathlib import Path

# 让脚本可直接运行（python tests/test_rule_manager.py）
_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "organize"))
sys.path.insert(0, str(_ROOT))

from smart_organizer.core.rule_manager import (  # noqa: E402
    execution_options,
    rule_data_to_yaml,
    split_execution_options,
    yaml_to_rule_data,
)
from smart_organizer.core.rule_validator import (  # noqa: E402
    validate_rule_data,
    validate_yaml,
)


def sample_rule() -> dict:
    return {
        "name": "整理 PDF",
        "location": ["D:/Downloads"],
        "subfolders": False,
        "targets": "files",
        "filters": [
            {"type": "extension", "value": ["pdf", "docx"]},
            {"type": "size", "value": [">500KB"]},
        ],
        "filter_mode": "all",
        "actions": [
            {
                "type": "move",
                "dest": "D:/Documents/PDF/",
                "on_conflict": "rename_new",
            }
        ],
        "tags": [],
        "simulate": True,
        "enabled": True,
    }


class RuleManagerTests(unittest.TestCase):
    def test_yaml_is_valid_for_organize(self):
        result = validate_rule_data(sample_rule())
        self.assertTrue(result.ok, msg="\n".join(result.errors))
        self.assertIsNotNone(result.config)
        self.assertEqual(len(result.config.rules), 1)

    def test_filters_and_actions_generated(self):
        yaml_text = rule_data_to_yaml(sample_rule())
        result = validate_yaml(yaml_text)
        self.assertTrue(result.ok, msg="\n".join(result.errors))
        rule = result.config.rules[0]
        self.assertEqual(len(rule.filters), 2)
        self.assertEqual(rule.actions[0].action_config.name, "move")

    def test_simulate_not_written_to_yaml(self):
        yaml_text = rule_data_to_yaml(sample_rule())
        self.assertNotIn("simulate", yaml_text)
        simulate, tags, skip_tags = split_execution_options(sample_rule())
        self.assertTrue(simulate)
        self.assertEqual(tags, set())
        self.assertEqual(skip_tags, set())

    def test_numeric_extension_is_quoted(self):
        data = sample_rule()
        data["filters"] = [{"type": "extension", "value": ["7z", "123"]}]
        result = validate_rule_data(data)
        self.assertTrue(result.ok, msg="\n".join(result.errors))

    def test_dirs_target_rejects_extension_filter(self):
        data = sample_rule()
        data["targets"] = "dirs"
        result = validate_rule_data(data)
        self.assertFalse(result.ok, "extension 不支持 dirs，应当校验失败")
        self.assertTrue(any("extension" in e for e in result.errors))

    def test_round_trip(self):
        data = sample_rule()
        yaml_text = rule_data_to_yaml(data)
        restored = yaml_to_rule_data(yaml_text)
        self.assertEqual(len(restored), 1)
        self.assertEqual(restored[0]["name"], "整理 PDF")
        self.assertEqual(restored[0]["location"], ["D:/Downloads"])
        self.assertEqual(restored[0]["actions"][0]["type"], "move")

    def test_invalid_filter_mode(self):
        data = sample_rule()
        data["filter_mode"] = "maybe"
        result = validate_rule_data(data)
        self.assertFalse(result.ok)

    def test_not_extension_round_trip(self):
        data = sample_rule()
        data["filters"] = [
            {"type": "extension", "value": ["pdf"], "negate": True}
        ]
        yaml_text = rule_data_to_yaml(data)
        self.assertIn("not extension", yaml_text)
        restored = yaml_to_rule_data(yaml_text)[0]
        self.assertEqual(restored["filters"][0]["type"], "extension")
        self.assertEqual(restored["filters"][0]["value"], ["pdf"])
        self.assertTrue(restored["filters"][0]["negate"])

    def test_all_gui_filter_types_round_trip(self):
        cases = [
            {"type": "extension", "value": ["7z", "123"]},
            {"type": "name", "value": {"contains": "报告"}},
            {"type": "size", "value": [">500MB"]},
            {"type": "lastmodified", "value": {"days": 30, "mode": "newer"}},
            {"type": "empty", "value": None},
            {"type": "duplicate", "value": {"detect_original_by": "name"}},
        ]
        for case in cases:
            with self.subTest(filter_type=case["type"]):
                data = sample_rule()
                data["filters"] = [dict(case)]
                result = validate_rule_data(data)
                self.assertTrue(result.ok, msg="\n".join(result.errors))
                restored = yaml_to_rule_data(rule_data_to_yaml(data))[0]
                self.assertEqual(restored["filters"][0]["type"], case["type"])
                self.assertFalse(restored["filters"][0]["negate"])
                # 再生成一次必须仍然合法，保证"编辑 YAML 后还能存回去"
                self.assertTrue(validate_rule_data(restored).ok)

    def test_all_gui_action_types_round_trip(self):
        cases = [
            {"type": "move", "dest": "D:/PDF/", "on_conflict": "rename_new"},
            {"type": "copy", "dest": "D:/Backup/"},
            {"type": "rename", "new_name": "{name}_归档{extension}"},
            {"type": "trash"},
            {"type": "echo", "msg": "{path}"},
        ]
        for case in cases:
            with self.subTest(action_type=case["type"]):
                data = sample_rule()
                data["actions"] = [dict(case)]
                result = validate_rule_data(data)
                self.assertTrue(result.ok, msg="\n".join(result.errors))
                restored = yaml_to_rule_data(rule_data_to_yaml(data))[0]
                self.assertEqual(restored["actions"][0]["type"], case["type"])

    def test_execution_options_are_not_in_yaml(self):
        data = sample_rule()
        data["confirm_before_run"] = True
        data["run_tags"] = ["weekly"]
        data["skip_tags"] = ["never"]
        opts = execution_options(data)
        self.assertTrue(opts.simulate)
        self.assertTrue(opts.confirm_before_run)
        self.assertEqual(opts.tags, frozenset({"weekly"}))
        self.assertEqual(opts.skip_tags, frozenset({"never"}))
        yaml_text = rule_data_to_yaml(data)
        for name in ("simulate", "confirm_before_run", "run_tags", "skip_tags"):
            self.assertNotIn(name, yaml_text)
        # 旧接口保持可用
        self.assertEqual(split_execution_options(data)[0], True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
