"""首页仪表盘（成员 B 负责）。

只调用 core 暴露的便利函数，不直接 import organize。
统计数字来自 core.scan_folder 的扫描结果，通过 update_stats() 动态渲染，
不再使用硬编码字符串。
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QFrame,
    QProgressBar,
)

from core import summarize
from core.models import FileInfo

# 四张统计卡片：(标题, 说明, 对应的 FileInfo.category；None 表示"文件总数"特例)
_CARDS: list[tuple[str, str, str | None]] = [
    ("文件总数", "当前扫描文件 | Scanned files", None),
    ("图片", "JPG / PNG / GIF", "图片"),
    ("文档", "PDF / DOCX / TXT", "文档"),
    ("音视频", "MP4 / MP3 / MOV", "音视频"),
]


class Dashboard(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("dashboard")
        # QWidget 子类默认不绘制样式表背景，必须显式打开（修复背景色不生效的缺陷）
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

<<<<<<< Updated upstream
        self.setStyleSheet("""
            QWidget {
                background-color: #111827;
                color: #F9FAFB;
=======
        # 动态更新的控件引用
        self._card_values: dict[str, QLabel] = {}
        self._type_layout: QVBoxLayout | None = None
        self._history_rows: QVBoxLayout | None = None

        self.setStyleSheet(self._style())
        self._init_ui()
        self.update_stats([])        # 初始为空状态
        self.set_records(None)       # 历史记录初始空态（后续由成员 D 接入）

    # ------------------------------------------------------------------ #
    # 样式（精确选择器，避免裸 QWidget 全局命中 QLabel）
    # ------------------------------------------------------------------ #
    @staticmethod
    def _style() -> str:
        return """
            Dashboard {
                background-color: #f5f6fa;
            }
            QLabel {
                background: transparent;
                color: #252a34;
>>>>>>> Stashed changes
                font-family: "Microsoft YaHei", Arial;
            }
            QLabel#title {
                font-size: 24px;
                font-weight: bold;
            }
            QLabel#subtitle {
                color: #9CA3AF;
                font-size: 13px;
            }
<<<<<<< Updated upstream

            QFrame#card {
                background-color: #1F2937;
                border: 1px solid #374151;
                border-radius: 12px;
=======
            QLabel#section_title {
                font-size: 16px;
                font-weight: bold;
>>>>>>> Stashed changes
            }
            QLabel#card_title {
                color: #9CA3AF;
                font-size: 13px;
            }
            QLabel#card_value {
                font-size: 28px;
                font-weight: bold;
                color: #38BDF8;
            }
            QLabel#empty {
                color: #9aa3b2;
                font-size: 13px;
            }
            QLabel#record {
                color: #555e6d;
                background-color: #f5f6fa;
                border-radius: 8px;
                padding: 10px;
                font-size: 12px;
            }
            QFrame#card {
                background-color: #ffffff;
                border: 1px solid #e5e9f2;
                border-radius: 10px;
            }
            QProgressBar {
                background-color: #374151;
                border: none;
                border-radius: 4px;
                height: 8px;
            }
            QProgressBar::chunk {
                background-color: #38BDF8;
                border-radius: 4px;
            }
        """

    # ------------------------------------------------------------------ #
    # 界面构建
    # ------------------------------------------------------------------ #
    def _init_ui(self) -> None:
        main = QVBoxLayout(self)
        main.setContentsMargins(28, 24, 28, 24)
        main.setSpacing(18)

<<<<<<< Updated upstream
    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(30, 25, 30, 25)
        main_layout.setSpacing(22)

        # Page title / 页面标题
        title = QLabel("欢迎使用 Smart Organizer | Welcome to Smart Organizer")
=======
        title = QLabel("欢迎使用 Smart Organizer | Welcome")
>>>>>>> Stashed changes
        title.setObjectName("title")

        subtitle = QLabel(
            "智能管理文件，让你的电脑更加整洁"
            " | Organize your files, keep your computer tidy"
        )
        subtitle.setObjectName("subtitle")

        main.addWidget(title)
        main.addWidget(subtitle)

        # Statistics cards / 统计卡片
        cards_layout = QGridLayout()
        cards_layout.setSpacing(14)

        for col, (name, desc, _category) in enumerate(_CARDS):
            frame, value_label = self._make_card(name, desc)
            self._card_values[name] = value_label
            cards_layout.addWidget(frame, 0, col)

        main.addLayout(cards_layout)

<<<<<<< Updated upstream
            ("文档文件 | Documents", "428",
             "PDF / DOCX / TXT"),

            ("视频文件 | Videos", "86",
             "MP4 / MOV / AVI"),
        ]

        for i, (name, value, description) in enumerate(cards):
            card = self.create_card(name, value, description)
            cards_layout.addWidget(card, 0, i)

        main_layout.addLayout(cards_layout)

        # Bottom content area / 下方内容区域
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(15)
=======
        # 下方两栏：类型分布 + 最近整理记录
        bottom = QHBoxLayout()
        bottom.setSpacing(14)
