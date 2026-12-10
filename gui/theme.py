"""统一浅色主题。

**为什么必须有这个文件**

Windows 处于深色模式时（``AppsUseLightTheme = 0``），``QTableWidget`` /
``QListWidget`` / ``QTextEdit`` / ``QPlainTextEdit`` 这些控件会用系统深色
palette 绘制背景，而主窗口的 QSS 只覆盖了按钮和标签。结果就是浅色界面里
突然出现大片黑块、表头文字几乎看不见。

QSS 管不到 palette，必须在应用级显式设置浅色 palette，并统一 Fusion 风格
（Fusion 是 Qt 自绘风格，不受系统主题影响）。

调用方式（``main.py`` 里一次即可）::

    from gui.theme import apply_light_theme
    app = QApplication(sys.argv)
    apply_light_theme(app)

``MainWindow`` 初始化时也会兜底调用一次，保证任何入口（脚本、测试、
别人写的启动器）都能拿到一致的浅色外观。函数是幂等的，重复调用无副作用。
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

#: 全项目统一的浅色配色，改这里即可整体换肤
COLORS = {
    "window": "#f5f6fa",      # 页面底色
    "base": "#ffffff",        # 输入框 / 表格 / 列表底色
    "alternate": "#f9fafb",   # 表格隔行
    "text": "#252a34",        # 主文字
    "subtext": "#6b7280",     # 次要文字 / 禁用态
    "accent": "#3498db",      # 选中高亮
    "on_accent": "#ffffff",   # 高亮上的文字
}


def apply_light_theme(app: QApplication | None = None) -> None:
    """把应用强制成 Fusion 风格 + 浅色 palette。

    Args:
        app: 目标 QApplication；省略时取 ``QApplication.instance()``，
            没有应用实例就直接返回（例如纯逻辑测试）。
    """
    app = app or QApplication.instance()
    if app is None:
        return

    # Fusion 自绘，不受 Windows 深色模式影响；其他平台表现也一致
    app.setStyle("Fusion")

    palette = QPalette()
    window = QColor(COLORS["window"])
    base = QColor(COLORS["base"])
    text = QColor(COLORS["text"])
    subtext = QColor(COLORS["subtext"])
    accent = QColor(COLORS["accent"])

    role = QPalette.ColorRole
    palette.setColor(role.Window, window)
    palette.setColor(role.WindowText, text)
    palette.setColor(role.Base, base)
    palette.setColor(role.AlternateBase, QColor(COLORS["alternate"]))
    palette.setColor(role.Text, text)
    palette.setColor(role.Button, base)
    palette.setColor(role.ButtonText, text)
    palette.setColor(role.BrightText, QColor("#ffffff"))
    palette.setColor(role.ToolTipBase, base)
    palette.setColor(role.ToolTipText, text)
    palette.setColor(role.Highlight, accent)
    palette.setColor(role.HighlightedText, QColor(COLORS["on_accent"]))
    palette.setColor(role.Link, accent)
    palette.setColor(role.PlaceholderText, subtext)

    # 禁用态用浅灰，否则深色主题下灰底灰字，完全看不清
    disabled = QPalette.ColorGroup.Disabled
    for item in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(disabled, item, subtext)

    app.setPalette(palette)
