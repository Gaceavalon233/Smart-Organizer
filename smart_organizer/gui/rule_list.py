"""规则列表：保存 / 加载 / 编辑 / 删除 / 启用禁用 rule_data。

存储格式：JSON 文件，每项就是一条 rule_data dict。
等待成员 A 的数据库模块完成后，可把 _load / _save 换成 SQLite 仓储，
界面层不需要改动。

信号：
    editRequested(dict)  用户双击某条规则
    previewRequested(dict)  用户请求预览某条规则
    rulesChanged()      列表内容发生变化（新增/更新/删除/启用/加载）
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from smart_organizer.core.rule_validator import validate_rule_data


class RuleList(QWidget):
    editRequested = Signal(dict)
    previewRequested = Signal(dict)
    rulesChanged = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rules: list[dict[str, Any]] = []
        self._path: Path | None = None
        self._editing_index: int | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._on_double_click)
        root.addWidget(self.list_widget)

        bar = QHBoxLayout()
        buttons = [
            ("打开", self._on_open),
            ("保存", self._on_save),
            ("编辑", self._on_edit),
            ("删除", self._on_delete),
            ("启用/停用", self._on_toggle),
        ]
        for text, slot in buttons:
            btn = QPushButton(text)
            btn.clicked.connect(slot)
            bar.addWidget(btn)
        root.addLayout(bar)

    # ---------------- 内部 ----------------
    def _selected_index(self) -> int | None:
        row = self.list_widget.currentRow()
        return row if 0 <= row < len(self._rules) else None

    def _summary(self, rule: dict[str, Any]) -> str:
        status = "启用" if rule.get("enabled", True) else "停用"
        filters = ", ".join(
            str(f.get("type", "?")) for f in rule.get("filters", [])
        ) or "全部文件"
        actions = ", ".join(str(a.get("type", "?")) for a in rule.get("actions", []))
        return f"{rule.get('name') or '(未命名)'}  [{status}]\n  筛选: {filters}  ->  动作: {actions}"

    def _refresh(self, select_row: int | None = None) -> None:
        """重建列表；默认保留当前选中行，避免点「启用/停用」后选中丢失。"""
        if select_row is None:
            select_row = self.list_widget.currentRow()
        self.list_widget.clear()
        for rule in self._rules:
            item = QListWidgetItem(self._summary(rule))
            self.list_widget.addItem(item)
        if select_row is not None and 0 <= select_row < len(self._rules):
            self.list_widget.setCurrentRow(select_row)
        self.rulesChanged.emit()

    def _current_rule(self) -> dict[str, Any] | None:
        idx = self._selected_index()
        return self._rules[idx] if idx is not None else None

    # ---------------- 槽 ----------------
    def _on_open(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(self, "打开规则文件", "", "JSON (*.json)")
        if not path:
            return
        self.load_from(Path(path))
        QMessageBox.information(self, "完成", f"已载入 {len(self._rules)} 条规则。")

    def _on_save(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        if self._path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "保存规则文件", "rules.json", "JSON (*.json)"
            )
            if not path:
                return
            self._path = Path(path)
        self.save_to(self._path)
        QMessageBox.information(self, "完成", f"已保存到 {self._path}")

    def _on_edit(self) -> None:
        idx = self._selected_index()
        rule = self._current_rule()
        if rule is not None:
            self._editing_index = idx
            self.editRequested.emit(rule)

    def _on_double_click(self, _item: QListWidgetItem) -> None:
        self._on_edit()

    def _on_delete(self) -> None:
        idx = self._selected_index()
        if idx is None:
            return
        name = self._rules[idx].get("name") or "(未命名)"
        answer = QMessageBox.question(
            self, "确认删除", f"确定删除规则「{name}」吗？"
        )
        if answer == QMessageBox.Yes:
            self._rules.pop(idx)
            if self._editing_index == idx:
                self._editing_index = None
            elif self._editing_index is not None and self._editing_index > idx:
                self._editing_index -= 1
            self._refresh(min(idx, len(self._rules) - 1) if self._rules else None)

    def _on_toggle(self) -> None:
        rule = self._current_rule()
        if rule is None:
            return
        rule["enabled"] = not rule.get("enabled", True)
        self._refresh()

    # ---------------- 公共 API ----------------
    def load_from(self, path: str | Path) -> None:
        self._path = Path(path)
        data = json.loads(self._path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError("规则文件应为 JSON 数组")
        self._rules = data
        self._editing_index = None
        self._refresh()

    def save_to(self, path: str | Path) -> None:
        target = Path(path)
        target.write_text(
            json.dumps(self._rules, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def upsert_rule(self, rule: dict[str, Any]) -> bool:
        """保存当前编辑的规则：正在编辑则更新原条目，否则新增一条。

        校验不通过时不写入列表，返回 False。成员 B 可直接调用。
        """
        result = validate_rule_data(rule)
        if not result.ok:
            QMessageBox.warning(
                self, "规则无效", "\n".join(f"· {e}" for e in result.errors)
            )
            return False
        if (
            self._editing_index is not None
            and 0 <= self._editing_index < len(self._rules)
        ):
            self._rules[self._editing_index] = rule
        else:
            self._rules.append(rule)
        self._editing_index = None
        self._refresh()
        return True

    def new_rule(self) -> None:
        """结束当前编辑状态，下一次 upsert_rule 将新增一条。"""
        self._editing_index = None
        self.list_widget.setCurrentRow(-1)

    def set_rules(self, rules: list[dict[str, Any]]) -> None:
        """整体替换列表内容（成员 B 从数据库恢复规则时用）。"""
        self._rules = list(rules)
        self._editing_index = None
        self._refresh()

    def add_rule(self, rule: dict[str, Any]) -> None:
        result = validate_rule_data(rule)
        if not result.ok:
            QMessageBox.warning(
                self, "规则无效", "\n".join(f"· {e}" for e in result.errors)
            )
            return
        self._rules.append(rule)
        self._refresh()

    def update_rule(self, rule: dict[str, Any]) -> None:
        idx = self._selected_index()
        if idx is None:
            self.add_rule(rule)
            return
        result = validate_rule_data(rule)
        if not result.ok:
            QMessageBox.warning(
                self, "规则无效", "\n".join(f"· {e}" for e in result.errors)
            )
            return
        self._rules[idx] = rule
        self._refresh()

    def rules(self) -> list[dict[str, Any]]:
        return list(self._rules)

    def request_preview(self) -> None:
        rule = self._current_rule()
        if rule is not None:
            self.previewRequested.emit(rule)
