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

# 统计卡片：(标题, 说明, 对应的 FileInfo.category；None 表示"文件总数"特例)
_CARDS: list[tuple[str, str, str | None]] = [
    ("文件总数", "扫描文件数量 | Total Files", None),
    ("文件大小", "所有文件总大小 | Total Size", "总大小"),
    ("图片", "图片文件 | Images", "图片"),
    ("文档", "文档文件 | Documents", "文档"),
    ("音视频", "音视频文件 | Media", "音视频"),
]


class Dashboard(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("dashboard")
        # QWidget 子类默认不绘制样式表背景，必须显式打开（修复背景色不生效的缺陷）
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        # 动态更新的控件引用
        self._card_values: dict[str, QLabel] = {}
        self._type_layout: QVBoxLayout | None = None
        self._history_rows: QVBoxLayout | None = None

        # 扫描信息控件
        self._scan_folder_label: QLabel | None = None
        self._scan_time_label: QLabel | None = None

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
            QLabel#section_title {
                font-size: 16px;
                font-weight: bold;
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

        title = QLabel("欢迎使用 Smart Organizer | Welcome")
        title.setObjectName("title")
        main.addWidget(title)

        # Statistics cards / 统计卡片
        cards_layout = QGridLayout()
        cards_layout.setSpacing(14)

        for index, (name, desc, _category) in enumerate(_CARDS):
            frame, value_label = self._make_card(name, desc)
            self._card_values[name] = value_label

            row = index // 3
            col = index % 3
            cards_layout.addWidget(frame, row, col)

        main.addLayout(cards_layout)

        # 扫描信息卡片（原来缺少 scan_info_card / scan_info_layout 的定义）
        scan_info_card = QFrame()
        scan_info_card.setObjectName("card")
        scan_info_layout = QVBoxLayout(scan_info_card)
        scan_info_layout.setContentsMargins(18, 16, 18, 16)
        scan_info_layout.setSpacing(10)

        scan_info_title = QLabel("扫描信息 | Scan Information")
        scan_info_title.setObjectName("section_title")
        scan_info_layout.addWidget(scan_info_title)

        self._scan_folder_label = QLabel(
            "扫描路径 | Folder：尚未扫描 | Not scanned"
        )
        self._scan_folder_label.setObjectName("subtitle")
        self._scan_folder_label.setWordWrap(True)

        self._scan_time_label = QLabel(
            "最近扫描 | Last Scan：尚未扫描 | Not scanned"
        )
        self._scan_time_label.setObjectName("subtitle")

        scan_info_layout.addWidget(self._scan_folder_label)
        scan_info_layout.addWidget(self._scan_time_label)

        main.addWidget(scan_info_card)

        # 下方两栏：类型分布 + 最近整理记录
        bottom = QHBoxLayout()
        bottom.setSpacing(14)

        # File type distribution / 文件类型分布
        type_card = QFrame()
        type_card.setObjectName("card")
        self._type_layout = QVBoxLayout(type_card)
        self._type_layout.setContentsMargins(18, 16, 18, 16)
        self._type_layout.setSpacing(10)
        bottom.addWidget(type_card, 1)

        # Recent organization history / 最近整理记录
        history_card = QFrame()
        history_card.setObjectName("card")
        history_layout = QVBoxLayout(history_card)
        history_layout.setContentsMargins(18, 16, 18, 16)
        history_layout.setSpacing(10)

        history_title = QLabel("最近整理记录 | Recent Activity")
        history_title.setObjectName("section_title")
        history_layout.addWidget(history_title)

        self._history_rows = QVBoxLayout()
        self._history_rows.setSpacing(8)
        history_layout.addLayout(self._history_rows)

        bottom.addWidget(history_card, 1)
        main.addLayout(bottom, 1)
        main.addStretch()

    def _make_card(self, name: str, desc: str) -> tuple[QFrame, QLabel]:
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
    def update_stats(
        self,
        files: list[FileInfo],
        folder: str = "",
        scan_time: str = "",
    ) -> None:
        """根据扫描结果刷新首页统计信息。"""
        total = len(files)
        by_type = summarize(files)

        # 统计文件总大小
        total_size = sum(info.size for info in files)

        self._card_values["文件总数"].setText(f"{total:,}")
        self._card_values["文件大小"].setText(self._format_size(total_size))

        for name, _desc, category in _CARDS:
            if category is None or category == "总大小":
                continue
            count = by_type.get(category, {}).get("count", 0)
            self._card_values[name].setText(f"{count:,}")

        # 更新扫描路径和时间
        if folder:
            self._scan_folder_label.setText(
                f"扫描路径 | Folder：{folder}"
            )
        if scan_time:
            self._scan_time_label.setText(
                f"最近扫描 | Last Scan：{scan_time}"
            )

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

    @staticmethod
    def _format_size(num_bytes: int) -> str:
        """把字节数转换为易读的文件大小。"""
        value = float(num_bytes)

        for unit in ("B", "KB", "MB", "GB", "TB"):
            if value < 1024 or unit == "TB":
                return f"{value:.1f} {unit}"
            value /= 1024

        return f"{num_bytes} B"
