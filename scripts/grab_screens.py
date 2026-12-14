"""批量抓取五个页面的截图，供 ``docs/使用说明.md`` 引用。

用法（仓库根目录）::

    .venv\\Scripts\\python.exe scripts\\grab_screens.py

产物：``docs/images/01_dashboard.png`` … ``05_history.png``（约 1120×720 逻辑像素，
高分屏下实际 1700+ 宽）。

界面改动后重跑一次即可更新文档配图，不用手动截图拼图。
截的是**空状态**（没有扫描、没有规则、没有历史），这正是新人第一次打开看到的样子。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from gui.main_window import MainWindow  # noqa: E402
from gui.resources import app_icon  # noqa: E402
from gui.theme import apply_light_theme  # noqa: E402

OUT = ROOT / "docs" / "images"
NAMES = ["01_dashboard", "02_scan", "03_rules", "04_preview", "05_history"]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv)
    app.setWindowIcon(app_icon())
    apply_light_theme(app)

    win = MainWindow()
    win.resize(1120, 720)
    win.show()
    app.processEvents()

    for index, name in enumerate(NAMES):
        win.pages.setCurrentIndex(index)
        win._nav_group.button(index).setChecked(True)
        for _ in range(3):
            app.processEvents()
        pix = win.grab()
        path = OUT / f"{name}.png"
        pix.save(str(path))
        print(f"{path.relative_to(ROOT)}  {pix.width()}x{pix.height()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
