from pathlib import Path

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFileDialog,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
)
from PySide6.QtCore import Qt

# 导入 A 组员提供的核心扫描接口
from core import scan_folder


class FileScan(QWidget):
    def __init__(self):
        super().__init__()

        self.selected_folder = ""
        self.scanned_files = []

        self.setStyleSheet("""
            QWidget {
                background-color: #f5f6fa;
                color: #252a34;
                font-family: "Microsoft YaHei", Arial;
            }

            QLabel#title {
                font-size: 26px;
                font-weight: bold;
            }

            QLabel#subtitle {
                color: #7f8795;
                font-size: 13px;
            }

            QPushButton {
                background-color: #ffffff;
                border: 1px solid #e5e9f2;
                border-radius: 8px;
                padding: 10px 18px;
                font-size: 14px;
            }

            QPushButton:hover {
                background-color: #e5e9f2;
            }

            QPushButton#primary {
                background-color: #3498db;
                color: white;
                border: none;
            }

            QPushButton#primary:hover {
                background-color: #2980b9;
            }

            QTableWidget {
                background-color: white;
                border: 1px solid #e5e9f2;
                border-radius: 8px;
                gridline-color: #edf0f5;
                font-size: 13px;
            }

            QHeaderView::section {
                background-color: #f0f2f7;
                padding: 10px;
                border: none;
                font-weight: bold;
            }
        """)

        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(30, 25, 30, 25)
        main_layout.setSpacing(18)

        # 页面标题
        title = QLabel("文件扫描 | File Scan")
        title.setObjectName("title")

        subtitle = QLabel(
            "选择文件夹，查看其中的文件信息"
            " | Select a folder to view its files"
        )
        subtitle.setObjectName("subtitle")

        main_layout.addWidget(title)
        main_layout.addWidget(subtitle)

        # 文件夹选择区域
        folder_layout = QHBoxLayout()

        self.folder_label = QLabel(
            "尚未选择文件夹 | No folder selected"
        )
        self.folder_label.setStyleSheet("""
            QLabel {
                background-color: white;
                border: 1px solid #e5e9f2;
                border-radius: 8px;
                padding: 12px;
                color: #7f8795;
            }
        """)

        self.select_button = QPushButton(
            "选择文件夹 | Select Folder"
        )
        self.select_button.clicked.connect(self.select_folder)

        self.scan_button = QPushButton(
            "开始扫描 | Start Scan"
        )
        self.scan_button.setObjectName("primary")
        self.scan_button.clicked.connect(self.start_scan)

        folder_layout.addWidget(self.folder_label, 1)
        folder_layout.addWidget(self.select_button)
        folder_layout.addWidget(self.scan_button)

        main_layout.addLayout(folder_layout)

        # 文件统计
        self.count_label = QLabel(
            "文件总数：0 | Total Files: 0"
        )
        self.count_label.setStyleSheet("""
            QLabel {
                font-size: 16px;
                font-weight: bold;
                padding: 8px 0;
            }
        """)

        main_layout.addWidget(self.count_label)

        # 文件列表
        self.table = QTableWidget()
        self.table.setColumnCount(4)

        self.table.setHorizontalHeaderLabels([
            "文件名称 | File Name",
            "文件类型 | File Type",
            "文件大小 | File Size",
            "修改时间 | Modified Time",
        ])

        self.table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        self.table.setEditTriggers(
            QTableWidget.EditTrigger.NoEditTriggers
        )

        self.table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )

        self.table.setAlternatingRowColors(True)

        main_layout.addWidget(self.table)

        # 状态提示
        self.status_label = QLabel(
            "请选择文件夹并开始扫描"
            " | Select a folder and start scanning"
        )
        self.status_label.setObjectName("subtitle")

        main_layout.addWidget(self.status_label)

    def select_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "选择文件夹 | Select Folder"
        )

        if folder:
            self.selected_folder = folder
            self.folder_label.setText(folder)

            self.status_label.setText(
                "文件夹已选择 | Folder selected"
            )

    def start_scan(self):
        if not self.selected_folder:
            self.status_label.setText(
                "请先选择文件夹 | Please select a folder first"
            )
            return

        self.scan_button.setEnabled(False)
        self.status_label.setText(
            "正在扫描，请稍候... | Scanning, please wait..."
        )

        self.table.setRowCount(0)

        try:
            # 调用 A 组员提供的真实扫描接口
            self.scanned_files = scan_folder(
                folder=Path(self.selected_folder),
                recursive=True,
            )

            # 更新文件数量
            total = len(self.scanned_files)

            self.count_label.setText(
                f"文件总数：{total} | Total Files: {total}"
            )

            # 将扫描结果显示到表格
            self.table.setRowCount(total)

            for row, file_info in enumerate(self.scanned_files):

                # 文件名称
                file_name = file_info.path.name

                # 文件分类和扩展名
                file_type = (
                    f"{file_info.category} "
                    f"({file_info.extension or '无扩展名'})"
                )

                # 文件大小
                size = self.format_size(file_info.size)

                # 修改时间
                modified = file_info.modified.strftime(
                    "%Y-%m-%d %H:%M:%S"
                )

                values = [
                    file_name,
                    file_type,
                    size,
                    modified,
                ]

                for column, value in enumerate(values):
                    item = QTableWidgetItem(str(value))

                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignVCenter
                        | Qt.AlignmentFlag.AlignLeft
                    )

                    self.table.setItem(row, column, item)

            self.status_label.setText(
                f"扫描完成！共找到 {total} 个文件"
                f" | Scan completed! Found {total} files"
            )

        except Exception as exc:
            self.status_label.setText(
                f"扫描失败 | Scan failed: {exc}"
            )

        finally:
            self.scan_button.setEnabled(True)

    @staticmethod
    def format_size(size):
        """将 Byte 转换为易读的文件大小"""
        if size < 1024:
            return f"{size} B"

        if size < 1024 ** 2:
            return f"{size / 1024:.2f} KB"

        if size < 1024 ** 3:
            return f"{size / (1024 ** 2):.2f} MB"

        return f"{size / (1024 ** 3):.2f} GB"
