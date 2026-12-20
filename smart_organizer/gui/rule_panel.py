"""规则面板：把编辑器与列表装配成可直接嵌入主窗口的控件。

成员 B 集成时只需：

    from smart_organizer import RulePanel
    panel = RulePanel()
    layout.addWidget(panel)

面板已经接好"编辑 -> 校验 -> 保存到列表"的数据流，并提供
:meth:`rules` / :meth:`export_yaml` 供执行端（成员 A）取用。

AI 推荐：主窗口在扫描完成后调 :meth:`set_scan_context`，把文件列表和目录
带过来；用户点「AI 推荐」时在后台线程跑 ``core.ai_advisor.suggest_rules``，
弹窗展示候选规则，点「采用并编辑」自动填充编辑器（动作留给用户补）。
"""

from __future__ import annotations

import traceback
from pathlib import Path
from typing import Any

import yaml
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QFileDialog,
    QMessageBox,
    QWidget,
)

from smart_organizer.core.rule_manager import rule_to_dict
from smart_organizer.core.rule_validator import validate_rule_data

from gui.page_style import Card, button, divider, label, page_layout
from .ai_settings_dialog import AISettingsDialog
from .ai_suggest_dialog import SuggestDialog
from .rule_editor import RuleEditor
from .rule_list import RuleList


