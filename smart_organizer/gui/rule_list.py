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

from PySide6.QtCore import Qt, Signal, QSize
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from gui.page_style import EmptyState, button, divider, label
from smart_organizer.core.rule_manager import ACTION_LABELS_BI, FILTER_LABELS_BI
from smart_organizer.core.rule_validator import validate_rule_data


class _RuleDelegate(QStyledItemDelegate):
    """绘制列表条目，保留原有文本供键盘搜索及屏幕阅读器使用。"""

    def sizeHint(self, option, index):
        return QSize(0, 78)

    def paint(self, painter, option, index):
        name, enabled, summary = index.data(Qt.UserRole)
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        box = option.rect.adjusted(1, 1, -1, -9)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor("#acceef" if selected else "#e5e9f2"))
        fill = "#f5f8fd" if hover else "#ffffff"
        painter.setBrush(QColor("#e8f1fd" if selected else fill))
        painter.drawRoundedRect(box, 8, 8)
        name_box = box.adjusted(12, 10, -96, -35)
        title = option.font
        title.setBold(True)
        title.setPixelSize(14)
        painter.setFont(title)
        painter.setPen(QColor("#1d4ed8" if selected else "#252a34"))
        align = Qt.AlignVCenter | Qt.AlignLeft
        painter.drawText(name_box, align, QFontMetrics(title).elidedText(name, Qt.ElideRight, name_box.width()))
        small = option.font
        small.setBold(False)
        small.setPixelSize(12)
        painter.setFont(small)
        status_box = box.adjusted(box.width() - 87, 11, -10, -36)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#dcf5ee" if enabled else "#eff1f5"))
        painter.drawRoundedRect(status_box, 5, 5)
        painter.setPen(QColor("#13785e" if enabled else "#69768b"))
        painter.drawText(status_box, Qt.AlignCenter, "启用 | On" if enabled else "停用 | Off")
        caption = box.adjusted(12, 36, -10, -8)
        painter.setPen(QColor("#62728a"))
        painter.drawText(caption, align, QFontMetrics(small).elidedText(summary, Qt.ElideRight, caption.width()))
        painter.restore()


