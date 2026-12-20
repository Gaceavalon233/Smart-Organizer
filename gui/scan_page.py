
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QCheckBox,
    QTableWidget,
    QTableWidgetItem,
    QAbstractItemView,
    QHeaderView,
)

from core import scan_folder
from core.models import FileInfo
from gui.folder_picker import pick_folder

#: 文件分类的中英显示（数据层仍用中文）
_CATEGORY_BI = {
    "图片": "图片 | Image",
    "文档": "文档 | Doc",
    "音视频": "音视频 | Media",
    "压缩包": "压缩包 | Archive",
    "代码": "代码 | Code",
    "程序": "程序 | App",
    "其他": "其他 | Other",
}


def format_size(num_bytes: int) -> str:
    """字节数 → 人类可读字符串（B/KB/MB/GB/TB）。"""
    value = float(num_bytes)

    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"

        value /= 1024

    return f"{num_bytes} B"


class ScanThread(QThread):
    """后台扫描线程：run() 里调 scan_folder，结果经信号回传。"""

    result_ready = Signal(list)
    failed = Signal(str)

    def __init__(self, folder: Path, recursive: bool, parent=None):
        super().__init__(parent)
        self._folder = folder
        self._recursive = recursive

    def run(self) -> None:
        try:
            files = scan_folder(
                self._folder,
                recursive=self._recursive
            )
            self.result_ready.emit(files)

        except Exception as exc:
            self.failed.emit(str(exc))


