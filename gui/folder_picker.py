"""目录选择：直接调用 Windows 原生「选择文件夹」对话框（资源管理器风格）。

保留这个模块是为了让扫描页 / 规则编辑器共用同一个入口，
以后要加「记住上次目录」之类的逻辑也只改一处。

用法::

    from gui.folder_picker import pick_folder

    folder = pick_folder(self, "选择扫描目录 | Choose Folder", start_dir)
    if folder:
        ...
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog


def pick_folder(parent=None, title: str = "", start_dir: str = "") -> str:
    """弹系统原生目录选择框，返回选中的目录；取消返回空串。"""
    start = start_dir if start_dir and Path(start_dir).is_dir() else str(Path.home())
    folder = QFileDialog.getExistingDirectory(parent, title or "选择文件夹", start)
    return folder or ""
