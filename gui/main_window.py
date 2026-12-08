
import sys

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QPushButton,
    QLabel,
    QStackedWidget,
)
from PySide6.QtCore import Qt

from gui.dashboard import Dashboard


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Smart Organizer - 智能文件整理助手")
        self.resize(1100, 700)

        # 主布局
        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 左侧导航栏
        sidebar = QWidget()
        sidebar.setFixedWidth(210)

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(15, 25, 15, 15)

        title = QLabel("Smart Organizer")
        title.setStyleSheet(
            "font-size: 20px; font-weight: bold;"
        )
        sidebar_layout.addWidget(title)

        # 页面容器
        self.pages = QStackedWidget()

        page_names = [
            "首页 | Dashboard",
            "文件扫描 | File Scan",
            "规则管理 | Rules",
            "整理预览 | Preview",
            "历史记录 | History",
        ]

        for index, name in enumerate(page_names):
            button = QPushButton(name)
            button.setMinimumHeight(45)

            # 第一个页面使用真正的 Dashboard
            if index == 0:
                page = Dashboard()

            # 其他页面暂时使用占位页面
            else:
                page = QWidget()
                page_layout = QVBoxLayout(page)

                label = QLabel(name)
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label.setStyleSheet("font-size: 26px;")

                page_layout.addWidget(label)

            page_index = self.pages.addWidget(page)

            button.clicked.connect(
                lambda checked=False, i=page_index:
                self.pages.setCurrentIndex(i)
            )

            sidebar_layout.addWidget(button)

        sidebar_layout.addStretch()

        main_layout.addWidget(sidebar)
        main_layout.addWidget(self.pages)

        # 浅色主题
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f6fa;
            }

            QWidget {
                color: #252a34;
                font-family: Microsoft YaHei;
            }

            QPushButton {
                background-color: #ffffff;
                border: none;
                border-radius: 8px;
                text-align: left;
                padding-left: 15px;
                font-size: 15px;
            }

            QPushButton:hover {
                background-color: #e5e9f2;
            }
        """)


if __name__ == "__main__":
    app = QApplication(sys.argv)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())