class ScanPage(QWidget):
    """文件扫描页：选目录 → 扫描 → 表格展示结果。"""

    # 扫描完成后传递三个参数：
    # 1. files：扫描到的文件列表
    # 2. folder：扫描目录
    # 3. scan_time：扫描完成时间
    scan_finished = Signal(list, str, str)
    #: 用户点「下一步：建规则」时发出，主窗口负责切页
    next_requested = Signal()

    _COLUMNS = [
    "文件名 | File Name",
    "文件类型 | Type",
    "文件大小 | Size",
    "修改时间 | Modified",
    "所在目录 | Location",
    ]   

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)

        self.setObjectName("scan_page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        self._thread: ScanThread | None = None

        # 保存本次扫描的目录
        self._scanning_folder = ""

        self.setStyleSheet(self._style())
        self._init_ui()

    @staticmethod
    def _style() -> str:
        return """
            ScanPage {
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
            QLineEdit {
                background-color: #ffffff;
                border: 1px solid #d9dee8;
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 14px;
                color: #252a34;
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
            QPushButton#primary {
                background-color: #3498db;
                border: none;
                color: #ffffff;
                font-weight: bold;
            }
            QPushButton#primary:hover {
                background-color: #2f86c4;
            }
            QPushButton#primary:disabled {
                background-color: #a8cce8;
            }
            QCheckBox {
                font-size: 14px;
                color: #252a34;
                background: transparent;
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
        """

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        # 页面标题
        title = QLabel("文件扫描 | File Scan")
        title.setObjectName("page_title")
        layout.addWidget(title)

        # 目录选择
        dir_row = QHBoxLayout()

        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText("选择文件夹 | Select Folder")
        self.dir_edit.setClearButtonEnabled(True)

        browse_btn = QPushButton("浏览 | Browse")
        browse_btn.clicked.connect(self._choose_dir)

        dir_row.addWidget(self.dir_edit, 1)
        dir_row.addWidget(browse_btn)

        layout.addLayout(dir_row)

        # 扫描控制
        ctrl_row = QHBoxLayout()
        self.recursive_check = QCheckBox(
    "扫描子文件夹 | Include Subfolders"
)
        self.recursive_check.setChecked(True)

        self.scan_btn = QPushButton(
    "开始扫描 | Start Scan"
)
        self.scan_btn.setObjectName("primary")
        self.scan_btn.clicked.connect(self._start_scan)

        ctrl_row.addWidget(self.recursive_check)
        ctrl_row.addStretch()
        ctrl_row.addWidget(self.scan_btn)

        layout.addLayout(ctrl_row)

        # 状态提示 + 下一步引导
        status_row = QHBoxLayout()
        self.status_label = QLabel(
    "请选择目录 | Please select a folder"
)
        self.status_label.setObjectName("status")
        status_row.addWidget(self.status_label, 1)
        self.next_btn = QPushButton("下一步：建规则 → | Next: Rules")
        self.next_btn.setVisible(False)
        self.next_btn.clicked.connect(lambda: self.next_requested.emit())
        status_row.addWidget(self.next_btn)
        layout.addLayout(status_row)

        # 结果表格
        self.table = QTableWidget(0, len(self._COLUMNS))
        self.table.setHorizontalHeaderLabels(self._COLUMNS)

        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)

        header = self.table.horizontalHeader()

        header.setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )

        header.setSectionResizeMode(
            0,
            QHeaderView.ResizeMode.Stretch
        )

        header.setSectionResizeMode(
            4,
            QHeaderView.ResizeMode.Stretch
        )

        for col in (1, 2, 3):
            header.setSectionResizeMode(
                col,
                QHeaderView.ResizeMode.ResizeToContents
            )

        layout.addWidget(self.table, 1)

    # --------------------------------------------------
    # 交互
    # --------------------------------------------------

    def _choose_dir(self) -> None:
        start = self.dir_edit.text().strip() or str(Path.home())

        folder = pick_folder(
            self,
            "选择扫描目录 | Choose Folder",
            start,
        )

        if folder:
            self.dir_edit.setText(folder)

    def _start_scan(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return

        folder = self.dir_edit.text().strip()

        if not folder:
            self.status_label.setText("请先选择目录 | Please select a folder first")
            return

        # 保存本次扫描路径
        self._scanning_folder = folder

        # 清空旧结果
        self.table.setRowCount(0)
        self.next_btn.setVisible(False)

        self.scan_btn.setEnabled(False)
        self.status_label.setText(
    "正在扫描 | Scanning..."
)

        # 创建后台扫描线程
        self._thread = ScanThread(
            Path(folder),
            self.recursive_check.isChecked(),
            self
        )

        self._thread.result_ready.connect(self._on_result)
        self._thread.failed.connect(self._on_failed)
        self._thread.finished.connect(self._on_finished)

        self._thread.start()

    # --------------------------------------------------
    # 后台线程回调（均运行在主线程）
    # --------------------------------------------------

    def _on_result(self, files: list[FileInfo]) -> None:
        # 更新表格
        self.table.setRowCount(0)
        self.table.setRowCount(len(files))

        for row, info in enumerate(files):
            # 文件名
            name_item = QTableWidgetItem(info.path.name)
            name_item.setToolTip(str(info.path))

            # 文件类型
            type_item = QTableWidgetItem(_CATEGORY_BI.get(info.category, info.category))
            type_item.setToolTip(info.extension)

            # 文件大小
            size_item = QTableWidgetItem(format_size(info.size))
            size_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight
                | Qt.AlignmentFlag.AlignVCenter
            )

            # 修改时间
            time_item = QTableWidgetItem(
                info.modified.strftime("%Y-%m-%d %H:%M")
            )

            # 所在目录
            dir_item = QTableWidgetItem(str(info.path.parent))
            dir_item.setToolTip(str(info.path.parent))

            # 写入表格
            for col, item in enumerate(
                (
                    name_item,
                    type_item,
                    size_item,
                    time_item,
                    dir_item
                )
            ):
                self.table.setItem(row, col, item)

        self.status_label.setText(f"扫描完成：共 {len(files)} 个文件 | Scan done: {len(files)} file(s)")
        self.next_btn.setVisible(True)
        # Signal 声明了 (list, str, str) 三个参数，必须一次全传。
        # 只 emit(files) 会抛 TypeError，首页统计/扫描路径/扫描时间全都刷不出来。
        self.scan_finished.emit(
            files,
            self._scanning_folder,
            datetime.now().strftime("%Y-%m-%d %H:%M"),
        )

    def _on_failed(self, message: str) -> None:
        self.status_label.setText(f"扫描失败 | Scan failed: {message}")

    def _on_finished(self) -> None:
        self.scan_btn.setEnabled(True)

        if self._thread is not None:
            self._thread.deleteLater()
            self._thread = None
