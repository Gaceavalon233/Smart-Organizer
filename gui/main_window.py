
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

from gui.dashboard import Dashboard
from gui.scan_page import ScanPage
from gui.step_bar import StepBar
from gui.theme import apply_light_theme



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

        # 兜底：任何入口都强制浅色主题。
        # 系统处于深色模式时，QSS 管不到的 QTableWidget / QTextEdit 会画成黑块，
        # 必须在应用级设置 palette（详见 gui/theme.py）。
        apply_light_theme()

        self.setWindowTitle("Smart Organizer - 智能文件整理助手")
        self.resize(1200, 740)

        self.setStyleSheet(self._style())

        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        main_layout.addWidget(self._build_sidebar())

        # 右侧内容区：顶部固定步骤条 + 页面容器
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        self.step_bar = StepBar()
        self.step_bar.stepClicked.connect(self.go_page)
        content_layout.addWidget(self.step_bar)

        # 页面容器：先放占位页，再由 register_page 逐个替换
        self.pages = QStackedWidget()
        for name in self.PAGE_NAMES:
            self.pages.addWidget(self._make_placeholder(name))
        content_layout.addWidget(self.pages, 1)
        main_layout.addWidget(content, 1)

        # 挂载成员 B 负责的页面
        self.dashboard = Dashboard()
        self.scan_page = ScanPage()
        self.register_page(0, self.dashboard)
        self.register_page(1, self.scan_page)

        # 挂载成员 C 的规则页、成员 D 的历史页（A 负责集成，失败时保持占位）
        self._mount_team_pages()

        # 挂载成员 E 的预览页（索引 3）
        self._mount_preview_page()

        # 扫描结果实时刷新首页统计（R6），并驱动流程引导
        self.scan_page.scan_finished.connect(self.dashboard.update_stats)
        self.scan_page.scan_finished.connect(self._on_scan_finished)
        self.scan_page.next_requested.connect(lambda: self.go_page(2))

        # 默认选中首页
        self._nav_group.button(0).setChecked(True)
        self.pages.setCurrentIndex(0)
        self.step_bar.set_current_page(0)

    # ------------------------------------------------------------------ #
    # 团队页面挂载（A 集成 C / D 的交付物）
    # ------------------------------------------------------------------ #
    def _mount_team_pages(self) -> None:
        """挂载成员 C 的规则页（索引 2）与成员 D 的历史页（索引 4）。

        任一模块导入失败时（例如换机器没装 pydantic），对应页面保持占位，
        主程序照常启动——打包和演示不会因为一个可选依赖整体崩掉。
        """
        try:
            from smart_organizer import RulePanel

            self.rule_panel = RulePanel()
            self.register_page(2, self.rule_panel)
            self.rule_panel.nextRequested.connect(lambda: self.go_page(3))
            self.rule_panel.rulesChanged.connect(self._sync_rule_step)
            self._sync_rule_step()
        except Exception as exc:  # noqa: BLE001 - 兜底，避免可选依赖阻断启动
            print(f"[警告] 规则页加载失败，保持占位：{exc}", file=sys.stderr)

        try:
            from gui.history import HistoryPage

            self.history_page = HistoryPage()
            self.register_page(4, self.history_page)
        except Exception as exc:  # noqa: BLE001
            print(f"[警告] 历史页加载失败，保持占位：{exc}", file=sys.stderr)

    def _mount_preview_page(self) -> None:
        """挂载成员 E 的预览页（索引 3），并把它和规则页、历史页接起来。

        两个方向的数据流：

        - 规则页 → 预览页：把 ``export_yaml`` 作为取数回调传过去，
          用户点「从规则管理加载」时现取最新规则，不用主窗口搬运文本。
        - 预览页 → 历史页：执行完发 ``execute_finished``，历史页 reload 一次，
          不用用户手动切过去再点刷新。
        """
        try:
            from gui.preview_page import PreviewPage

            self.preview_page = PreviewPage()
            self.register_page(3, self.preview_page)
        except Exception as exc:  # noqa: BLE001 - 兜底，避免导入失败阻断启动
            print(f"[警告] 预览页加载失败，保持占位：{exc}", file=sys.stderr)
            return

        rule_panel = getattr(self, "rule_panel", None)
        if rule_panel is not None:
            self.preview_page.set_rule_provider(
                rule_panel.export_yaml,
                "规则管理 | Rules",
            )

        history_page = getattr(self, "history_page", None)
        if history_page is not None:
            # 执行成功：历史页自动刷新
            self.preview_page.execute_finished.connect(
                lambda _result: history_page.refresh()
            )
        # 执行成功：步骤条「预览」打勾（流程到此结束；历史是可选查看）
        self.preview_page.execute_finished.connect(self._on_execute_finished)

        # 预览/无命中/失败时的页面引导
        self.preview_page.preview_finished.connect(
            lambda actions: self.step_bar.set_done(2, bool(actions))
        )
        self.preview_page.goto_page.connect(self.go_page)

    # ------------------------------------------------------------------ #
    # 流程引导
    # ------------------------------------------------------------------ #
    def go_page(self, index: int) -> None:
        """切到指定页面，同时同步侧栏选中态与步骤条高亮。"""
        if not (0 <= index < self.pages.count()):
            return
        self.pages.setCurrentIndex(index)
        button = self._nav_group.button(index)
        if button is not None:
            button.setChecked(True)
        self.step_bar.set_current_page(index)

    def _on_scan_finished(self, files: list, folder: str, _scan_time: str) -> None:
        """扫描完成：步骤条打勾、目录预填规则页、把文件列表交给 AI 推荐。"""
        self.step_bar.set_done(0, True)
        rule_panel = getattr(self, "rule_panel", None)
        if rule_panel is None:
            return
        try:
            rule_panel.prefill_location(folder)
        except Exception as exc:  # noqa: BLE001 - 预填失败不影响扫描结果
            print(f"[警告] 扫描目录预填规则页失败：{exc}", file=sys.stderr)
        try:
            rule_panel.set_scan_context(files, folder)
        except Exception as exc:  # noqa: BLE001 - AI 数据源失败不影响其他功能
            print(f"[警告] 扫描结果同步 AI 推荐失败：{exc}", file=sys.stderr)

    def _sync_rule_step(self) -> None:
        rule_panel = getattr(self, "rule_panel", None)
        if rule_panel is None:
            return
        self.step_bar.set_done(1, bool(rule_panel.rules()))

    def _on_execute_finished(self, _result: object) -> None:
        self.step_bar.set_done(2, True)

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
        title.setObjectName("app_title")
        layout.addWidget(title)
        layout.addSpacing(16)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)

        for index, name in enumerate(self.PAGE_NAMES):
            button = QPushButton(name)
            button.setObjectName("nav_button")
            button.setCheckable(True)
            button.setMinimumHeight(44)
            button.setCursor(Qt.CursorShape.PointingHandCursor)

            self._nav_group.addButton(button, index)
            button.clicked.connect(
                lambda checked=False, i=index:
                self.go_page(i)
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
            QMainWindow {
                background-color: #f5f6fa;
            }

            QWidget {
                color: #252a34;
                font-family: "Microsoft YaHei", Arial;
                font-size: 14px;
            }
            QWidget#sidebar {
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
            QPushButton#nav_button:hover {
                background-color: #eef2f8;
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