>>>>>>> Stashed changes

        # File type distribution / 文件类型分布
        type_card = QFrame()
        type_card.setObjectName("card")
<<<<<<< Updated upstream

        type_layout = QVBoxLayout(type_card)
        type_layout.setContentsMargins(20, 20, 20, 20)
        type_layout.setSpacing(12)

        type_title = QLabel("文件类型分布 | File Type Distribution")
        type_title.setObjectName("section_title")

        type_layout.addWidget(type_title)

        file_types = [
            ("图片 | Images", 356, 28),
            ("文档 | Documents", 428, 33),
            ("视频 | Videos", 86, 7),
            ("其他 | Others", 416, 32),
        ]

        for name, count, percentage in file_types:
            row = QHBoxLayout()

            label = QLabel(name)
            number = QLabel(str(count))

            row.addWidget(label)
            row.addStretch()
            row.addWidget(number)

            progress = QProgressBar()
            progress.setRange(0, 100)
            progress.setValue(percentage)
            progress.setTextVisible(False)

            type_layout.addLayout(row)
            type_layout.addWidget(progress)

        bottom_layout.addWidget(type_card, 1)
=======
        self._type_layout = QVBoxLayout(type_card)
        self._type_layout.setContentsMargins(18, 16, 18, 16)
        self._type_layout.setSpacing(10)
        bottom.addWidget(type_card, 1)
>>>>>>> Stashed changes

        # Recent organization history / 最近整理记录
        history_card = QFrame()
        history_card.setObjectName("card")
        history_layout = QVBoxLayout(history_card)
        history_layout.setContentsMargins(18, 16, 18, 16)
        history_layout.setSpacing(10)

        history_title = QLabel("最近整理记录 | Recent Activity")
        history_title.setObjectName("section_title")
        history_layout.addWidget(history_title)

<<<<<<< Updated upstream
        records = [
            ("下载文件夹整理 | Downloads Organization",
             "今天 10:30 | Today 10:30", "已完成 | Completed"),

            ("图片分类整理 | Image Organization",
             "昨天 15:20 | Yesterday 15:20", "已完成 | Completed"),

            ("文档整理 | Document Organization",
             "昨天 09:15 | Yesterday 09:15", "已完成 | Completed"),
        ]
=======
        self._history_rows = QVBoxLayout()
        self._history_rows.setSpacing(8)
        history_layout.addLayout(self._history_rows)
>>>>>>> Stashed changes

        bottom.addWidget(history_card, 1)
        main.addLayout(bottom, 1)
        main.addStretch()

