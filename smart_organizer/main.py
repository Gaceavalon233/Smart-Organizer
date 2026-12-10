"""规则模块独立演示入口（成员 C 自测用，不是最终项目主窗口）。

运行：
    E:/Python/python.exe C:/Users/24339/WorkBuddy/Claw/smart_organizer/main.py

最终集成时，成员 B 的 main_window.py 应直接 import RulePanel（或 RuleEditor /
RuleList），而不是用这个文件。
"""

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT))

from PySide6.QtWidgets import QApplication, QMainWindow  # noqa: E402

from smart_organizer import RulePanel  # noqa: E402


class DemoWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("规则模块演示 - Smart Organizer")
        self.resize(1100, 720)
        self.panel = RulePanel()
        self.setCentralWidget(self.panel)


def main() -> None:
    app = QApplication(sys.argv)
    window = DemoWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
