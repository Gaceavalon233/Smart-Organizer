"""规则编辑器：四组选项 -> rule_data。

信号：
    ruleDataChanged(dict)  用户编辑后发出，携带最新 rule_data

对外方法：
    get_rule_data() -> dict
    set_rule_data(data) -> None
    get_yaml() -> str
    set_yaml(text) -> None

编辑器与主窗口共用页面样式，由规则模块负责转换和校验。
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QScrollArea,
    QStackedWidget,
    QSizePolicy,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from gui.page_style import button, divider, label
from smart_organizer.core.rule_manager import (
    ACTION_LABELS_BI,
    CONFLICT_MODES,
    FILTER_LABELS_BI,
    FILTER_MODES,
    rule_data_to_yaml,
)
from smart_organizer.core.rule_validator import validate_rule_data, validate_yaml


_CONFLICT_NAMES = {
    "rename_new": "新文件改名 | Rename new",
    "skip": "跳过 | Skip",
    "overwrite": "覆盖 | Overwrite",
    "trash": "旧文件移回收站 | Trash old",
    "rename_existing": "旧文件改名 | Rename old",
}
_MATCH_NAMES = {"all": "满足全部 | All", "any": "满足任一 | Any", "none": "均不满足 | None"}


def _remove_button(name: str):
    widget = button("×", "remove")
    widget.setFixedWidth(26)
    widget.setToolTip(name)
    widget.setAccessibleName(name)
    return widget


class _FilterRow(QWidget):
    """一行筛选项：类型下拉 + 参数输入 + 取反 + 删除。"""

    changed = Signal()
    removed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.type_combo = QComboBox()
        self.type_combo.setFixedWidth(172)
        self.type_combo.addItems(list(FILTER_LABELS_BI.values()))
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)

        self.value_edit = QLineEdit()
        self.value_edit.setPlaceholderText("参数，如 pdf,docx 或 >500MB | e.g. pdf,docx")
        self.value_edit.textChanged.connect(self._notify)

        self.negate_check = QCheckBox("排除 | Exclude")
        self.negate_check.stateChanged.connect(self._notify)

        remove_btn = _remove_button("移除条件 | Remove filter")
        remove_btn.clicked.connect(lambda: self.removed.emit(self))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.type_combo)
        layout.addWidget(self.value_edit, stretch=1)
        layout.addWidget(self.negate_check)
        layout.addWidget(remove_btn)
        self._on_type_changed()

    def _notify(self, *_args: Any) -> None:
        """吸收 Qt 控件传来的参数，统一发出无参 changed 信号。"""
        self.changed.emit()

    def _on_type_changed(self) -> None:
        ftype = self.current_type()
        hints = {
            "extension": "扩展名，逗号分隔：pdf,docx,7z | Extensions, comma separated",
            "name": "文件名关键词，如：报告 | Keyword in file name",
            "size": "大小条件，如 >500MB 或 >=20k,<1TB | Size, e.g. >500MB",
            "lastmodified": "最近 N 天，如 30 | Modified within N days",
            "empty": "无需参数 | No parameters",
            "duplicate": "原文件判定：first_seen / name / created / lastmodified（可加 - 反转）",
        }
        self.value_edit.setToolTip(hints.get(ftype, "参数 | Parameter"))
        self.value_edit.setPlaceholderText({
            "extension": "例如 pdf,docx | e.g. pdf,docx",
            "size": "例如 >500MB | e.g. >500MB",
            "name": "输入关键词 | Keyword",
            "lastmodified": "最近几天，例如 30 | Days, e.g. 30",
            "duplicate": "例如 name | e.g. name",
        }.get(ftype, "无需参数 | No parameters"))
        self.value_edit.setEnabled(ftype != "empty")
        self.changed.emit()

    def current_type(self) -> str:
        label = self.type_combo.currentText()
        for key, text in FILTER_LABELS_BI.items():
            if text == label:
                return key
        return "extension"

    def to_data(self) -> dict[str, Any]:
        ftype = self.current_type()
        raw = self.value_edit.text().strip()
        value: Any = None

        if ftype == "extension":
            value = [v.strip().lstrip(".") for v in raw.split(",") if v.strip()]
        elif ftype == "size":
            value = [v.strip() for v in raw.split(",") if v.strip()]
        elif ftype == "name":
            value = {"contains": raw} if raw else None
        elif ftype == "lastmodified":
            value = {"days": int(raw) if raw.isdigit() else 30, "mode": "newer"}
        elif ftype == "duplicate":
            value = {"detect_original_by": raw or "name"}

        return {"type": ftype, "value": value, "negate": self.negate_check.isChecked()}

    def from_data(self, data: dict[str, Any]) -> None:
        ftype = str(data.get("type", "extension"))
        if ftype.startswith("not "):
            ftype = ftype[4:]
            negate = True
        else:
            negate = bool(data.get("negate", False))

        label = FILTER_LABELS_BI.get(ftype)
        if label and self.type_combo.findText(label) >= 0:
            self.type_combo.setCurrentText(label)

        value = data.get("value")
        if ftype == "extension" and isinstance(value, list):
            raw = ",".join(str(v) for v in value)
        elif ftype == "size" and isinstance(value, list):
            raw = ",".join(str(v) for v in value)
        elif ftype == "name" and isinstance(value, dict):
            raw = str(value.get("contains", ""))
        elif ftype == "lastmodified" and isinstance(value, dict):
            raw = str(value.get("days", ""))
        elif ftype == "duplicate" and isinstance(value, dict):
            raw = str(value.get("detect_original_by", ""))
        else:
            raw = str(value) if value is not None else ""
        self.value_edit.setText(raw)
        self.negate_check.setChecked(negate)


class _ActionRow(QWidget):
    """一行动作：类型下拉 + 目标路径 + 重名策略。"""

    changed = Signal()
    removed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.type_combo = QComboBox()
        for key, name in ACTION_LABELS_BI.items():
            self.type_combo.addItem(name, key)
        self.type_combo.setFixedWidth(188)
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)

        self.dest_edit = QLineEdit()
        self.dest_edit.setPlaceholderText("目标文件夹 | Destination")
        self.dest_edit.textChanged.connect(self._notify)
        self.dest_edit.textChanged.connect(self._path_tip)

        self.conflict_combo = QComboBox()
        for mode in CONFLICT_MODES:
            self.conflict_combo.addItem(_CONFLICT_NAMES[mode], mode)
        self.conflict_combo.setToolTip("遇到同名文件时的处理方式 | What to do on name conflict")
        self.conflict_combo.setFixedWidth(218)
        self.conflict_combo.currentIndexChanged.connect(self._notify)

        remove_btn = _remove_button("移除动作 | Remove action")
        remove_btn.clicked.connect(lambda: self.removed.emit(self))

        self.conflict_label = label("遇到重名时 | On conflict", "field")
        self.conflict_label.hide()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(8)
        self.grid.setColumnStretch(1, 1)
        self.grid.addWidget(self.type_combo, 0, 0)
        self.grid.addWidget(self.dest_edit, 0, 1)
        self.grid.addWidget(self.conflict_combo, 0, 2)
        self.grid.addWidget(remove_btn, 0, 3)
        self.grid.addWidget(self.conflict_label, 1, 0)
        self._compact = False
        self._on_type_changed()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        compact = event.size().width() < 480
        if compact != self._compact:
            self._compact = compact
            self.grid.removeWidget(self.conflict_combo)
            if compact:
                self.grid.addWidget(self.conflict_combo, 1, 1, 1, 3)
            else:
                self.grid.addWidget(self.conflict_combo, 0, 2)
            self.conflict_label.setVisible(compact and not self.conflict_combo.isHidden())

    def _notify(self, *_args: Any) -> None:
        """吸收 Qt 控件传来的参数，统一发出无参 changed 信号。"""
        self.changed.emit()

    def _path_tip(self, text: str) -> None:
        self.dest_edit.setToolTip(text or self.dest_edit.placeholderText())

    def _on_type_changed(self) -> None:
        atype = self.current_type()
        needs_dest = atype in {"move", "copy", "rename"}
        self.dest_edit.setEnabled(needs_dest or atype == "echo")
        self.conflict_combo.setVisible(needs_dest)
        self.conflict_label.setVisible(self._compact and needs_dest)
        hints = {
            "move": "目标文件夹，结尾加 / 表示移动进去 | Destination folder (end with /)",
            "copy": "目标文件夹，结尾加 / 表示复制进去 | Destination folder (end with /)",
            "rename": "新名称模板，如 {name}_归档{extension} | New name template",
            "trash": "无需参数 | No parameters",
            "echo": "打印的提示文字 | Message to print",
        }
        self.dest_edit.setToolTip(hints.get(atype, ""))
        self.dest_edit.setPlaceholderText(
            "目标文件夹，如 D:/PDF/ | Destination" if atype in {"move", "copy"} else hints.get(atype, "")
        )
        self.changed.emit()

    def current_type(self) -> str:
        return self.type_combo.currentData()

    def to_data(self) -> dict[str, Any]:
        atype = self.current_type()
        raw = self.dest_edit.text().strip()
        data: dict[str, Any] = {"type": atype}

        if atype in {"move", "copy"}:
            data["dest"] = raw
        elif atype == "rename":
            data["new_name"] = raw
        elif atype == "echo":
            data["msg"] = raw

        if atype in {"move", "copy", "rename"}:
            data["on_conflict"] = self.conflict_combo.currentData()
        return data

    def from_data(self, data: dict[str, Any]) -> None:
        atype = str(data.get("type", "move"))
        index = self.type_combo.findData(atype)
        if index >= 0:
            self.type_combo.setCurrentIndex(index)

        raw = ""
        if atype in {"move", "copy"}:
            raw = str(data.get("dest", ""))
        elif atype == "rename":
            raw = str(data.get("new_name", ""))
        elif atype == "echo":
            raw = str(data.get("msg", ""))
        self.dest_edit.setText(raw)

        conflict = data.get("on_conflict")
        if conflict in CONFLICT_MODES:
            self.conflict_combo.setCurrentIndex(self.conflict_combo.findData(conflict))


class RuleEditor(QWidget):
    ruleDataChanged = Signal(dict)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._filter_rows: list[_FilterRow] = []
        self._action_rows: list[_ActionRow] = []
        self._updating = False
        self._build_ui()
        self._emit_changed()

    # ---------------- UI 构建 ----------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        heading = QHBoxLayout()
        heading.addWidget(label("规则编辑 | Editor"))
        heading.addStretch()
        self.yaml_btn = button("查看 YAML | View YAML", "link")
        self.yaml_btn.setCheckable(True)
        self.yaml_btn.toggled.connect(self._toggle_yaml)
        heading.addWidget(self.yaml_btn)
        root.addLayout(heading)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setStyleSheet("QScrollArea > QWidget > QWidget { background: white; }")
        self.stack.addWidget(self.scroll)
        form = QWidget()
        body = QVBoxLayout(form)
        body.setContentsMargins(0, 2, 3, 2)
        body.setSpacing(12)
        self.scroll.setWidget(form)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("例如，整理课程文档 | e.g. Course Docs")
        self.name_edit.textChanged.connect(self._notify_changed)
        self.location_edit = QLineEdit()
        self.location_edit.setPlaceholderText("选择要整理的文件夹 | Folder to organize")
        self.location_edit.textChanged.connect(self._notify_changed)
        browse_btn = button("浏览 | Browse")
        browse_btn.clicked.connect(self._browse_folder)
        self.subfolders_check = QCheckBox("包含子文件夹 | Include Subfolders")
        self.subfolders_check.stateChanged.connect(self._notify_changed)
        self.targets_combo = QComboBox()
        self.targets_combo.addItem("文件 | Files", "files")
        self.targets_combo.addItem("文件夹 | Folders", "dirs")
        self.targets_combo.currentIndexChanged.connect(self._notify_changed)
        for text, field, extra in (("规则名称 | Rule Name", self.name_edit, None),
                                   ("扫描目录 | Folder", self.location_edit, browse_btn),
                                   ("处理对象 | Target", self.targets_combo, self.subfolders_check)):
            row = QHBoxLayout()
            row.setSpacing(12)
            row.addWidget(label(text, "field"))
            row.addWidget(field)
            if extra:
                row.addWidget(extra)
            if field is self.targets_combo:
                row.addStretch()
            body.addLayout(row)

        body.addWidget(divider())
        filters = QHBoxLayout()
        filters.addWidget(label("筛选条件 | Filters"))
        self.mode_combo = QComboBox()
        for mode in FILTER_MODES:
            self.mode_combo.addItem(_MATCH_NAMES[mode], mode)
        self.mode_combo.setToolTip("多个筛选条件之间的匹配方式 | How filters combine")
        self.mode_combo.currentIndexChanged.connect(self._notify_changed)
        filters.addSpacing(6)
        filters.addWidget(self.mode_combo)
        filters.addStretch()
        add_filter_btn = button("＋ 添加条件 | Add Filter", "link")
        add_filter_btn.clicked.connect(lambda: self._add_filter())
        filters.addWidget(add_filter_btn)
        body.addLayout(filters)
        self._filters_container = QVBoxLayout()
        self._filters_container.setSpacing(8)
        body.addLayout(self._filters_container)

        body.addWidget(divider())
        actions = QHBoxLayout()
        actions.addWidget(label("执行动作 | Actions"))
        actions.addStretch()
        add_action_btn = button("＋ 添加动作 | Add Action", "link")
        add_action_btn.clicked.connect(lambda: self._add_action())
        actions.addWidget(add_action_btn)
        body.addLayout(actions)
        self._actions_container = QVBoxLayout()
        self._actions_container.setSpacing(8)
        body.addLayout(self._actions_container)

        body.addWidget(divider())
        options = QHBoxLayout()
        options.setSpacing(22)
        self.enabled_check = QCheckBox("启用此规则 | Enable Rule")
        self.confirm_check = QCheckBox("执行前确认 | Confirm Before Run")
        for check in (self.enabled_check, self.confirm_check):
            check.setChecked(True)
            check.stateChanged.connect(self._notify_changed)
            options.addWidget(check)
        options.addStretch()
        body.addLayout(options)
        body.addStretch()

        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.stack.addWidget(self.preview)
        self.status_label = label("", "subtitle")
        self.status_label.setWordWrap(True)
        self.status_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status_label.hide()
        root.addWidget(self.status_label)
        self.check_btn = button("校验规则 | Validate")
        self.check_btn.clicked.connect(self.on_check_clicked)
        root.addWidget(self.check_btn)
        self._add_filter()
        self._add_action()

    def _toggle_yaml(self, checked: bool) -> None:
        self.stack.setCurrentWidget(self.preview if checked else self.scroll)
        self.yaml_btn.setText("返回编辑 | Back to Editor" if checked else "查看 YAML | View YAML")

    def show_form(self) -> None:
        self.yaml_btn.setChecked(False)
        self.scroll.verticalScrollBar().setValue(0)

    def show_status(self, message: str, error: bool = False) -> None:
        self.status_label.setStyleSheet("color: #c9424c;" if error else "color: #147956;")
        self.status_label.setToolTip(message)
        self.status_label.setText(message.splitlines()[0][:70] + ("…" if len(message) > 70 or "\n" in message else ""))
        self.status_label.show()

    # ---------------- 行管理 ----------------
    def _add_filter(self) -> None:
        row = _FilterRow()
        row.changed.connect(self._emit_changed)
        row.removed.connect(self._remove_filter_row)
        self._filters_container.addWidget(row)
        self._filter_rows.append(row)
        self._emit_changed()

    def _remove_filter_row(self, row: _FilterRow) -> None:
        row.hide()
        self._filter_rows.remove(row)
        self._filters_container.removeWidget(row)
        row.deleteLater()
        self._emit_changed()

    def _add_action(self) -> None:
        row = _ActionRow()
        row.changed.connect(self._emit_changed)
        row.removed.connect(self._remove_action_row)
        self._actions_container.addWidget(row)
        self._action_rows.append(row)
        self._emit_changed()

    def _remove_action_row(self, row: _ActionRow) -> None:
        row.hide()
        self._action_rows.remove(row)
        self._actions_container.removeWidget(row)
        row.deleteLater()
        self._emit_changed()

    def _browse_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择要整理的文件夹 | Choose Folder")
        if path:
            self.location_edit.setText(path.replace("\\", "/"))

    # ---------------- 数据 ----------------
    def get_rule_data(self) -> dict[str, Any]:
        return {
            "name": self.name_edit.text().strip(),
            "location": [
                p.strip() for p in self.location_edit.text().split(",") if p.strip()
            ],
            "subfolders": self.subfolders_check.isChecked(),
            "targets": self.targets_combo.currentData(),
            "filters": [row.to_data() for row in self._filter_rows],
            "filter_mode": self.mode_combo.currentData(),
            "actions": [row.to_data() for row in self._action_rows],
            "enabled": self.enabled_check.isChecked(),
            # 以下都是执行参数，不会写进 YAML，由成员 A 通过 execution_options() 读取
            "simulate": True,
            "confirm_before_run": self.confirm_check.isChecked(),
        }

    def set_rule_data(self, data: dict[str, Any]) -> None:
        self._updating = True
        try:
            self.name_edit.setText(str(data.get("name", "")))
            location = data.get("location", [])
            if isinstance(location, list):
                location = ",".join(str(p) for p in location)
            self.location_edit.setText(str(location or ""))
            self.subfolders_check.setChecked(bool(data.get("subfolders", False)))
            targets = data.get("targets", "files")
            idx = self.targets_combo.findData(targets)
            if idx >= 0:
                self.targets_combo.setCurrentIndex(idx)

            mode = data.get("filter_mode", "all")
            idx = self.mode_combo.findData(mode)
            if idx >= 0:
                self.mode_combo.setCurrentIndex(idx)

            self.enabled_check.setChecked(bool(data.get("enabled", True)))
            self.confirm_check.setChecked(bool(data.get("confirm_before_run", True)))

            for row in list(self._filter_rows):
                self._remove_filter_row(row)
            for item in data.get("filters", []):
                self._add_filter()
                self._filter_rows[-1].from_data(item)

            for row in list(self._action_rows):
                self._remove_action_row(row)
            for item in data.get("actions", []):
                self._add_action()
                self._action_rows[-1].from_data(item)
        finally:
            self._updating = False
            self._emit_changed()

    def _notify_changed(self, *_args: Any) -> None:
        """吸收 Qt 控件的参数（textChanged/stateChanged 等）。"""
        self._emit_changed()

    def _emit_changed(self) -> None:
        if self._updating:
            return
        self.status_label.hide()
        data = self.get_rule_data()
        # 构造期间或用户删光动作时，规则还不完整；此时只提示，不抛异常。
        if not data["actions"]:
            self.preview.setPlainText("# 请至少添加一个执行动作 | Add at least one action")
            self.show_status("请至少添加一个执行动作 | Add at least one action", error=True)
            self.ruleDataChanged.emit(data)
            return
        self.preview.setPlainText(rule_data_to_yaml(data))
        self.ruleDataChanged.emit(data)

    def get_yaml(self) -> str:
        return self.preview.toPlainText()

    def set_yaml(self, text: str) -> None:
        """从 YAML 文本直接载入（由调用方解析成 rule_data 后调用 set_rule_data）。"""
        self.preview.setPlainText(text)

    def on_check_clicked(self) -> bool:
        yaml_text = self.get_yaml()
        result = validate_yaml(yaml_text)
        if result.ok:
            count = len(result.config.rules) if result.config else 0
            self.show_status(f"校验通过，共 {count} 条规则 | Valid, {count} rule(s)")
            return True

        self.show_status("校验失败，" + "\n".join(result.errors), error=True)
        return False