<<<<<<< Updated upstream
            record.setStyleSheet("""
                QLabel {
                    color: #D1D5DB;
                    background-color: #273449;
                    border-radius: 8px;
                    padding: 12px;
                    font-size: 12px;
                }
            """)

            record.setWordWrap(True)
            history_layout.addWidget(record)

        history_layout.addStretch()

        bottom_layout.addWidget(history_card, 1)

        main_layout.addLayout(bottom_layout)
        main_layout.addStretch()

    def create_card(self, name, value, description):
=======
    def _make_card(self, name: str, desc: str) -> tuple[QFrame, QLabel]:
>>>>>>> Stashed changes
        card = QFrame()
        card.setObjectName("card")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(8)

        title = QLabel(name)
        title.setObjectName("card_title")

        value = QLabel("0")
        value.setObjectName("card_value")

        description = QLabel(desc)
        description.setObjectName("subtitle")
        description.setWordWrap(True)

        layout.addWidget(title)
        layout.addWidget(value)
        layout.addWidget(description)

        return card, value

    # ------------------------------------------------------------------ #
    # 数据更新
    # ------------------------------------------------------------------ #
    def update_stats(self, files: list[FileInfo]) -> None:
        """根据扫描结果刷新统计卡片与类型分布。

        Args:
            files: core.scan_folder 返回的 FileInfo 列表。
        """
        total = len(files)
        by_type = summarize(files)  # {category: {"count": int, "size": int}}

        self._card_values["文件总数"].setText(f"{total:,}")
        for name, _desc, category in _CARDS:
            if category is None:
                continue
            count = by_type.get(category, {}).get("count", 0)
            self._card_values[name].setText(f"{count:,}")

        self._rebuild_type_distribution(total, by_type)

    def _rebuild_type_distribution(
        self, total: int, by_type: dict[str, dict[str, int]]
    ) -> None:
        # 清空，但保留标题以外的旧行；标题放回最前面
        self._clear_layout(self._type_layout)

        title = QLabel("文件类型分布 | File Type Distribution")
        title.setObjectName("section_title")
        self._type_layout.addWidget(title)

        if total == 0:
            empty = QLabel("尚未扫描 | 请到「文件扫描」页选择目录")
            empty.setObjectName("empty")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._type_layout.addWidget(empty)
            self._type_layout.addStretch()
            return

        # 按数量降序展示所有分类
        for category, bucket in sorted(
            by_type.items(), key=lambda kv: kv[1]["count"], reverse=True
        ):
            count = bucket["count"]
            pct = round(count / total * 100)

            row = QHBoxLayout()
            name_label = QLabel(category)
            name_label.setObjectName("subtitle")
            count_label = QLabel(str(count))
            count_label.setObjectName("subtitle")

            row.addWidget(name_label)
            row.addStretch()
            row.addWidget(count_label)

            progress = QProgressBar()
            progress.setRange(0, 100)
            progress.setValue(pct)
            progress.setTextVisible(False)

            self._type_layout.addLayout(row)
            self._type_layout.addWidget(progress)

        self._type_layout.addStretch()

    def set_records(self, records: list[tuple[str, str, str]] | None) -> None:
        """填充最近整理记录（历史页由成员 D 接入后调用）。

        Args:
            records: [(标题, 时间, 状态), ...]；为空或 None 时显示空态提示。
        """
        self._clear_layout(self._history_rows)

        if not records:
            empty = QLabel("暂无整理记录 | No records yet")
            empty.setObjectName("empty")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._history_rows.addWidget(empty)
            self._history_rows.addStretch()
            return

        for name, time, status in records:
            pill = QLabel(f"{name}\n{time}\n{status}")
            pill.setObjectName("record")
            pill.setWordWrap(True)
            self._history_rows.addWidget(pill)

        self._history_rows.addStretch()

    @staticmethod
    def _clear_layout(layout) -> None:
        """递归清空一个 layout 里的所有控件与子 layout。"""
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            else:
                child = item.layout()
                if child is not None:
                    Dashboard._clear_layout(child)
