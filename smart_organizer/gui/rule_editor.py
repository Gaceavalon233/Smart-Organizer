"""规则编辑器：四组选项 -> rule_data。

信号：
    ruleDataChanged(dict)  用户编辑后发出，携带最新 rule_data

对外方法：
    get_rule_data() -> dict
    set_rule_data(data) -> None
    get_yaml() -> str
    set_yaml(text) -> None

本文件只依赖 PySide6 与 core，不直接调用 organize 引擎。
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from smart_organizer.core.rule_manager import (
    ACTION_LABELS,
    CONFLICT_MODES,
    FILTER_LABELS,
    FILTER_MODES,
    rule_data_to_yaml,
)
from smart_organizer.core.rule_validator import validate_rule_data, validate_yaml


class _FilterRow(QWidget):
    """一行筛选项：类型下拉 + 参数输入 + 取反 + 删除。"""

    changed = Signal()
    removed = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.type_combo = QComboBox()
        self.type_combo.addItems(list(FILTER_LABELS.values()))
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)

        self.value_edit = QLineEdit()
        self.value_edit.setPlaceholderText("参数，如 pdf,docx 或 >500MB")
        self.value_edit.textChanged.connect(self._notify)

        self.negate_check = QCheckBox("排除")
        self.negate_check.stateChanged.connect(self._notify)

        remove_btn = QPushButton("删除")
        remove_btn.clicked.connect(lambda: self.removed.emit(self))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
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
            "extension": "扩展名，逗号分隔：pdf,docx,7z",
            "name": "文件名关键词，如：报告",
            "size": "大小条件，如 >500MB 或 >=20k,<1TB",
            "lastmodified": "最近 N 天，如 30（按修改时间 newer 判定）",
            "empty": "无需参数",
            "duplicate": "原文件判定：first_seen / name / created / lastmodified（可加 - 反转）",
        }
        self.value_edit.setPlaceholderText(hints.get(ftype, "参数"))
        self.value_edit.setEnabled(ftype != "empty")
        self.changed.emit()

    def current_type(self) -> str:
        label = self.type_combo.currentText()
        for key, text in FILTER_LABELS.items():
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

        label = FILTER_LABELS.get(ftype)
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
        self.type_combo.addItems(list(ACTION_LABELS.values()))
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)

        self.dest_edit = QLineEdit()
        self.dest_edit.setPlaceholderText("目标文件夹，如 D:/Documents/PDF/")
        self.dest_edit.textChanged.connect(self._notify)

        self.conflict_combo = QComboBox()
        self.conflict_combo.addItems(CONFLICT_MODES)
        self.conflict_combo.currentIndexChanged.connect(self._notify)

        remove_btn = QPushButton("删除")
        remove_btn.clicked.connect(lambda: self.removed.emit(self))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.type_combo)
        layout.addWidget(self.dest_edit, stretch=1)
        layout.addWidget(self.conflict_combo)
        layout.addWidget(remove_btn)
        self._on_type_changed()

    def _notify(self, *_args: Any) -> None:
        """吸收 Qt 控件传来的参数，统一发出无参 changed 信号。"""
        self.changed.emit()

    def _on_type_changed(self) -> None:
        atype = self.current_type()
        needs_dest = atype in {"move", "copy", "rename"}
        self.dest_edit.setEnabled(needs_dest)
        self.conflict_combo.setEnabled(atype in {"move", "copy", "rename"})
        hints = {
            "move": "目标文件夹，结尾加 / 表示移动进去",
            "copy": "目标文件夹，结尾加 / 表示复制进去",
            "rename": "新名称模板，如 {name}_归档{extension}",
            "trash": "无需参数",
            "echo": "打印的提示文字",
        }
        self.dest_edit.setPlaceholderText(hints.get(atype, ""))
        self.changed.emit()

    def current_type(self) -> str:
        label = self.type_combo.currentText()
        for key, text in ACTION_LABELS.items():
            if text == label:
                return key
        return "move"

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
            data["on_conflict"] = self.conflict_combo.currentText()
        return data

    def from_data(self, data: dict[str, Any]) -> None:
        atype = str(data.get("type", "move"))
        label = ACTION_LABELS.get(atype)
        if label and self.type_combo.findText(label) >= 0:
            self.type_combo.setCurrentText(label)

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
            self.conflict_combo.setCurrentText(conflict)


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

        # 规则名
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("给这条规则起个名字，如：整理 PDF")
        self.name_edit.textChanged.connect(self._notify_changed)
        form = QFormLayout()
        form.addRow("规则名称", self.name_edit)
        root.addLayout(form)

        # 1 扫描范围
        scan_box = QGroupBox("1 · 扫描范围")
        scan = QVBoxLayout(scan_box)

        path_row = QHBoxLayout()
        self.location_edit = QLineEdit()
        self.location_edit.setPlaceholderText("选择要整理的文件夹")
        self.location_edit.textChanged.connect(self._notify_changed)
        browse_btn = QPushButton("选择文件夹")
        browse_btn.clicked.connect(self._browse_folder)
        path_row.addWidget(self.location_edit, stretch=1)
        path_row.addWidget(browse_btn)
        scan.addLayout(path_row)

        options = QHBoxLayout()
        self.subfolders_check = QCheckBox("包含子文件夹")
        self.subfolders_check.stateChanged.connect(self._notify_changed)
        self.targets_combo = QComboBox()
        self.targets_combo.addItems(["files", "dirs"])
        self.targets_combo.currentIndexChanged.connect(self._notify_changed)
        options.addWidget(self.subfolders_check)
        options.addWidget(QLabel("处理对象"))
        options.addWidget(self.targets_combo)
        options.addStretch()
        scan.addLayout(options)
        root.addWidget(scan_box)

        # 2 筛选条件
        filter_box = QGroupBox("2 · 筛选条件")
        filter_layout = QVBoxLayout(filter_box)
        self._filters_container = QVBoxLayout()
        filter_layout.addLayout(self._filters_container)

        filter_bar = QHBoxLayout()
        add_filter_btn = QPushButton("+ 添加筛选")
        add_filter_btn.clicked.connect(lambda: self._add_filter())
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(FILTER_MODES)
        self.mode_combo.setCurrentText("all")
        self.mode_combo.currentIndexChanged.connect(self._notify_changed)
        filter_bar.addWidget(add_filter_btn)
        filter_bar.addWidget(QLabel("条件关系"))
        filter_bar.addWidget(self.mode_combo)
        filter_bar.addStretch()
        filter_layout.addLayout(filter_bar)
        root.addWidget(filter_box)

        # 3 执行动作
        action_box = QGroupBox("3 · 执行动作")
        action_layout = QVBoxLayout(action_box)
        self._actions_container = QVBoxLayout()
        action_layout.addLayout(self._actions_container)

        add_action_btn = QPushButton("+ 添加动作")
        add_action_btn.clicked.connect(lambda: self._add_action())
        action_layout.addWidget(add_action_btn)
        root.addWidget(action_box)

        # 4 安全设置
        safe_box = QGroupBox("4 · 安全设置")
        safe = QHBoxLayout(safe_box)
        self.enabled_check = QCheckBox("启用此规则")
        self.enabled_check.setChecked(True)
        self.enabled_check.stateChanged.connect(self._notify_changed)
        self.confirm_check = QCheckBox("执行前确认")
        self.confirm_check.setChecked(True)
        self.confirm_check.stateChanged.connect(self._notify_changed)
        safe.addWidget(self.enabled_check)
        safe.addWidget(self.confirm_check)
        safe.addStretch()
        root.addWidget(safe_box)

        # 预览区
        preview_box = QGroupBox("生成的 YAML（核心模块自动转换，可校验）")
        preview_layout = QVBoxLayout(preview_box)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText("点击「生成并校验」查看结果")
        preview_layout.addWidget(self.preview)

        btn_row = QHBoxLayout()
        self.check_btn = QPushButton("生成并校验")
        self.check_btn.clicked.connect(self.on_check_clicked)
        btn_row.addWidget(self.check_btn)
        btn_row.addStretch()
        preview_layout.addLayout(btn_row)
        root.addWidget(preview_box)

        self.status_label = QLabel("")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        # 默认一行筛选、一行动作
        self._add_filter()
        self._add_action()

    # ---------------- 行管理 ----------------
    def _add_filter(self) -> None:
        row = _FilterRow()
        row.changed.connect(self._emit_changed)
        row.removed.connect(self._remove_filter_row)
        self._filters_container.addWidget(row)
        self._filter_rows.append(row)
        self._emit_changed()

    def _remove_filter_row(self, row: _FilterRow) -> None:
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
        self._action_rows.remove(row)
        self._actions_container.removeWidget(row)
        row.deleteLater()
        self._emit_changed()

    def _browse_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择要整理的文件夹")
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
            "targets": self.targets_combo.currentText(),
            "filters": [row.to_data() for row in self._filter_rows],
            "filter_mode": self.mode_combo.currentText(),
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
            idx = self.targets_combo.findText(targets)
            if idx >= 0:
                self.targets_combo.setCurrentIndex(idx)

            mode = data.get("filter_mode", "all")
            idx = self.mode_combo.findText(mode)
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
        data = self.get_rule_data()
        # 构造期间或用户删光动作时，规则还不完整；此时只提示，不抛异常。
        if not data["actions"]:
            self.preview.setPlainText("# 请至少添加一个执行动作")
            self.status_label.setText("提示：规则必须至少有一个执行动作。")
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
            self.status_label.setText(f"校验通过：{count} 条规则，可以保存或交给引擎执行。")
            return True

        self.status_label.setText("校验失败：\n" + "\n".join(f"· {e}" for e in result.errors))
        return False
