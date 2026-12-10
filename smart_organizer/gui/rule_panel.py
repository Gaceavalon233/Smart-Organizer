"""规则面板：把编辑器与列表装配成可直接嵌入主窗口的控件。

成员 B 集成时只需：

    from smart_organizer import RulePanel
    panel = RulePanel()
    layout.addWidget(panel)

面板已经接好"编辑 -> 校验 -> 保存到列表"的数据流，并提供
:meth:`rules` / :meth:`export_yaml` 供执行端（成员 A）取用。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QFileDialog,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from smart_organizer.core.rule_manager import rule_to_dict
from smart_organizer.core.rule_validator import validate_rule_data

from .rule_editor import RuleEditor
from .rule_list import RuleList


class RulePanel(QWidget):
    """可直接嵌入主窗口的规则管理面板。"""

    ruleDataChanged = Signal(dict)
    rulesChanged = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.editor = RuleEditor()
        self.rule_list = RuleList()

        # 一条龙的数据流：列表选中 -> 编辑器；编辑器变化 / 列表变化 -> 对外信号
        self.rule_list.editRequested.connect(self.editor.set_rule_data)
        self.editor.ruleDataChanged.connect(self.ruleDataChanged)
        self.rule_list.rulesChanged.connect(self.rulesChanged)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(self.editor, stretch=1)

        button_row = QHBoxLayout()
        self.save_current_btn = QPushButton("保存当前规则到列表")
        self.save_current_btn.clicked.connect(self.save_current_rule)
        self.new_rule_btn = QPushButton("新建规则")
        self.new_rule_btn.clicked.connect(self.new_rule)
        self.export_btn = QPushButton("导出 YAML 给引擎")
        self.export_btn.clicked.connect(self._on_export)
        button_row.addWidget(self.save_current_btn)
        button_row.addWidget(self.new_rule_btn)
        button_row.addWidget(self.export_btn)
        left_layout.addLayout(button_row)

        root = QHBoxLayout(self)
        root.addWidget(left, stretch=3)
        root.addWidget(self.rule_list, stretch=2)

    # ---------------- 给成员 A / B 的公开接口 ----------------
    def current_rule_data(self) -> dict[str, Any]:
        """左侧当前正在编辑的 rule_data（含执行参数，不含 YAML）。"""
        return self.editor.get_rule_data()

    def rules(self) -> list[dict[str, Any]]:
        """右侧已保存的全部 rule_data。"""
        return self.rule_list.rules()

    def save_current_rule(self) -> bool:
        """把左侧规则写入右侧列表；校验失败时返回 False。"""
        ok = self.rule_list.upsert_rule(self.current_rule_data())
        if ok:
            self.editor.status_label.setText(
                "已保存到规则列表；可继续用右侧「保存」写入 JSON 文件。"
            )
        return ok

    def new_rule(self) -> None:
        """清空编辑状态，准备新建一条规则。"""
        self.rule_list.new_rule()
        self.editor.set_rule_data(
            {
                "name": "",
                "location": [],
                "subfolders": False,
                "targets": "files",
                "filters": [{"type": "extension", "value": ["pdf"]}],
                "filter_mode": "all",
                "actions": [{"type": "echo", "msg": "{path}"}],
                "enabled": True,
                "confirm_before_run": True,
            }
        )

    def load_json(self, path: str | Path) -> None:
        """载入规则列表 JSON。"""
        self.rule_list.load_from(path)

    def save_json(self, path: str | Path) -> None:
        """把规则列表写入 JSON 文件。"""
        self.rule_list.save_to(path)

    def export_yaml(self, path: str | Path | None = None) -> str:
        """把所有规则导出成 organize 可直接执行/校验的 YAML 文本。

        :param path: 传入则同时写入该文件（UTF-8）
        :raises ValueError: 列表为空或存在无效规则
        """
        rules = self.rules()
        if not rules:
            raise ValueError("规则列表为空，没有可导出的规则")

        payload = []
        for index, rule in enumerate(rules, start=1):
            result = validate_rule_data(rule)
            if not result.ok:
                raise ValueError(f"第 {index} 条规则无效：{'；'.join(result.errors)}")
            payload.append(rule_to_dict(rule))

        text = yaml.safe_dump(
            {"rules": payload},
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        )
        if path is not None:
            Path(path).write_text(text, encoding="utf-8")
        return text

    # ---------------- 内部槽 ----------------
    def _on_export(self) -> None:
        try:
            self.export_yaml()  # 先校验，避免用户选完文件才报错
        except ValueError as exc:
            QMessageBox.warning(self, "无法导出", str(exc))
            return

        path, _ = QFileDialog.getSaveFileName(
            self, "导出引擎 YAML", "rules.yaml", "YAML (*.yaml *.yml)"
        )
        if not path:
            return
        try:
            self.export_yaml(path)
        except OSError as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
            return
        QMessageBox.information(
            self, "完成", f"已导出 {len(self.rules())} 条规则到 {path}"
        )
