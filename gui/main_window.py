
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


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Smart Organizer - 智能文件整理助手")
        self.resize(1200, 750)

        # Main layout / 主布局
        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Sidebar / 左侧导航栏
        sidebar = QWidget()
        sidebar.setFixedWidth(230)
        sidebar.setObjectName("sidebar")

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(15, 25, 15, 15)
        sidebar_layout.setSpacing(12)

        # Application title / 软件名称
        title = QLabel("Smart Organizer")
        title.setObjectName("app_title")

        subtitle = QLabel("智能文件整理助手\nSmart File Organizer")
        subtitle.setObjectName("app_subtitle")

        sidebar_layout.addWidget(title)
        sidebar_layout.addWidget(subtitle)
        sidebar_layout.addSpacing(25)

        # Page container / 页面容器
        self.pages = QStackedWidget()

        page_names = [
            "首页  |  Dashboard",
            "文件扫描  |  File Scan",
            "规则管理  |  Rule Management",
            "整理预览  |  Preview",
            "历史记录  |  History",
        ]

        self.nav_buttons = []

        for index, name in enumerate(page_names):
            button = QPushButton(name)
            button.setMinimumHeight(48)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setObjectName("nav_button")

            page = QWidget()
            page_layout = QVBoxLayout(page)

            label = QLabel(name)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet(
                "font-size: 24px; font-weight: bold;"
            )

            page_layout.addWidget(label)

            page_index = self.pages.addWidget(page)

            button.clicked.connect(
                lambda checked=False, i=page_index:
                self.switch_page(i)
            )

            sidebar_layout.addWidget(button)
            self.nav_buttons.append(button)

        sidebar_layout.addStretch()

        # Footer / 底部信息
        footer = QLabel("Smart Organizer v1.0")
        footer.setObjectName("footer")
        sidebar_layout.addWidget(footer)

        main_layout.addWidget(sidebar)
        main_layout.addWidget(self.pages)

        # Apply styles / 应用样式
        self.setStyleSheet("""
            QMainWindow {
                background-color: #111827;
            }

            QWidget {
                color: #F9FAFB;
                font-family: "Microsoft YaHei", Arial;
            }

            QWidget#sidebar {
                background-color: #1F2937;
                border-right: 1px solid #374151;
            }

            QLabel#app_title {
                font-size: 22px;
                font-weight: bold;
                color: #38BDF8;
            }

            QLabel#app_subtitle {
                font-size: 12px;
                color: #9CA3AF;
                margin-top: 5px;
            }

            QPushButton#nav_button {
                background-color: transparent;
                border: none;
                border-radius: 8px;
                text-align: left;
                padding-left: 12px;
                font-size: 13px;
                color: #D1D5DB;
            }

            QPushButton#nav_button:hover {
                background-color: #374151;
                color: white;
            }

            QLabel#footer {
                color: #6B7280;
                font-size: 11px;
            }

            QStackedWidget {
                background-color: #111827;
            }
        """)

        self.switch_page(0)

    def switch_page(self, index):
        """Switch between pages / 切换页面"""
        self.pages.setCurrentIndex(index)

        for i, button in enumerate(self.nav_buttons):
            if i == index:
                button.setStyleSheet("""
                    QPushButton {
                        background-color: #0C4A6E;
                        color: #7DD3FC;
                        border-left: 3px solid #38BDF8;
                        border-radius: 8px;
                        text-align: left;
                        padding-left: 12px;
                        font-weight: bold;
                    }
                """)
            else:
                button.setStyleSheet("")


if __name__ == "__main__":
    app = QApplication(sys.argv)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())