class _SuggestWorker(QThread):
    """在后台线程跑 AI 推荐，避免大模型慢时卡死界面。"""

    succeeded = Signal(list)
    failed = Signal(str)

    def __init__(self, files: list, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._files = files

    def run(self) -> None:
        try:
            from core.ai_advisor import suggest_rules

            self.succeeded.emit(suggest_rules(self._files))
        except Exception as exc:  # noqa: BLE001 - 推荐失败不阻断界面
            self.failed.emit(f"{exc}\n{traceback.format_exc(limit=3)}")


class RulePanel(QWidget):
    """可直接嵌入主窗口的规则管理面板。"""

    ruleDataChanged = Signal(dict)
    rulesChanged = Signal()
    #: 用户点「去预览」时发出，主窗口负责切到预览页
    nextRequested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self.editor = RuleEditor()
        self.rule_list = RuleList()

        #: 最近一次扫描的文件列表 / 目录（AI 推荐的数据源）
        self._scanned_files: list = []
        self._scan_folder: str = ""
        self._worker: _SuggestWorker | None = None

        # 一条龙的数据流：列表选中 -> 编辑器；编辑器变化 / 列表变化 -> 对外信号
        self.rule_list.editRequested.connect(self.editor.set_rule_data)
        self.rule_list.editingEnabledChanged.connect(self.editor.enabled_check.setChecked)
        self.editor.ruleDataChanged.connect(self.ruleDataChanged)
        self.rule_list.rulesChanged.connect(self.rulesChanged)

        root = page_layout(self)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("规则管理 | Rules", "title"))
        top.addStretch()
        self.ai_suggest_btn = button("✨ AI 推荐 | AI Suggest")
        self.ai_suggest_btn.setToolTip(
            "根据最近扫描的文件推荐整理规则 | Suggest rules from your last scan"
        )
        self.ai_suggest_btn.clicked.connect(self._on_ai_suggest)
        top.addWidget(self.ai_suggest_btn)
        self.ai_settings_btn = button("⚙", "secondary")
        self.ai_settings_btn.setFixedWidth(38)
        self.ai_settings_btn.setToolTip("AI 设置 | AI Settings")
        self.ai_settings_btn.clicked.connect(self._on_ai_settings)
        top.addWidget(self.ai_settings_btn)
        top.addWidget(self.rule_list.open_btn)
        top.addWidget(self.rule_list.save_btn)
        self.export_btn = button("导出 YAML | Export YAML")
        self.export_btn.clicked.connect(self._on_export)
        top.addWidget(self.export_btn)
        root.addLayout(top)

        left = Card()
        left.body.addWidget(self.editor, 1)
        left.body.addWidget(divider())
        footer = QHBoxLayout()
        self.new_rule_btn = button("新建规则 | New Rule")
        self.new_rule_btn.clicked.connect(self.new_rule)
        footer.addWidget(self.new_rule_btn)
        footer.addStretch()
        footer.addWidget(self.editor.check_btn)
        self.save_current_btn = button("保存到列表 | Save", "primary")
        self.save_current_btn.clicked.connect(self.save_current_rule)
        footer.addWidget(self.save_current_btn)
        self.next_btn = button("去预览 → | Preview")
        self.next_btn.clicked.connect(lambda: self.nextRequested.emit())
        self.next_btn.setVisible(False)
        footer.addWidget(self.next_btn)
        left.body.addLayout(footer)

        right = Card()
        right.body.addWidget(self.rule_list)
        columns = QHBoxLayout()
        columns.setSpacing(14)
        columns.addWidget(left, 2)
        columns.addWidget(right, 1)
        root.addLayout(columns, 1)
        self.rule_list.editRequested.connect(self._show_editing)
        self.rulesChanged.connect(self._update_save_button)
        self._update_save_button()

    def _show_editing(self, _rule: dict) -> None:
        self.editor.show_form()
        self._update_save_button()

    def _update_save_button(self) -> None:
        editing = self.rule_list.is_editing()
        self.save_current_btn.setText("更新规则 | Update" if editing else "保存到列表 | Save")
        has_rules = self.rule_list.list_widget.count() > 0
        self.export_btn.setEnabled(has_rules)
        self.next_btn.setVisible(has_rules)

    # ---------------- 给成员 A / B 的公开接口 ----------------
    def set_scan_context(self, files: list, folder: str) -> None:
        """记录最近扫描的文件列表与目录（主窗口在扫描完成后调用）。

        扫描页发过来的是带 ``.path`` 属性的文件信息对象，统一转成 ``Path``
        再存，后面 ``suggest_rules`` / 命中实算都要真实路径。
        """
        self._scanned_files = [
            Path(f.path) if hasattr(f, "path") else Path(str(f))
            for f in (files or [])
        ]
        self._scan_folder = str(folder or "")
        self.ai_suggest_btn.setToolTip(
            f"根据最近扫描的 {len(self._scanned_files)} 个文件推荐规则"
            " | Suggest rules from your last scan"
        )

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
            self.editor.show_status(
                "已保存到列表，点「保存 JSON」可写入文件 | Saved. Click Save JSON to write a file."
            )
        return ok

    def prefill_location(self, folder: str, overwrite: bool = False) -> None:
        """把扫描页选中的目录填进「扫描目录」，省去用户再选一次。

        默认只在扫描目录为空时填，避免覆盖用户已编辑的路径。
        """
        current = self.editor.location_edit.text().strip()
        if current and not overwrite:
            return
        self.editor.location_edit.setText(Path(folder).as_posix())

    def new_rule(self) -> None:
        """清空编辑状态，准备新建一条规则。"""
        self.rule_list.new_rule()
        self._update_save_button()
        self.editor.show_form()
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
            raise ValueError("规则列表为空，没有可导出的规则 | No rules to export")

        payload = []
        for index, rule in enumerate(rules, start=1):
            result = validate_rule_data(rule)
            if not result.ok:
                raise ValueError(
                    f"第 {index} 条规则无效 | Rule {index} invalid: {'；'.join(result.errors)}"
                )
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
    def _on_ai_settings(self) -> None:
        AISettingsDialog(self).exec()

    def _on_ai_suggest(self) -> None:
        if not self._scanned_files:
            QMessageBox.information(
                self,
                "还没有扫描数据 | No Scan Data",
                "请先在「文件扫描 | Scan」页完成一次扫描，再来点 AI 推荐。\n"
                "AI 推荐会根据扫描到的文件名给出整理建议。",
            )
            return
        if self._worker is not None and self._worker.isRunning():
            return

        self.ai_suggest_btn.setEnabled(False)
        self.ai_suggest_btn.setText("分析中… | Analyzing…")
        self._worker = _SuggestWorker(self._scanned_files, self)
        self._worker.succeeded.connect(self._on_suggest_done)
        self._worker.failed.connect(self._on_suggest_failed)
        self._worker.finished.connect(self._on_suggest_finished)
        self._worker.start()

    def _on_suggest_finished(self) -> None:
        self.ai_suggest_btn.setEnabled(True)
        self.ai_suggest_btn.setText("✨ AI 推荐 | AI Suggest")

    def _on_suggest_failed(self, message: str) -> None:
        QMessageBox.warning(self, "AI 推荐失败 | AI Suggestion Failed", message)

    def _on_suggest_done(self, suggestions: list) -> None:
        for suggestion in suggestions:
            self._resolve_matched_files(suggestion)
        dialog = SuggestDialog(suggestions, self)
        dialog.suggestionAccepted.connect(self._apply_suggestion)
        dialog.exec()

    def _resolve_matched_files(self, suggestion: dict[str, Any]) -> None:
        """大模型只返回筛选条件、不返回命中文件，这里在本地扫描结果里实算一遍，
        让弹窗能显示「命中 N 个文件」，也让采用时心里有数。"""
        if suggestion.get("matched_files") or not suggestion.get("filter_config"):
            return
        cfg = suggestion["filter_config"]
        exts = cfg.get("extension") or []
        exts = [str(e).lower().lstrip(".") for e in exts]
        name_cfg = cfg.get("name") or {}
        contains = name_cfg.get("contains")
        if isinstance(contains, str):
            keywords = [contains]
        elif isinstance(contains, list):
            keywords = [str(k) for k in contains]
        else:
            keywords = []
        matched: list[Path] = []
        for f in self._scanned_files:
            p = Path(str(f))
            if exts and p.suffix.lower().lstrip(".") not in exts:
                continue
            if keywords and not any(k in p.name for k in keywords):
                continue
            matched.append(p)
        suggestion["matched_files"] = matched
        suggestion["matched_count"] = len(matched)

    def _apply_suggestion(self, suggestion: dict[str, Any]) -> None:
        """把推荐结果填进编辑器：名称 / 筛选 / 扫描目录自动填，动作留给用户补。"""
        filters: list[dict[str, Any]] = []
        for key, value in (suggestion.get("filter_config") or {}).items():
            if key == "extension" and isinstance(value, list):
                filters.append(
                    {"type": "extension", "value": [str(v).lstrip(".") for v in value]}
                )
            elif key == "name" and isinstance(value, dict):
                contains = value.get("contains")
                if isinstance(contains, list):
                    contains = ",".join(str(c) for c in contains)
                filters.append({"type": "name", "value": {"contains": str(contains or "")}})
            elif key == "size":
                filters.append({"type": "size", "value": value})

        location = self._scan_folder or self.editor.location_edit.text().strip()
        self.editor.show_form()
        self.editor.set_rule_data(
            {
                "name": str(suggestion.get("name", "")),
                "location": [location] if location else [],
                "subfolders": True,
                "targets": "files",
                "filters": filters,
                "filter_mode": "all",
                "actions": [],
                "enabled": True,
                "confirm_before_run": True,
            }
        )
        self.editor.show_status(
            "已填好名称与筛选条件，请在下方补一个执行动作 | "
            "Name and filters filled. Add an action below.",
        )

    def _on_export(self) -> None:
        try:
            self.export_yaml()  # 先校验，避免用户选完文件才报错
        except ValueError as exc:
            QMessageBox.warning(self, "无法导出 | Cannot Export", str(exc))
            return

        path, _ = QFileDialog.getSaveFileName(
            self, "导出引擎 YAML | Export YAML", "rules.yaml", "YAML (*.yaml *.yml)"
        )
        if not path:
            return
        try:
            self.export_yaml(path)
        except OSError as exc:
            QMessageBox.warning(self, "导出失败 | Export Failed", str(exc))
            return
        QMessageBox.information(
            self,
            "完成 | Done",
            f"已导出 {len(self.rules())} 条规则到 {path} | Exported {len(self.rules())} rule(s) to {path}",
        )
