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
    QLabel,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.history_service import delete_history, get_history, get_history_detail
from database.db_manager import DbManager, get_db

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
    """历史记录页：左侧执行历史列表，右侧日志 + 操作明细。"""

    def __init__(self, db_path: str | Path | None = None) -> None:
        super().__init__()
        # db_path 为 None 时用默认数据库（%APPDATA%\\SmartOrganizer\\smartorganizer.db）
        self._db: DbManager = DbManager(db_path) if db_path else get_db()
        self._current_id: int | None = None
        self._build_ui()
        self.refresh()

    # ---------- 界面搭建 --------------------------------------------------

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)

        # 顶部工具栏：标题 + 规则筛选 + 刷新 / 删除
        top = QHBoxLayout()
        title = QLabel("历史记录")
        title.setObjectName("pageTitle")
        top.addWidget(title)
        top.addStretch()

        top.addWidget(QLabel("规则:"))
        self.rule_filter = QComboBox()
        self.rule_filter.setMinimumWidth(180)
        self.rule_filter.currentIndexChanged.connect(self._on_filter_changed)
        top.addWidget(self.rule_filter)

        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self.refresh)
        top.addWidget(refresh_btn)

        delete_btn = QPushButton("删除选中记录")
        delete_btn.clicked.connect(self._on_delete_clicked)
        top.addWidget(delete_btn)
        root.addLayout(top)

        splitter = QSplitter(Qt.Horizontal)

        # 左侧：执行历史列表
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["时间", "规则", "总数", "成功", "失败", "任务ID"]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self._on_row_selected)
        splitter.addWidget(self.table)

        # 右侧：执行日志 + 操作明细
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)

        right_layout.addWidget(QLabel("执行日志"))
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        right_layout.addWidget(self.log_view, 1)

        right_layout.addWidget(QLabel("文件操作明细"))
        self.items_table = QTableWidget(0, 5)
        self.items_table.setHorizontalHeaderLabels(
            ["源路径", "目标路径", "动作", "状态", "说明"]
        )
        self.items_table.setEditTriggers(QTableWidget.NoEditTriggers)
        right_layout.addWidget(self.items_table, 1)

        splitter.addWidget(right)
        splitter.setSizes([520, 620])
        root.addWidget(splitter)

        self.empty_label = QLabel("暂无历史记录 —— 完成一次整理后会自动保存到这里")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setVisible(False)
        root.addWidget(self.empty_label)

    # ---------- 数据加载 --------------------------------------------------

    def refresh(self) -> None:
        """重新加载规则筛选器和历史列表（按钮 / 初始化 / 外部唤醒都可调）。"""
        self._reload_rule_filter()

        rows = get_history(rule_id=self._selected_rule_id(), db=self._db)
        self.table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            values = [
                _fmt_time(row["started_at"]),
                row["rule_name"] or "-",
                str(row["total"]),
                str(row["success_count"]),
                str(row["failed_count"]),
                row["task_id"],
            ]
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                if col in (1, 5):  # 规则名 / 任务ID 颜色淡一点
                    item.setForeground(QColor("#9CA3AF"))
                self.table.setItem(row_index, col, item)
            self.table.item(row_index, 0).setData(Qt.UserRole, row["id"])

        self.empty_label.setVisible(len(rows) == 0)
        self._clear_detail()

    def _reload_rule_filter(self) -> None:
        """重建规则下拉框：全部规则 + 每一条规则。"""
        previous = self._selected_rule_id()
        self.rule_filter.blockSignals(True)
        self.rule_filter.clear()
        self.rule_filter.addItem("全部规则", None)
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
        self.log_view.clear()
        self.items_table.setRowCount(0)

    # ---------- 交互 ------------------------------------------------------

    def _on_filter_changed(self, _index: int) -> None:
        self.refresh()

    def _on_row_selected(self) -> None:
        """选中一行 → 右侧加载该次执行的日志和操作明细。"""
        selected = self.table.selectedItems()
        if not selected:
            return
        row_index = selected[0].row()
        id_item = self.table.item(row_index, 0)
        history_id = id_item.data(Qt.UserRole)
        if history_id is None:
            return
        self._current_id = history_id

        detail = get_history_detail(history_id, db=self._db)
        if detail is None:  # 记录刚被删掉等极端情况
            self._clear_detail()
            return

        self.log_view.setPlainText(detail["log"] or "（无日志）")

        items = detail["items"]
        self.items_table.setRowCount(len(items))
        for row_index, item in enumerate(items):
            values = [
                item["source_path"],
                item["destination_path"] or "→ 回收站",
                item["action"],
                item["status"],
                item["message"],
            ]
            for col, text in enumerate(values):
                cell = QTableWidgetItem(text)
                if col == 3:  # 状态列着色
                    cell.setForeground(
                        _STATUS_COLORS.get(item["status"], QColor("#6B7280"))
                    )
                self.items_table.setItem(row_index, col, cell)

    def _on_delete_clicked(self) -> None:
        """删除选中记录：先弹确认框，用户确认后才删。"""
        if self._current_id is None:
            QMessageBox.information(self, "提示", "请先选择一条历史记录")
            return
        answer = QMessageBox.question(
            self,
            "确认删除",
            "确定删除这条执行历史吗？其操作明细将一并删除，且无法恢复。",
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
            QMessageBox.critical(self, "删除失败", str(exc))
            return False
        if not deleted:
            QMessageBox.information(self, "提示", "记录不存在或已被删除")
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
