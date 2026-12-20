"""历史记录页（成员 D）。

实现「界面挂载契约」（docs/api_reference.md 第五节）：

    window.register_page(MainWindow.PAGE_HISTORY, HistoryPage(db_path))

设计说明：
    - 只依赖 core.history_service / database.db_manager，不 import
      gui.main_window，与主窗口解耦（契约要求：构造不收 MainWindow）；
    - 本页全部是本地 SQLite 毫秒级查询，不属于"扫描/执行"类耗时操作，
      直接在主线程完成（契约对耗时操作才要求开 QThread）；
    - 出错用 QMessageBox 提示，不把异常抛给主窗口；
    - 删除历史必须先弹确认框（和重复文件删除同一安全原则）。

单独预览（不依赖主窗口，开发调试用）：
    python -m gui.history

作者：成员 D（数据库 + 特色功能）
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QMessageBox,
    QHeaderView,
    QStackedWidget,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.history_service import delete_history, get_history, get_history_detail
from database.db_manager import DbManager, get_db
from gui.page_style import Card, EmptyState, button, label, page_layout

_ACTIONS = {
    "move": "移动 | Move", "copy": "复制 | Copy",
    "delete": "删除 | Delete", "rename": "重命名 | Rename",
}
_STATUSES = {
    "success": "成功 | OK", "failed": "失败 | Fail",
    "skipped": "跳过 | Skip", "pending": "待执行 | Pending",
}


#: 状态 → 显示颜色（成功绿、失败红、跳过灰）
_STATUS_COLORS = {
    "success": QColor("#16A34A"),
    "failed": QColor("#DC2626"),
    "skipped": QColor("#9CA3AF"),
    "pending": QColor("#F59E0B"),
}


def _fmt_time(iso: str | None) -> str:
    """ISO 文本 → "2026-12-08 08:15" 显示格式。"""
    if not iso:
        return "-"
    try:
        return datetime.fromisoformat(iso).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return str(iso)


class HistoryPage(QWidget):
    """历史记录页：上方展示执行历史，下方切换文件明细与日志。"""

    def __init__(self, db_path: str | Path | None = None) -> None:
        super().__init__()
        # db_path 为 None 时用默认数据库（%APPDATA%\\SmartOrganizer\\smartorganizer.db）
        self._db: DbManager = DbManager(db_path) if db_path else get_db()
        self._current_id: int | None = None
        self._build_ui()
        self.refresh()

    # ---------- 界面搭建 --------------------------------------------------

    @staticmethod
    def _table(names: list[str], widths: list[int]) -> QTableWidget:
        table = QTableWidget(0, len(names))
        table.setHorizontalHeaderLabels(names)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setSelectionMode(QTableWidget.SingleSelection)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setShowGrid(False)
        table.setWordWrap(False)
        table.setHorizontalScrollMode(QTableWidget.ScrollPerPixel)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(36)
        header = table.horizontalHeader()
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setMinimumSectionSize(52)
        for col, width in enumerate(widths):
            if width:
                table.setColumnWidth(col, width)
            else:
                header.setSectionResizeMode(col, QHeaderView.Stretch)
        table.setStyleSheet("""
            QHeaderView::section { background: #f5f7fb; border: none;
                padding: 8px 9px; color: #64748b; font-size: 13px; }
            QTableWidget::item { padding: 0 8px; border: none; border-bottom: 1px solid #edf0f6; }
            QTableWidget::item:hover { background: #f3f8ff; }
            QTableWidget::item:selected { background: #e8f1fd; color: #1d4ed8; }
        """)
        return table

    def _build_ui(self) -> None:
        root = page_layout(self)
        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(label("历史记录 | History", "title"))
        top.addStretch()
        self.rule_filter = QComboBox()
        self.rule_filter.setFixedWidth(176)
        self.rule_filter.setAccessibleName("按规则筛选 | Filter by rule")
        self.rule_filter.currentIndexChanged.connect(self._on_filter_changed)
        top.addWidget(self.rule_filter)
        refresh_btn = button("刷新 | Refresh")
        refresh_btn.clicked.connect(self.refresh)
        top.addWidget(refresh_btn)
        root.addLayout(top)

        stats = QHBoxLayout()
        stats.setSpacing(14)
        self.values = []
        for title in ("整理任务 | Tasks", "操作成功 | Successful", "操作失败 | Failed"):
            card = Card()
            card.body.setSpacing(5)
            card.body.addWidget(label(title, "card_title"))
            value = label("0", "card_value")
            self.values.append(value)
            card.body.addWidget(value)
            card.setToolTip("当前筛选结果中最近 50 次整理的统计")
            stats.addWidget(card, 1)
        root.addLayout(stats)

        splitter = QSplitter(Qt.Vertical)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(14)
        splitter.setStyleSheet("QSplitter::handle { background: #f5f6fa; }")
        root.addWidget(splitter, 1)

        history = Card()
        head = QHBoxLayout()
        head.addWidget(label("整理记录 | Recent Tasks"))
        head.addStretch()
        head.addWidget(label("最近 50 条 | Latest 50", "subtitle"))
        head.addSpacing(8)
        self.delete_btn = button("删除记录 | Delete", "danger")
        self.delete_btn.clicked.connect(self._on_delete_clicked)
        head.addWidget(self.delete_btn)
        history.body.addLayout(head)
        self.table = self._table(
            ["执行时间 | Time", "规则名称 | Rule", "总数 | Total", "成功 | OK", "失败 | Fail", "任务 ID | Task ID"],
            [160, 0, 88, 88, 88, 140],
        )
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        history.body.addWidget(self.table, 1)
        self.empty_label = EmptyState(
            "history",
            "暂无整理记录 | No Records",
            "执行整理后，可在这里查看文件明细和日志 | Run a rule to see file details and logs here",
        )
        history.body.addWidget(self.empty_label, 1)
        splitter.addWidget(history)

        self.details = Card()
        detail_head = QHBoxLayout()
        detail_head.addWidget(label("任务详情 | Details"))
        detail_head.addStretch()
        self.log_button = button("查看执行日志 | View Log", "link")
        self.log_button.setCheckable(True)
        self.log_button.toggled.connect(self._toggle_log)
        detail_head.addWidget(self.log_button)
        self.details.body.addLayout(detail_head)
        self.stack = QStackedWidget()
        self.items_table = self._table(
            ["源路径 | Source", "目标路径 | Destination", "动作 | Action", "状态 | Status", "说明 | Note"],
            [0, 0, 108, 106, 126],
        )
        self.items_table.setTextElideMode(Qt.ElideMiddle)
        self.stack.addWidget(self.items_table)
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.stack.addWidget(self.log_view)
        self.no_items = label("该任务没有文件操作明细 | No file actions for this task", "subtitle")
        self.no_items.setAlignment(Qt.AlignCenter)
        self.stack.addWidget(self.no_items)
        self.details.body.addWidget(self.stack, 1)
        splitter.addWidget(self.details)
        splitter.setSizes([245, 240])

    def _toggle_log(self, checked: bool) -> None:
        self.log_button.setText("查看文件明细 | View Items" if checked else "查看执行日志 | View Log")
        table = self.items_table if self.items_table.rowCount() else self.no_items
        self.stack.setCurrentWidget(self.log_view if checked else table)

    def refresh(self) -> None:
        """刷新筛选结果，尽量保留当前选中的任务。"""
        self._reload_rule_filter()
        self.rule_filter.setToolTip(self.rule_filter.currentText())
        rows = get_history(rule_id=self._selected_rule_id(), db=self._db)
        self.values[0].setText(str(len(rows)))
        for value, key in zip(self.values[1:], ("success_count", "failed_count")):
            value.setText(f"{sum(row[key] for row in rows):,}")
        previous = self._current_id
        self.table.clearSelection()
        self._clear_detail()
        self.table.setRowCount(len(rows))
        selected = 0
        for row_index, row in enumerate(rows):
            if row["id"] == previous:
                selected = row_index
            values = [
                _fmt_time(row["started_at"]), row["rule_name"] or "—",
                str(row["total"]), str(row["success_count"]), str(row["failed_count"]),
                row["task_id"],
            ]
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if col == 5:
                    item.setForeground(QColor("#748297"))
                elif col == 3 and row["success_count"]:
                    item.setForeground(_STATUS_COLORS["success"])
                elif col == 4 and row["failed_count"]:
                    item.setForeground(_STATUS_COLORS["failed"])
                self.table.setItem(row_index, col, item)
            self.table.item(row_index, 0).setData(Qt.UserRole, row["id"])

        filtered = self._selected_rule_id() is not None
        self.empty_label.title.setText(
            "这条规则暂无整理记录 | No records for this rule" if filtered else "暂无整理记录 | No Records"
        )
        self.empty_label.setVisible(not rows)
        self.table.setVisible(bool(rows))
        self.details.setVisible(bool(rows))
        if rows:
            self.table.selectRow(selected)

    def _reload_rule_filter(self) -> None:
        """重建规则下拉框：全部规则 + 每一条规则。"""
        previous = self._selected_rule_id()
        self.rule_filter.blockSignals(True)
        self.rule_filter.clear()
        self.rule_filter.addItem("全部规则 | All Rules", None)
        for rule in self._db.get_rules():
            self.rule_filter.addItem(rule["name"], rule["id"])
        # 尽量保持上次的筛选选择
        if previous is not None:
            index = self.rule_filter.findData(previous)
            if index >= 0:
                self.rule_filter.setCurrentIndex(index)
        self.rule_filter.blockSignals(False)

    def _selected_rule_id(self) -> int | None:
        return self.rule_filter.currentData()

    def _clear_detail(self) -> None:
        self._current_id = None
        self.delete_btn.setEnabled(False)
        self.log_view.clear()
        self.items_table.setRowCount(0)

    # ---------- 交互 ------------------------------------------------------

    def _on_filter_changed(self, _index: int) -> None:
        self.refresh()

    def _on_row_selected(self) -> None:
        """显示选中任务的日志和操作明细。"""
        selected = self.table.selectedItems()
        if not selected:
            self._clear_detail()
            self.details.hide()
            return
        row_index = selected[0].row()
        id_item = self.table.item(row_index, 0)
        history_id = id_item.data(Qt.UserRole)
        if history_id is None:
            return

        detail = get_history_detail(history_id, db=self._db)
        if detail is None:  # 记录刚被删掉等极端情况
            self._clear_detail()
            return

        self._current_id = history_id
        self.delete_btn.setEnabled(True)
        self.details.show()
        self.log_view.setPlainText(detail["log"] or "（无日志 | No log）")

        items = detail["items"]
        self.items_table.setRowCount(len(items))
        for row_index, item in enumerate(items):
            values = [
                item["source_path"],
                item["destination_path"] or ("回收站 | Recycle Bin" if item["action"] == "delete" else "—"),
                _ACTIONS.get(item["action"], item["action"]),
                _STATUSES.get(item["status"], item["status"]),
                item["message"],
            ]
            for col, text in enumerate(values):
                cell = QTableWidgetItem(text)
                cell.setToolTip(text)
                if col == 3:  # 状态列着色
                    cell.setForeground(
                        _STATUS_COLORS.get(item["status"], QColor("#6B7280"))
                    )
                self.items_table.setItem(row_index, col, cell)
        self._toggle_log(self.log_button.isChecked())

    def _on_delete_clicked(self) -> None:
        """删除选中记录：先弹确认框，用户确认后才删。"""
        if self._current_id is None:
            QMessageBox.information(self, "提示 | Notice", "请先选择一条历史记录 | Select a record first")
            return
        answer = QMessageBox.question(
            self,
            "确认删除 | Confirm Delete",
            "确定删除这条执行历史吗？其操作明细将一并删除，且无法恢复。\n"
            "Delete this record? Its details will be removed permanently.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer == QMessageBox.Yes:
            self._delete_history_id(self._current_id)

    def _delete_history_id(self, history_id: int) -> bool:
        """执行删除并刷新列表（确认逻辑已在上层完成）。"""
        try:
            deleted = delete_history(history_id, db=self._db)
        except Exception as exc:  # noqa: BLE001 - 契约要求不抛给主窗口
            QMessageBox.critical(self, "删除失败 | Delete Failed", str(exc))
            return False
        if not deleted:
            QMessageBox.information(self, "提示 | Notice", "记录不存在或已被删除 | Record not found")
        self.refresh()
        return deleted


if __name__ == "__main__":
    """单独预览：python -m gui.history"""
    import sys

    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    page = HistoryPage()
    page.resize(1100, 620)
    page.show()
    sys.exit(app.exec())
