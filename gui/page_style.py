"""主窗口内规则页和历史页共用的首页样式与控件。"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from .dashboard import Dashboard
from .resources import resource_path


def page_layout(page: QWidget) -> QVBoxLayout:
    page.setObjectName("workspace")
    page.setAttribute(Qt.WA_StyledBackground)
    page.setStyleSheet(Dashboard._style() + _STYLE)
    layout = QVBoxLayout(page)
    layout.setContentsMargins(28, 24, 28, 24)
    layout.setSpacing(16)
    return layout


def label(text: str, style: str = "section_title") -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(style)
    widget.setTextFormat(Qt.PlainText)
    return widget


def button(text: str, style: str = "secondary") -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName(style)
    widget.setCursor(Qt.PointingHandCursor)
    return widget


class Card(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 16, 18, 16)
        self.body.setSpacing(12)


def divider() -> QFrame:
    line = QFrame()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line


class EmptyState(QWidget):
    """空列表的图标和提示，使用矢量图适配屏幕缩放。"""

    def __init__(self, symbol: str, title: str, hint: str):
        super().__init__()
        paths = {
            "history": "M5 10a9 9 0 1 1 1 7 M5 5v5h5 M13 8v5l3 2",
            "rules": "M4 6h4m4 0h8M4 12h9m4 0h3M4 18h2m4 0h10 "
                     "M8 6a2 2 0 1 0 4 0a2 2 0 1 0-4 0 "
                     "M13 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0 "
                     "M6 18a2 2 0 1 0 4 0a2 2 0 1 0-4 0",
        }
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">
          <circle cx="24" cy="24" r="24" fill="#edf5fe"/>
          <path transform="translate(12 12)" d="{paths[symbol]}" fill="none"
                stroke="#3498db" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>"""
        icon = QPixmap(144, 144)
        icon.fill(Qt.transparent)
        painter = QPainter(icon)
        QSvgRenderer(svg.encode()).render(painter)
        painter.end()
        icon.setDevicePixelRatio(3)
        image = QLabel()
        image.setPixmap(icon)
        self.title = label(title, "emptyTitle")
        self.hint = label(hint, "subtitle")
        self.hint.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addStretch()
        for widget in (image, self.title, self.hint):
            widget.setAlignment(Qt.AlignCenter)
            layout.addWidget(widget)
        layout.addStretch()


_STYLE = """
    QWidget#workspace { background: #f5f6fa; }
    QWidget { font-family: "Microsoft YaHei", Arial; font-size: 13px; color: #252a34; }
    QFrame#divider { background: #e5e9f2; border: none; }
    QLabel#emptyTitle { font-size: 15px; font-weight: bold; color: #46536a; }
    QLabel#field { color: #555e6d; }
    QPushButton {
        background: white; border: 1px solid #dbe2ed; border-radius: 7px;
        color: #46536a; padding: 0 12px; min-height: 32px;
    }
    QPushButton:hover, QPushButton:focus { border-color: #76b6e3; color: #197bc1; }
    QPushButton:pressed, QPushButton:checked { background: #e8f1fd; color: #1d4ed8; }
    QPushButton#primary { background: #258bd1; border-color: #258bd1; color: white; font-weight: bold; }
    QPushButton#primary:hover, QPushButton#primary:focus { background: #167bc0; }
    QPushButton#primary:pressed { background: #136baa; }
    QPushButton#link, QPushButton#remove {
        background: transparent; border: none; color: #197fc4; padding: 0 4px; min-height: 28px;
    }
    QPushButton#link:hover, QPushButton#link:focus { background: #edf6ff; }
    QPushButton#remove { font-size: 20px; color: #8090a7; }
    QPushButton#danger { color: #c9424c; }
    QPushButton#danger:hover, QPushButton#remove:hover, QPushButton#remove:focus {
        color: #c12b3b; border-color: #f9ced2; background: #fff3f4;
    }
    QPushButton:disabled, QPushButton#danger:disabled {
        background: #f7f9fc; border-color: #e8ecf3; color: #9ca8ba;
    }
    QLineEdit, QComboBox {
        background: white; color: #303b4d; border: 1px solid #dbe2ed;
        border-radius: 6px; padding: 0 9px; min-height: 32px;
    }
    QComboBox { padding-right: 22px; }
    QComboBox::drop-down { border: none; width: 26px; }
    QComboBox::down-arrow { image: url("@arrow"); width: 12px; height: 12px; }

    QLineEdit:focus, QComboBox:focus { border-color: #3498db; }
    QLineEdit:disabled, QComboBox:disabled { color: #8591a3; background: #f6f8fc; }
    QComboBox QAbstractItemView { background: white; selection-background-color: #e8f1fd;
        selection-color: #1d4ed8; border: 1px solid #dbe2ed; outline: none; }
    QCheckBox { spacing: 6px; color: #46536a; }
    QCheckBox::indicator {
        width: 14px; height: 14px; border: 1px solid #bcc9d9; border-radius: 4px; background: white;
    }
    QCheckBox::indicator:checked { background: #3498db; border-color: #3498db; image: url("@check"); }
    QCheckBox::indicator:hover, QCheckBox::indicator:focus { border-color: #1874bc; }
    QScrollArea, QListWidget, QTableWidget {
        border: none; background: white; outline: none; selection-background-color: #e8f1fd;
        selection-color: #1d4ed8;
    }
    QPlainTextEdit, QTextEdit {
        background: #f7f9fc; border: 1px solid #e5e9f2; border-radius: 7px;
        color: #394b65; font-family: Consolas, "Microsoft YaHei"; padding: 8px;
    }
    QScrollBar:vertical { width: 9px; background: transparent; }
    QScrollBar::handle:vertical { background: #ccd6e5; border-radius: 4px; min-height: 32px; }
    QScrollBar::handle:vertical:hover { background: #a6b7cd; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""".replace("@arrow", resource_path("dropdown.svg").as_posix()).replace(
    "@check", resource_path("checked.svg").as_posix()
)
