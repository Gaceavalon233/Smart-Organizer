"""Smart Organizer 程序入口。

**打包必须用本文件**，不要用 ``gui/main_window.py`` 作为 PyInstaller 入口。
原因：``gui/main_window.py`` 内部写的是 ``from gui.dashboard import ...``，
以它为入口时 ``sys.path`` 会变成 ``gui/`` 目录，这行 import 直接失败。

运行::

    .venv\\Scripts\\python.exe main.py

打包（成员 E 参考，PyInstaller）::

    pyinstaller --noconfirm --windowed --name SmartOrganizer ^
        --icon assets/app_icon.ico --add-data "assets;assets" ^
        --add-data "database;database" main.py

``database/schema.sql`` 必须一起打包，否则首次运行建表会失败。
``assets`` 里是图标，漏了程序能跑但没图标。
"""

from __future__ import annotations

import sys
from pathlib import Path

# 以脚本方式直接运行时，确保项目根目录在 sys.path 里（能找到 core/ 和 gui/）
_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _set_taskbar_identity() -> None:
    """让 Windows 任务栏认得出这是独立程序，而不是 python.exe。

    不设的话，源码运行时任务栏显示的是 Python 的图标，右键菜单也是
    “Python” 那一套；打包后偶尔还会和别的 PyInstaller 程序挤在同一个图标里。
    AppUserModelID 是 Windows 用来分组窗口的字符串，取什么值都行，只要唯一。
    """
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "SmartOrganizer.Desktop.1"
        )
    except Exception:  # 老系统 / 被安全软件拦了都不该影响启动
        pass


def main() -> int:
    """创建应用与主窗口，返回进程退出码。"""
    from PySide6.QtWidgets import QApplication

    from gui.main_window import MainWindow
    from gui.resources import app_icon
    from gui.theme import apply_light_theme

    # 必须在创建 QApplication 之前设置
    _set_taskbar_identity()

    app = QApplication(sys.argv)
    app.setApplicationName("Smart Organizer")
    app.setApplicationDisplayName("Smart Organizer - 智能文件整理助手")

    # 应用级图标：所有窗口、对话框、任务栏都会继承，不用每个窗口单独设
    app.setWindowIcon(app_icon())

    # 必须在建窗口前设置：否则系统深色模式下表格/文本框会变黑块
    apply_light_theme(app)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
