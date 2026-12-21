"""整理预览页（成员 E 负责，索引 3）。

## 这个页面在做什么

1. 拿到一份规则 YAML（从"规则管理"页导入，或手工选一个 .yml 文件）
2. 调 ``core.simulate_run`` **只模拟不动磁盘**，把计划列出来
3. 用户确认后调 ``core.execute_run`` 真正执行，执行结果存进历史

## 为什么必须带 token

``execute_run`` 有「先模拟后执行」的安全约束：只有 ``simulate_run`` 登记过的
YAML 才允许执行。本页面把 ``preview_token(yaml)`` 一起传进去，还能顺便拦住
"预览完又把规则改了" 的情况——token 对不上会被拒绝，而不是照着改过的规则
把文件移走。

## 新增 / 覆盖 / 跳过 怎么判定

``simulate_run`` 返回的 ``PlannedAction.status`` 在预览阶段恒为 ``PENDING``，
所以分类是预览页自己算的：

=================  ==================================================
标签               判定
=================  ==================================================
跳过                ``status == SKIPPED``
覆盖                目标路径已存在（真的会盖掉旧文件）
新增                目标路径不存在
=================  ==================================================

另外 organize 默认 ``on_conflict: rename_new``，冲突时目标会被自动改名
（``实验报告1.docx`` → ``实验报告1 2.docx``）。这种情况算"新增"，但说明列会
明确写"冲突改名"，避免用户以为文件名被改了却不知道为什么。
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.engine_api import execute_run, preview_token, simulate_run
from core.models import ActionStatus, ActionType, ExecutionResult, PlannedAction

_TAG_COLORS = {
    "新增": "#1e8e3e",
    "覆盖": "#b45309",
    "跳过": "#6b7280",
    "仅记录": "#2563eb",
}
#: 标签在界面上显示成双语，内部判定仍用纯中文键
_TAG_DISPLAY = {
    "新增": "新增 | New",
    "覆盖": "覆盖 | Overwrite",
    "跳过": "跳过 | Skip",
    "仅记录": "仅记录 | Log",
}
_SUMMARY_DISPLAY = {
    "计划操作": "计划操作 | Planned",
    "新增": "新增 | New",
    "覆盖": "覆盖 | Overwrite",
    "跳过": "跳过 | Skip",
    "仅记录": "仅记录 | Log",
}

_ACTION_LABELS = {
    ActionType.MOVE: "移动 | Move",
    ActionType.COPY: "复制 | Copy",
    ActionType.DELETE: "删除 | Delete",
    ActionType.ECHO: "仅记录 | Log",
}

_STATUS_LABELS = {
    ActionStatus.PENDING: "待执行 | Pending",
    ActionStatus.SUCCESS: "成功 | OK",
    ActionStatus.FAILED: "失败 | Fail",
    ActionStatus.SKIPPED: "跳过 | Skip",
}


class _Worker(QThread):
    """把会卡界面的引擎调用挪到子线程。

    预览要遍历整个目录树，执行要真的搬文件，两者都可能在几万个文件上
    卡好几秒。放主线程就是 ``gui/file_scan.py`` 被删掉的那个老问题。
    """

    done = Signal(object)
    failed = Signal(str)

    def __init__(self, job: Callable[[], object], parent: QWidget | None = None):
        super().__init__(parent)
        self._job = job

    def run(self) -> None:  # noqa: D102 - QThread 约定
        try:
            self.done.emit(self._job())
        except Exception as exc:  # noqa: BLE001 - 任何异常都要回到界面提示
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class PreviewPage(QWidget):
    """整理预览页：模拟 → 确认 → 执行 → 结果。"""

    #: 执行成功后抛出 ExecutionResult，主窗口用它刷新历史页
    execute_finished = Signal(object)
    #: 模拟完成（参数是计划动作列表，空表示没有命中）；主窗口用它更新步骤条
    preview_finished = Signal(list)
    #: 请求主窗口切到指定页面（2=规则管理，4=历史记录）
    goto_page = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._yaml: str = ""
        self._source_label: str = ""
        self._actions: list[PlannedAction] = []
        self._worker: _Worker | None = None
        self._rule_provider: Callable[[], str] | None = None

        self.setStyleSheet(self._style())
        self._init_ui()

    # ------------------------------------------------------------------ #
    # 对外接口（主窗口集成用）
    # ------------------------------------------------------------------ #
    def set_rule_provider(
        self,
        provider: Callable[[], str],
        label: str = "规则管理",
    ) -> None:
        """注册"从规则页取 YAML"的回调。

        传的是可调用对象而不是现成文本，因为规则页随时会被编辑，
        每次点按钮都应该拿最新的规则。
        """
        self._rule_provider = provider
        self._load_rule_button.setEnabled(True)
        self._load_rule_button.setToolTip(f"从「{label}」页取当前规则 | Load rules from the Rules page")

    def load_yaml(self, yaml_text: str, source_label: str = "") -> None:
        """装载一份规则并立刻模拟。供主窗口 / 测试调用。"""
        self._yaml = yaml_text or ""
        self._source_label = source_label or "手工载入 | Manual load"
        self._source_label_widget.setText(f"规则来源 | Source: {self._source_label}")
        self.run_preview()

    @property
    def actions(self) -> list[PlannedAction]:
        """当前预览到的计划动作（测试与主窗口可读）。"""
        return list(self._actions)

    # ------------------------------------------------------------------ #
    # 界面
    # ------------------------------------------------------------------ #
    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(14)

        title = QLabel("整理预览 | Preview")
        title.setObjectName("page_title")
        layout.addWidget(title)

        subtitle = QLabel("先模拟一遍看清楚要动哪些文件，确认无误再执行。| Preview first; confirm before executing.")
        subtitle.setObjectName("status")
        layout.addWidget(subtitle)

        # 规则来源 + 操作按钮
        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)

        self._source_label_widget = QLabel("规则来源 | Source: 未加载 | Not loaded")
        self._source_label_widget.setObjectName("source_label")
        toolbar.addWidget(self._source_label_widget, 1)

        self._load_rule_button = QPushButton("从规则管理加载 | Load from Rules")
        self._load_rule_button.setEnabled(False)  # 没有规则页时不可用
        self._load_rule_button.clicked.connect(self._on_load_from_rules)
        toolbar.addWidget(self._load_rule_button)

        self._open_button = QPushButton("打开 YAML 文件 | Open YAML")
        self._open_button.clicked.connect(self._on_open_file)
        toolbar.addWidget(self._open_button)

        self._refresh_button = QPushButton("重新预览 | Re-preview")
        self._refresh_button.clicked.connect(self.run_preview)
        toolbar.addWidget(self._refresh_button)
        layout.addLayout(toolbar)

        # 统计条
        layout.addWidget(self._build_summary())

        # 计划表格 / 空状态：没有计划时显示提示，而不是一片白
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["#", "操作 | Action", "源文件 | Source", "目标位置 | Destination", "说明 | Note"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        # 路径很长时从中间省略，保留盘符和文件名，两端都能看见
        self.table.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 46)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 104)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(4, 210)

        self._table_stack = QStackedWidget()
        self._table_stack.addWidget(self._build_empty_hint())
        self._table_stack.addWidget(self.table)
        layout.addWidget(self._table_stack, 1)

        # 结果区（执行之后才显示）
        self.result_box = QPlainTextEdit()
        self.result_box.setReadOnly(True)
        self.result_box.setFixedHeight(150)
        self.result_box.setVisible(False)
        layout.addWidget(self.result_box)

        # 底部操作栏
        bottom = QHBoxLayout()
        self._status_label = QLabel("尚未加载规则 | No rules loaded")
        self._status_label.setObjectName("status")
        bottom.addWidget(self._status_label, 1)

        # 流程引导：失败/无命中时回规则页；执行完给一个可选的「查看历史」入口
        self._goto_rules_button = QPushButton("改规则 | Edit Rules")
        self._goto_rules_button.clicked.connect(lambda: self.goto_page.emit(2))
        self._goto_rules_button.setVisible(False)
        bottom.addWidget(self._goto_rules_button)

        self._goto_history_button = QPushButton("查看历史 | View History")
        self._goto_history_button.clicked.connect(lambda: self.goto_page.emit(4))
        self._goto_history_button.setVisible(False)
        bottom.addWidget(self._goto_history_button)

        self._execute_button = QPushButton("执行整理 | Execute")
        self._execute_button.setObjectName("primary")
        self._execute_button.setEnabled(False)
        self._execute_button.setMinimumHeight(38)
        self._execute_button.clicked.connect(self._on_execute)
        bottom.addWidget(self._execute_button)
        layout.addLayout(bottom)

    def _build_summary(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("summary_bar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(28)

        self._summary_values: dict[str, QLabel] = {}
        for name in ("计划操作", "新增", "覆盖", "跳过", "仅记录"):
            cell = QVBoxLayout()
            cell.setSpacing(2)

            value = QLabel("0")
            value.setObjectName("summary_value")
            value.setAlignment(Qt.AlignmentFlag.AlignLeft)
            cell.addWidget(value)

            caption = QLabel(_SUMMARY_DISPLAY.get(name, name))
            caption.setObjectName("summary_caption")
            cell.addWidget(caption)

            self._summary_values[name] = value
            row.addLayout(cell)

        row.addStretch()
        return bar

    def _build_empty_hint(self) -> QWidget:
        """没有计划时占位，避免一进页面就是一大片空白表格。"""
        hint = QWidget()
        hint.setObjectName("empty_hint")
        hint.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        column = QVBoxLayout(hint)
        column.addStretch()

        title = QLabel("还没有可预览的计划 | No Plan Yet")
        title.setObjectName("empty_title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(title)

        desc = QLabel(
            "点「从规则管理加载」导入当前规则，或打开一个 .yml 文件。\n"
            "预览只做模拟，不会移动任何文件。"
        )
        desc.setObjectName("empty_desc")
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(desc)

        column.addStretch()
        return hint

    @staticmethod
    def _style() -> str:
        return """
            PreviewPage {
                background-color: #f5f6fa;
            }
            QLabel {
                background: transparent;
                color: #252a34;
                font-family: "Microsoft YaHei", Arial;
            }
            QLabel#page_title {
                font-size: 22px;
                font-weight: bold;
            }
            QLabel#status {
                color: #7f8795;
                font-size: 13px;
            }
            QLabel#source_label {
                color: #4b5563;
                font-size: 13px;
            }
            QWidget#summary_bar {
                background-color: #ffffff;
                border: 1px solid #e5e9f2;
                border-radius: 8px;
            }
            QWidget#empty_hint {
                background-color: #ffffff;
                border: 1px solid #e5e9f2;
                border-radius: 8px;
            }
            QLabel#empty_title {
                font-size: 15px;
                font-weight: bold;
                color: #4b5563;
            }
            QLabel#empty_desc {
                font-size: 13px;
                color: #9aa3b2;
            }
            QLabel#summary_value {
                font-size: 20px;
                font-weight: bold;
                color: #252a34;
            }
            QLabel#summary_caption {
                font-size: 12px;
                color: #7f8795;
            }
            QPushButton {
                background-color: #ffffff;
                border: 1px solid #d9dee8;
                border-radius: 6px;
                padding: 6px 14px;
                font-size: 14px;
                color: #252a34;
            }
            QPushButton:hover {
                background-color: #eef2f8;
            }
            QPushButton:disabled {
                color: #a5adba;
                background-color: #f7f8fa;
            }
            QPushButton#primary {
                background-color: #3498db;
                border: none;
                color: #ffffff;
                font-weight: bold;
                padding: 8px 28px;
            }
            QPushButton#primary:hover {
                background-color: #2f86c4;
            }
            QPushButton#primary:disabled {
                background-color: #a8cce8;
                color: #eef6fd;
            }
            QTableWidget {
                background-color: #ffffff;
                alternate-background-color: #fafbfd;
                border: 1px solid #e5e9f2;
                border-radius: 6px;
                gridline-color: #eef1f6;
                font-size: 13px;
                color: #252a34;
            }
            QHeaderView::section {
                background-color: #f5f6fa;
                color: #7f8795;
                border: none;
                border-bottom: 1px solid #e5e9f2;
                padding: 6px 8px;
                font-size: 13px;
            }
            QPlainTextEdit {
                background-color: #ffffff;
                border: 1px solid #e5e9f2;
                border-radius: 6px;
                color: #252a34;
                font-size: 12px;
                padding: 8px;
            }
        """

    # ------------------------------------------------------------------ #
    # 取规则
    # ------------------------------------------------------------------ #
    def _on_load_from_rules(self) -> None:
        if self._rule_provider is None:
            self._warn("规则页不可用 | Rules Page Unavailable", "没有找到规则管理页，无法导入规则。")
            return
        try:
            yaml_text = self._rule_provider()
        except Exception as exc:  # noqa: BLE001 - 规则为空/无效都是 ValueError
            self._warn("导入规则失败 | Load Rules Failed", str(exc))
            self._goto_rules_button.setVisible(True)
            return
        self.load_yaml(yaml_text, source_label="规则管理 | Rules")

    def _on_open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择规则文件 | Choose Rules File",
            "",
            "规则文件 (*.yml *.yaml);;所有文件 (*)",
        )
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8")
        except OSError as exc:
            self._warn("读取失败 | Read Failed", f"打不开这个文件：{exc}")
            return
        self.load_yaml(text, source_label=Path(path).name)

    # ------------------------------------------------------------------ #
    # 预览
    # ------------------------------------------------------------------ #
    def run_preview(self) -> None:
        """模拟当前 YAML，不改动磁盘。"""
        if self._worker is not None:
            return
        if not self._yaml.strip():
            self._status_label.setText(
                "还没有规则：请先「从规则管理加载」或打开 YAML 文件 | Load rules first"
            )
            self._goto_rules_button.setVisible(True)
            return

        self._goto_rules_button.setVisible(False)
        self._goto_history_button.setVisible(False)
        self._set_busy(True, "正在模拟，请稍候… | Simulating...")
        self._start_worker(
            lambda: simulate_run(self._yaml),
            self._on_preview_done,
            self._on_preview_failed,
        )

    def _on_preview_failed(self, message: str) -> None:
        self._actions = []
        self._fill_table([])
        self._update_summary()
        self._set_busy(False, "预览失败，规则可能写错了 | Preview failed")
        self._execute_button.setEnabled(False)
        self._goto_rules_button.setVisible(True)
        self._goto_history_button.setVisible(False)
        self.preview_finished.emit([])
        self._warn(
            "预览失败 | Preview Failed",
            f"这份规则跑不起来 | This rule cannot run.\n\n{message}",
        )

    def _on_preview_done(self, actions: list[PlannedAction]) -> None:
        self._actions = list(actions)
        self._fill_table(self._actions)
        self._update_summary()
        self.preview_finished.emit(list(self._actions))

        if self._actions:
            self._set_busy(
                False,
                f"预览完成：{len(self._actions)} 项计划操作，尚未改动任何文件 | Preview ready, nothing changed yet",
            )
            self._execute_button.setEnabled(True)
            self._goto_rules_button.setVisible(False)
            self._goto_history_button.setVisible(False)
        else:
            self._set_busy(False, "没有文件命中这份规则，检查一下筛选条件或源目录 | No file matched")
            self._execute_button.setEnabled(False)
            self._goto_rules_button.setVisible(True)
            self._goto_history_button.setVisible(False)

    # ------------------------------------------------------------------ #
    # 执行
    # ------------------------------------------------------------------ #
    def _on_execute(self) -> None:
        if self._worker is not None or not self._actions:
            return

        counts = self._classify_counts()
        answer = QMessageBox.question(
            self,
            "确认执行整理 | Confirm Execute",
            (
                f"即将执行 {len(self._actions)} 项操作：\n"
                f"  新增 {counts['新增']} 项\n"
                f"  覆盖 {counts['覆盖']} 项\n"
                f"  跳过 {counts['跳过']} 项\n\n"
                "文件会被真实移动，这一步无法撤销。确定继续吗？\n"
                f"About to execute {len(self._actions)} operation(s). Files will be moved for real "
                "and cannot be undone. Continue?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        yaml_text = self._yaml
        token = preview_token(yaml_text)

        self._set_busy(True, "正在执行，请不要关闭窗口… | Executing, please wait...")
        self._execute_button.setEnabled(False)
        self._start_worker(
            lambda: execute_run(yaml_text, token=token),
            self._on_execute_done,
            self._on_execute_failed,
        )

    def _on_execute_done(self, result: ExecutionResult) -> None:
        self._set_busy(
            False,
            (
                f"执行完成：共 {result.total} 项，成功 {result.success_count}，"
                f"失败 {result.failed_count} | Done: {result.total} total, "
                f"{result.success_count} succeeded, {result.failed_count} failed"
            ),
        )
        # 执行结果覆盖表格里的状态，让用户看到每条到底成没成
        if result.actions:
            self._actions = list(result.actions)
            self._fill_table(self._actions, show_status=True)
        self._update_summary()

        self.result_box.setVisible(True)
        self.result_box.setPlainText(self._format_result(result))

        # 预览已消费：想再执行一次必须重新预览（引擎侧的约束）
        self._execute_button.setEnabled(False)
        self._goto_rules_button.setVisible(False)
        self._goto_history_button.setVisible(True)

        self._save_history(result)
        self.execute_finished.emit(result)

    def _on_execute_failed(self, message: str) -> None:
        self._set_busy(False, "执行失败，磁盘没有被改动 | Failed, nothing changed")
        self._execute_button.setEnabled(True)
        self._goto_history_button.setVisible(False)

        if "PermissionError" in message:
            self._warn(
                "需要重新预览 | Re-preview Required",
                "这份规则在执行前没有被预览，或预览之后又被修改过。\n"
                "请点「重新预览」再执行一次。\n\n"
                f"详细信息：{message}",
            )
        else:
            self._warn("执行失败 | Execution Failed", message)

    # ------------------------------------------------------------------ #
    # 渲染
    # ------------------------------------------------------------------ #
    def _classify(self, action: PlannedAction) -> str:
        if action.action_type is ActionType.ECHO:
            return "仅记录"
        if action.status == ActionStatus.SKIPPED:
            return "跳过"
        if action.destination is not None and action.destination.exists():
            return "覆盖"
        return "新增"

    def _classify_counts(self) -> dict[str, int]:
        counts = {"新增": 0, "覆盖": 0, "跳过": 0, "仅记录": 0}
        for action in self._actions:
            counts[self._classify(action)] += 1
        return counts

    def _update_summary(self) -> None:
        counts = self._classify_counts()
        self._summary_values["计划操作"].setText(str(len(self._actions)))
        self._summary_values["新增"].setText(str(counts["新增"]))
        self._summary_values["覆盖"].setText(str(counts["覆盖"]))
        self._summary_values["跳过"].setText(str(counts["跳过"]))
        self._summary_values["仅记录"].setText(str(counts["仅记录"]))

    def _fill_table(
        self,
        actions: list[PlannedAction],
        show_status: bool = False,
    ) -> None:
        self.table.setRowCount(len(actions))
        # 有数据看表格，没数据显示空状态提示
        self._table_stack.setCurrentIndex(1 if actions else 0)

        for row, action in enumerate(actions):
            tag = self._classify(action)
            operation = _ACTION_LABELS.get(action.action_type, action.action_type.value)

            self.table.setItem(row, 0, QTableWidgetItem(str(row + 1)))
            self.table.setItem(row, 1, QTableWidgetItem(operation))
            self.table.setItem(row, 2, QTableWidgetItem(action.source.name))
            self.table.item(row, 2).setToolTip(str(action.source))

            destination = (
                self._short_destination(action.destination)
                if action.destination is not None
                else (
                    "—（删除 | Delete）"
                    if action.action_type is ActionType.DELETE
                    else "—"
                )
            )
            full_destination = (
                str(action.destination) if action.destination is not None else "—"
            )
            self.table.setItem(row, 3, QTableWidgetItem(destination))
            self.table.item(row, 3).setToolTip(full_destination)

            if show_status:
                note = _STATUS_LABELS.get(action.status, action.status.value)
                if action.message:
                    note = f"{note}：{action.message}"
            else:
                note = self._describe(action, tag)

            tag_text = _TAG_DISPLAY.get(tag, tag)
            note_item = QTableWidgetItem(f"{tag_text}｜{note}" if not show_status else note)
            if not show_status:
                note_item.setForeground(Qt.GlobalColor.darkGray)
            elif action.status == ActionStatus.FAILED:
                note_item.setForeground(QColor("#c0392b"))
            self.table.setItem(row, 4, note_item)
            self.table.item(row, 4).setToolTip(action.message or note)

    @staticmethod
    def _short_destination(destination: Path) -> str:
        """单元格里只显示「目标文件夹\\文件名」，完整路径放 tooltip。

        路径前缀（``G:\\Smartorganizer\\...``）对用户没有信息量，塞进
        166px 的列里只会被截成 ``G:\\Smartorganizer\\Smart-...``，反而
        看不出文件要进哪个文件夹。
        """
        folder = destination.parent.name
        return f"{folder}\\{destination.name}" if folder else str(destination)

    @staticmethod
    def _describe(action: PlannedAction, tag: str) -> str:
        if action.action_type is ActionType.ECHO:
            return "仅记录，不改动文件 | Log only, no file change"
        if action.destination is None:
            return "移入回收站 | Move to trash"
        if action.destination.name != action.source.name:
            return "冲突，自动改名 | Auto-renamed"
        if tag == "覆盖":
            return "目标已存在，将被替换 | Will overwrite"
        if action.message:
            return action.message
        return "正常 | OK"

    @staticmethod
    def _format_result(result: ExecutionResult) -> str:
        finished = result.finished_at or datetime.now()
        cost = (finished - result.started_at).total_seconds()
        lines = [
            f"任务编号 | Task ID: {result.task_id or '（未生成 | none）'}",
            f"开始时间 | Start: {result.started_at:%Y-%m-%d %H:%M:%S}",
            f"结束时间 | End: {finished:%Y-%m-%d %H:%M:%S}（耗时 {cost:.2f}s）",
            f"总计 {result.total} 项 | 成功 {result.success_count} | 失败 {result.failed_count}",
            "",
        ]
        failures = [
            action
            for action in result.actions
            if action.status == ActionStatus.FAILED
        ]
        if failures:
            lines.append("失败明细 | Failures:")
            lines.extend(
                f"  {action.source.name} — {action.message or '未知原因 | unknown'}"
                for action in failures
            )
        elif result.log:
            tail = result.log.strip().splitlines()[-8:]
            lines.append("日志（末尾 8 行）| Log (last 8 lines):")
            lines.extend(f"  {line}" for line in tail)
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # 辅助
    # ------------------------------------------------------------------ #
    def _save_history(self, result: ExecutionResult) -> None:
        """把执行结果写进历史表，失败不影响主流程。"""
        try:
            from core.history_service import save_execution

            save_execution(result, rule_name=self._source_label or "整理任务 | Task")
        except Exception as exc:  # noqa: BLE001 - 历史存不下不影响整理本身
            print(f"[警告] 历史记录保存失败：{exc}")

    def _start_worker(
        self,
        job: Callable[[], object],
        on_done: Callable[[object], None],
        on_failed: Callable[[str], None],
    ) -> None:
        worker = _Worker(job, self)
        worker.done.connect(on_done)
        worker.failed.connect(on_failed)
        worker.finished.connect(self._clear_worker)
        self._worker = worker
        worker.start()

    def _clear_worker(self) -> None:
        self._worker = None

    def _set_busy(self, busy: bool, message: str) -> None:
        self._status_label.setText(message)
        self._open_button.setEnabled(not busy)
        self._refresh_button.setEnabled(not busy)
        self._load_rule_button.setEnabled(not busy and self._rule_provider is not None)
        self.setCursor(
            Qt.CursorShape.BusyCursor if busy else Qt.CursorShape.ArrowCursor
        )

    def _warn(self, title: str, message: str) -> None:
        QMessageBox.warning(self, title, message)

    # 首次切到本页且还没载入规则时，自动从规则页取一次
    def showEvent(self, event) -> None:  # noqa: N802 - Qt 约定命名
        super().showEvent(event)
        if self._yaml or self._rule_provider is None or self._worker is not None:
            return
        try:
            self.load_yaml(self._rule_provider(), source_label="规则管理 | Rules")
        except Exception:  # noqa: BLE001 - 规则页还没建规则，给一句提示和「改规则」出口
            self._status_label.setText(
                "还没有规则：请先到「规则管理」建一条 | No rules yet: create one on the Rules page"
            )
            self._goto_rules_button.setVisible(True)