class RuleList(QWidget):
    editRequested = Signal(dict)
    previewRequested = Signal(dict)
    rulesChanged = Signal()
    editingEnabledChanged = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rules: list[dict[str, Any]] = []
        self._path: Path | None = None
        self._editing_index: int | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        heading = QHBoxLayout()
        heading.addWidget(label("规则列表 | List"))
        heading.addStretch()
        self.count = label("0 条 | 0 rules", "subtitle")
        heading.addWidget(self.count)
        root.addLayout(heading)
        self.list_widget = QListWidget()
        self.list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        self.list_widget.setItemDelegate(_RuleDelegate(self.list_widget))
        self.list_widget.setMouseTracking(True)
        self.list_widget.itemDoubleClicked.connect(self._on_double_click)
        self.list_widget.currentRowChanged.connect(self._update_actions)
        root.addWidget(self.list_widget, 1)
        self.empty = EmptyState(
            "rules",
            "暂无规则 | No Rules",
            "在左侧编辑并保存，或打开 JSON 文件 | Edit on the left and save, or open a JSON file",
        )
        root.addWidget(self.empty, 1)
        root.addWidget(divider())

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.edit_btn = button("编辑 | Edit")
        self.toggle_btn = button("停用 | Off")
        self.delete_btn = button("删除 | Delete", "danger")
        for btn, slot in ((self.edit_btn, self._on_edit), (self.toggle_btn, self._on_toggle),
                          (self.delete_btn, self._on_delete)):
            btn.clicked.connect(slot)
            bar.addWidget(btn, 1)
        root.addLayout(bar)
        files = QHBoxLayout()
        self.open_btn = button("打开 JSON | Open JSON")
        self.open_btn.clicked.connect(self._on_open)
        self.save_btn = button("保存 JSON | Save JSON")
        self.save_btn.clicked.connect(self._on_save)
        files.addWidget(self.open_btn)
        files.addWidget(self.save_btn)
        root.addLayout(files)
        self._update_actions()

    def is_editing(self) -> bool:
        return self._editing_index is not None

    def _update_actions(self) -> None:
        count = len(self._rules)
        self.count.setText(f"{count} 条 | {count} rule(s)")
        self.list_widget.setVisible(count > 0)
        self.empty.setVisible(count == 0)
        rule = self._current_rule()
        for btn in (self.edit_btn, self.toggle_btn, self.delete_btn):
            btn.setEnabled(rule is not None)
        self.toggle_btn.setText("启用 | On" if rule and not rule.get("enabled", True) else "停用 | Off")

    # ---------------- 内部 ----------------
    def _selected_index(self) -> int | None:
        row = self.list_widget.currentRow()
        return row if 0 <= row < len(self._rules) else None

    def _summary(self, rule: dict[str, Any]) -> str:
        filters = "、".join(
            FILTER_LABELS_BI.get(f["type"], f["type"]) for f in rule.get("filters", []) if "type" in f
        ) or "全部文件 | All"
        actions = "、".join(
            ACTION_LABELS_BI.get(a["type"], a["type"]) for a in rule.get("actions", []) if "type" in a
        )
        conditions = rule.get("filters", [])
        if len(conditions) == 1 and conditions[0].get("type") == "extension":
            extensions = conditions[0].get("value")
            if isinstance(extensions, list) and extensions:
                prefix = "排除 | Exclude " if conditions[0].get("negate") else ""
                filters = prefix + "、".join(str(ext).upper() for ext in extensions)
        return f"{filters} · {actions}"

    def _refresh(self, select_row: int | None = None) -> None:
        """重建列表；默认保留当前选中行，避免点「启用/停用」后选中丢失。"""
        if select_row is None:
            select_row = self.list_widget.currentRow()
        self.list_widget.clear()
        for rule in self._rules:
            name = str(rule.get("name") or "未命名规则 | Untitled")
            enabled = rule.get("enabled", True)
            status = "启用" if enabled else "停用"
            summary = self._summary(rule)
            item = QListWidgetItem(f"[{status}]  {name}\n{summary}")
            item.setData(Qt.UserRole, (name, enabled, summary))
            item.setToolTip(item.text())
            self.list_widget.addItem(item)
        if select_row is not None and 0 <= select_row < len(self._rules):
            self.list_widget.setCurrentRow(select_row)
        self._update_actions()
        self.rulesChanged.emit()

    def _current_rule(self) -> dict[str, Any] | None:
        idx = self._selected_index()
        return self._rules[idx] if idx is not None else None

    # ---------------- 槽 ----------------
    def _on_open(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(
            self, "打开规则文件 | Open Rules File", "", "JSON (*.json)"
        )
        if not path:
            return
        self.load_from(Path(path))
        QMessageBox.information(
            self, "完成 | Done", f"已载入 {len(self._rules)} 条规则 | Loaded {len(self._rules)} rule(s)."
        )

    def _on_save(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        if self._path is None:
            path, _ = QFileDialog.getSaveFileName(
                self, "保存规则文件 | Save Rules File", "rules.json", "JSON (*.json)"
            )
            if not path:
                return
            self._path = Path(path)
        self.save_to(self._path)
        QMessageBox.information(self, "完成 | Done", f"已保存到 {self._path} | Saved to {self._path}")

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
        name = self._rules[idx].get("name") or "(未命名 | Untitled)"
        answer = QMessageBox.question(
            self, "确认删除 | Confirm Delete", f"确定删除规则「{name}」吗？\nDelete this rule?"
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
        if self._editing_index == self._selected_index():
            self.editingEnabledChanged.emit(rule["enabled"])
        self._refresh()

    # ---------------- 公共 API ----------------
    def load_from(self, path: str | Path) -> None:
        self._path = Path(path)
        data = json.loads(self._path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError("规则文件应为 JSON 数组 | Rules file must be a JSON array")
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
                self, "规则无效 | Invalid Rule", "\n".join(f"· {e}" for e in result.errors)
            )
            return False
        if (
            self._editing_index is not None
            and 0 <= self._editing_index < len(self._rules)
        ):
            self._rules[self._editing_index] = rule
        else:
            self._rules.append(rule)
        selected = self._editing_index if self.is_editing() else len(self._rules) - 1
        self._editing_index = None
        self._refresh(selected)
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
                self, "规则无效 | Invalid Rule", "\n".join(f"· {e}" for e in result.errors)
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
                self, "规则无效 | Invalid Rule", "\n".join(f"· {e}" for e in result.errors)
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
