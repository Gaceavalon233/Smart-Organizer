"""GUI 冒烟测试：QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -v

只验证控件可构造、数据流正确，不弹窗、不执行文件操作。
"""

import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "organize"))
sys.path.insert(0, str(_ROOT))

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from smart_organizer.core.rule_manager import rule_data_to_yaml  # noqa: E402
from smart_organizer.core.rule_validator import validate_yaml  # noqa: E402
from smart_organizer.gui.rule_editor import RuleEditor  # noqa: E402
from smart_organizer.gui.rule_list import RuleList  # noqa: E402
from smart_organizer.gui.rule_panel import RulePanel  # noqa: E402

app = QApplication.instance() or QApplication([])

# 无头环境下屏蔽弹窗，否则测试会卡住
QMessageBox.warning = staticmethod(lambda *a, **k: None)
QMessageBox.information = staticmethod(lambda *a, **k: None)
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)


class GuiSmokeTests(unittest.TestCase):
    def test_editor_builds_and_generates_valid_yaml(self):
        editor = RuleEditor()
        editor.name_edit.setText("整理 PDF")
        editor.location_edit.setText("D:/Downloads")
        # 默认第一行 extension、一行动作 move，填入必要参数
        editor._filter_rows[0].value_edit.setText("pdf,docx")
        editor._action_rows[0].dest_edit.setText("D:/Documents/PDF/")

        data = editor.get_rule_data()
        self.assertEqual(data["name"], "整理 PDF")
        self.assertEqual(data["filters"][0]["type"], "extension")
        self.assertEqual(data["actions"][0]["type"], "move")

        self.assertTrue(editor.on_check_clicked(), editor.status_label.text())

    def test_editor_round_trip(self):
        editor = RuleEditor()
        data = {
            "name": "归档图片",
            "location": ["D:/Photos"],
            "subfolders": True,
            "targets": "files",
            "filters": [{"type": "extension", "value": ["jpg", "png"]}],
            "filter_mode": "any",
            "actions": [{"type": "copy", "dest": "D:/Backup/"}],
            "enabled": True,
            "simulate": True,
        }
        editor.set_rule_data(data)
        restored = editor.get_rule_data()
        self.assertEqual(restored["name"], "归档图片")
        self.assertEqual(restored["filter_mode"], "any")
        self.assertEqual(restored["actions"][0]["type"], "copy")
        self.assertTrue(editor.on_check_clicked())

    def test_rule_list_save_load(self):
        import tempfile

        rule_list = RuleList()
        rule = {
            "name": "整理 PDF",
            "location": ["D:/Downloads"],
            "filters": [{"type": "extension", "value": ["pdf"]}],
            "actions": [{"type": "move", "dest": "D:/PDF/"}],
            "enabled": True,
            "simulate": True,
            "targets": "files",
            "subfolders": False,
            "filter_mode": "all",
        }
        rule_list.add_rule(rule)
        self.assertEqual(len(rule_list.rules()), 1)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rules.json"
            rule_list.save_to(path)
            other = RuleList()
            other.load_from(path)
            self.assertEqual(other.rules()[0]["name"], "整理 PDF")

    def test_invalid_rule_rejected_by_list(self):
        rule_list = RuleList()
        bad = {
            "name": "非法",
            "location": ["D:/Downloads"],
            "targets": "dirs",
            "filters": [{"type": "extension", "value": ["pdf"]}],
            "actions": [{"type": "move", "dest": "D:/PDF/"}],
        }
        rule_list.add_rule(bad)
        self.assertEqual(len(rule_list.rules()), 0)

    def test_editor_exposes_confirm_before_run(self):
        editor = RuleEditor()
        self.assertTrue(editor.get_rule_data()["confirm_before_run"])
        editor.confirm_check.setChecked(False)
        self.assertFalse(editor.get_rule_data()["confirm_before_run"])

    def test_panel_wires_editor_to_list_and_export(self):
        import tempfile

        panel = RulePanel()
        panel.editor.name_edit.setText("整理 PDF")
        panel.editor.location_edit.setText("D:/Downloads")
        panel.editor._filter_rows[0].value_edit.setText("pdf")
        panel.editor._action_rows[0].dest_edit.setText("D:/PDF/")

        self.assertTrue(panel.save_current_rule())
        self.assertEqual(len(panel.rules()), 1)
        self.assertEqual(panel.rules()[0]["name"], "整理 PDF")

        yaml_text = panel.export_yaml()
        result = validate_yaml(yaml_text)
        self.assertTrue(result.ok, msg="\n".join(result.errors))
        self.assertEqual(len(result.config.rules), 1)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rules.yaml"
            self.assertEqual(panel.export_yaml(path), yaml_text)
            self.assertTrue(path.read_text(encoding="utf-8").startswith("rules:"))

    def test_panel_edit_updates_selected_and_new_rule_appends(self):
        panel = RulePanel()
        for name in ("第一条", "第二条"):
            panel.editor.name_edit.setText(name)
            panel.editor.location_edit.setText("D:/Downloads")
            panel.editor._filter_rows[0].value_edit.setText("pdf")
            panel.editor._action_rows[0].dest_edit.setText("D:/PDF/")
            self.assertTrue(panel.save_current_rule())
        self.assertEqual([r["name"] for r in panel.rules()], ["第一条", "第二条"])

        panel.rule_list.list_widget.setCurrentRow(0)
        panel.rule_list._on_edit()  # 选中第一条进入编辑态
        panel.editor.name_edit.setText("第一条-已修改")
        self.assertTrue(panel.save_current_rule())
        self.assertEqual(
            [r["name"] for r in panel.rules()], ["第一条-已修改", "第二条"]
        )

        panel.new_rule()
        panel.editor.name_edit.setText("第三条")
        panel.editor.location_edit.setText("D:/Downloads")
        panel.editor._filter_rows[0].value_edit.setText("pdf")
        panel.editor._action_rows[0].dest_edit.setText("D:/PDF/")
        self.assertTrue(panel.save_current_rule())
        self.assertEqual(len(panel.rules()), 3)

    def test_panel_export_rejects_empty_list(self):
        panel = RulePanel()
        with self.assertRaises(ValueError):
            panel.export_yaml()

    def test_toggle_keeps_selection_and_updates_status(self):
        panel = RulePanel()
        self.assertIsNone(panel.rule_list._current_rule())
        panel.rule_list._on_toggle()  # 未选中时不应报错，也不应改变任何规则

        panel.editor.location_edit.setText("D:/Downloads")
        panel.editor._filter_rows[0].value_edit.setText("pdf")
        panel.editor._action_rows[0].dest_edit.setText("D:/PDF/")
        self.assertTrue(panel.save_current_rule())
        self.assertEqual(panel.rule_list.list_widget.count(), 1)

        panel.rule_list.list_widget.setCurrentRow(0)
        panel.rule_list._on_toggle()
        self.assertFalse(panel.rules()[0]["enabled"])
        self.assertIn("[停用]", panel.rule_list.list_widget.item(0).text())
        self.assertEqual(panel.rule_list.list_widget.currentRow(), 0)

        panel.rule_list._on_toggle()
        self.assertTrue(panel.rules()[0]["enabled"])
        self.assertIn("[启用]", panel.rule_list.list_widget.item(0).text())
        self.assertEqual(panel.rule_list.list_widget.currentRow(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
