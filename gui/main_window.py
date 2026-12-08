"""主窗口（成员 B 负责）。

- 左侧导航栏（QButtonGroup + setCheckable 实现互斥选中态）+ 右侧 QStackedWidget 页面容器
- 暴露 register_page(index, widget) 供成员 C/D/E 挂载自己的页面，无需改本文件
- 内置首页仪表盘（索引 0）与文件扫描页（索引 1），均属成员 B 职责
"""
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QPushButton,
    QLabel,
    QStackedWidget,
    QButtonGroup,
)

<<<<<<< Updated upstream
=======
from gui.dashboard import Dashboard
from gui.scan_page import ScanPage

>>>>>>> Stashed changes

class MainWindow(QMainWindow):
    #: 页面名称与索引对应关系，供成员 C/D/E 引用（如 MainWindow.PAGE_NAMES.index("规则管理 | Rules")）
    PAGE_NAMES = [
        "首页 | Dashboard",
        "文件扫描 | File Scan",
        "规则管理 | Rules",
        "整理预览 | Preview",
        "历史记录 | History",
    ]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Smart Organizer - 智能文件整理助手")
        self.resize(1100, 700)

        self.setStyleSheet(self._style())

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        main_layout.addWidget(self._build_sidebar())

        # 页面容器：先放占位页，再由 register_page 逐个替换
        self.pages = QStackedWidget()
        for name in self.PAGE_NAMES:
            self.pages.addWidget(self._make_placeholder(name))
        main_layout.addWidget(self.pages, 1)

        # 挂载成员 B 负责的页面
        self.dashboard = Dashboard()
        self.scan_page = ScanPage()
        self.register_page(0, self.dashboard)
        self.register_page(1, self.scan_page)

        # 扫描结果实时刷新首页统计（R6）
        self.scan_page.scan_finished.connect(self.dashboard.update_stats)

        # 默认选中首页
        self._nav_group.button(0).setChecked(True)
        self.pages.setCurrentIndex(0)

    # ------------------------------------------------------------------ #
    # 侧边导航
    # ------------------------------------------------------------------ #
    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sidebar.setFixedWidth(210)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 24, 14, 16)
        layout.setSpacing(6)

        title = QLabel("Smart Organizer")
<<<<<<< Updated upstream
        title.setStyleSheet("font-size: 20px; font-weight: bold;")
        sidebar_layout.addWidget(title)
=======
        title.setObjectName("app_title")
        layout.addWidget(title)
        layout.addSpacing(16)
>>>>>>> Stashed changes

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)

<<<<<<< Updated upstream
        page_names = [
            "首页 | Dashboard",
            "文件扫描 | File Scan",
            "规则管理 | Rules",
            "整理预览 | Preview",
            "历史记录 | History",
        ]

        for name in page_names:
            button = QPushButton(name)
            button.setMinimumHeight(45)

            page = QWidget()
            page_layout = QVBoxLayout(page)

            label = QLabel(name)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("font-size: 26px;")

            page_layout.addWidget(label)

            index = self.pages.addWidget(page)
=======
        for index, name in enumerate(self.PAGE_NAMES):
            button = QPushButton(name)
            button.setObjectName("nav_button")
            button.setCheckable(True)
            button.setMinimumHeight(44)
            button.setCursor(Qt.CursorShape.PointingHandCursor)

            self._nav_group.addButton(button, index)
>>>>>>> Stashed changes
            button.clicked.connect(
                lambda checked=False, i=index: self.pages.setCurrentIndex(i)
            )
            layout.addWidget(button)

        layout.addStretch()
        return sidebar

    # ------------------------------------------------------------------ #
    # 页面挂载接口（R5，契约由成员 A 定义）
    # ------------------------------------------------------------------ #
    def register_page(self, index: int, widget: QWidget) -> None:
        """把成员提供的页面组件挂载到指定索引，替换占位页。"""
        current = self.pages.currentWidget()
        old = self.pages.widget(index)

        if old is not None:
            self.pages.removeWidget(old)
        self.pages.insertWidget(index, widget)

<<<<<<< Updated upstream
        # 原来的浅色样式
        self.setStyleSheet("""
=======
        # removeWidget/insertWidget 会改变 currentIndex，这里恢复当前页
        if current is old:
            self.pages.setCurrentWidget(widget)
        elif current is not None:
            self.pages.setCurrentWidget(current)

        if old is not None:
            old.deleteLater()

    # ------------------------------------------------------------------ #
    # 样式 / 占位
    # ------------------------------------------------------------------ #
    @staticmethod
    def _make_placeholder(name: str) -> QWidget:
        page = QWidget()
        page.setObjectName("placeholder")
        page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        layout = QVBoxLayout(page)
        label = QLabel(name)
        label.setObjectName("placeholder_text")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)
        return page

    @staticmethod
    def _style() -> str:
        # 注意：不写带 background-color 的裸 QWidget 选择器，否则会命中所有
        # QLabel 画出深色矩形（见评审 R2）。
        return """
>>>>>>> Stashed changes
            QMainWindow {
                background-color: #f5f6fa;
            }
            QWidget {
                color: #252a34;
                font-family: "Microsoft YaHei", Arial;
                font-size: 14px;
            }
<<<<<<< Updated upstream
            QPushButton {
=======
            QWidget#sidebar {
>>>>>>> Stashed changes
                background-color: #ffffff;
                border-right: 1px solid #e5e9f2;
            }
            QLabel#app_title {
                font-size: 19px;
                font-weight: bold;
                color: #252a34;
                background: transparent;
            }
            QPushButton#nav_button {
                background-color: transparent;
                color: #555e6d;
                border: none;
                border-radius: 8px;
                text-align: left;
                padding-left: 14px;
                font-size: 14px;
            }
<<<<<<< Updated upstream
            QPushButton:hover {
                background-color: #e5e9f2;
=======
            QPushButton#nav_button:hover {
                background-color: #eef2f8;
>>>>>>> Stashed changes
            }
            QPushButton#nav_button:checked {
                background-color: #e8f1fd;
                color: #1d4ed8;
                font-weight: bold;
                border-left: 3px solid #3498db;
                padding-left: 11px;
            }
            QWidget#placeholder {
                background-color: #f5f6fa;
            }
            QLabel#placeholder_text {
                color: #9aa3b2;
                font-size: 22px;
                background: transparent;
            }
        """


if __name__ == "__main__":
    app = QApplication(sys.argv)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())
