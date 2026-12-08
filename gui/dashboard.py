
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QFrame,
    QGridLayout,
    QProgressBar,
)
from PySide6.QtCore import Qt


class Dashboard(QWidget):
    def __init__(self):
        super().__init__()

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

            QFrame#card {
                background-color: #ffffff;
                border: 1px solid #e5e9f2;
                border-radius: 10px;
            }

            QLabel#card_title {
                color: #7f8795;
                font-size: 13px;
            }

            QLabel#card_value {
                font-size: 28px;
                font-weight: bold;
                color: #3498db;
            }

            QLabel#section_title {
                font-size: 18px;
                font-weight: bold;
            }

            QProgressBar {
                background-color: #e5e9f2;
                border: none;
                border-radius: 4px;
                height: 9px;
                text-align: center;
            }

            QProgressBar::chunk {
                background-color: #3498db;
                border-radius: 4px;
            }
        """)

        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(30, 25, 30, 25)
        main_layout.setSpacing(22)

        # 页面标题
        title = QLabel(
            "欢迎使用 Smart Organizer | Welcome to Smart Organizer"
        )
        title.setObjectName("title")

        subtitle = QLabel(
            "智能管理文件，让你的电脑更加整洁"
            " | Organize your files and keep your computer tidy"
        )
        subtitle.setObjectName("subtitle")

        main_layout.addWidget(title)
        main_layout.addWidget(subtitle)

        # 统计卡片
        cards_layout = QGridLayout()
        cards_layout.setSpacing(15)

        cards = [
            ("文件总数 | Total Files", "1,286",
             "当前扫描文件 | Scanned files"),

            ("图片文件 | Images", "356",
             "JPG / PNG / GIF"),

            ("文档文件 | Documents", "428",
             "PDF / DOCX / TXT"),

            ("视频文件 | Videos", "86",
             "MP4 / MOV / AVI"),
        ]

        for i, (name, value, description) in enumerate(cards):
            card = self.create_card(name, value, description)
            cards_layout.addWidget(card, 0, i)

        main_layout.addLayout(cards_layout)

        # 下方内容区域
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(15)

        # 文件类型分布
        type_card = QFrame()
        type_card.setObjectName("card")

        type_layout = QVBoxLayout(type_card)
        type_layout.setContentsMargins(20, 20, 20, 20)
        type_layout.setSpacing(12)

        type_title = QLabel(
            "文件类型分布 | File Type Distribution"
        )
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

        # 最近整理记录
        history_card = QFrame()
        history_card.setObjectName("card")

        history_layout = QVBoxLayout(history_card)
        history_layout.setContentsMargins(20, 20, 20, 20)
        history_layout.setSpacing(12)

        history_title = QLabel(
            "最近整理记录 | Recent Activity"
        )
        history_title.setObjectName("section_title")

        history_layout.addWidget(history_title)

        records = [
            (
                "下载文件夹整理 | Downloads Organization",
                "今天 10:30 | Today 10:30",
                "已完成 | Completed"
            ),
            (
                "图片分类整理 | Image Organization",
                "昨天 15:20 | Yesterday 15:20",
                "已完成 | Completed"
            ),
            (
                "文档整理 | Document Organization",
                "昨天 09:15 | Yesterday 09:15",
                "已完成 | Completed"
            ),
        ]

        for name, time, status in records:
            record = QLabel(
                f"{name}\n{time}\n{status}"
            )

            record.setStyleSheet("""
                QLabel {
                    color: #555e6d;
                    background-color: #f5f6fa;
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
        card = QFrame()
        card.setObjectName("card")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(10)

        title = QLabel(name)
        title.setObjectName("card_title")
        title.setWordWrap(True)

        number = QLabel(value)
        number.setObjectName("card_value")

        desc = QLabel(description)
        desc.setObjectName("subtitle")
        desc.setWordWrap(True)

        layout.addWidget(title)
        layout.addWidget(number)
        layout.addWidget(desc)

        return card
