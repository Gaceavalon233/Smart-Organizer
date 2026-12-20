"""目录选择对话框：目录树预览 + 点选 + 双击进入，替代纯手敲路径。

用法::

    from gui.folder_picker import pick_folder

    folder = pick_folder(self, "选择扫描目录 | Choose Folder", start_dir)
    if folder:
        ...

界面：上方是当前路径（可微调），主体是只显示文件夹的树，
单击选目录、双击进入该目录，另有「新建文件夹」和「上一级」按钮。
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QDir, QModelIndex
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileSystemModel,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTreeView,
    QVBoxLayout,
)


class FolderPickerDialog(QDialog):
    """带目录树预览的文件夹选择对话框。"""

    def __init__(self, parent=None, start_dir: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("选择文件夹 | Choose Folder")
        self.resize(580, 460)

        root = start_dir if start_dir and Path(start_dir).is_dir() else str(Path.home())
        self.selected_path = root

        self._model = QFileSystemModel(self)
        self._model.setFilter(QDir.AllDirs | QDir.NoDotAndDotDot | QDir.Drives)
        self._model.setRootPath("")

        self._path_edit = QLineEdit(root)
        self._path_edit.setPlaceholderText("当前选择的文件夹 | Selected folder")

        self._tree = QTreeView(self)
        self._tree.setModel(self._model)
        self._tree.setRootIndex(self._model.index(root))
        self._tree.setHeaderHidden(True)
        for col in (1, 2, 3):
            self._tree.hideColumn(col)
        self._tree.clicked.connect(self._on_clicked)
        self._tree.doubleClicked.connect(self._on_double_clicked)

        up_btn = QPushButton("↑ 上一级 | Up")
        up_btn.clicked.connect(self._go_up)
        new_btn = QPushButton("＋ 新建文件夹 | New Folder")
        new_btn.clicked.connect(self._make_folder)

        nav = QHBoxLayout()
        nav.addWidget(QLabel("路径 | Path"))
        nav.addWidget(self._path_edit, 1)
        nav.addWidget(up_btn)
        nav.addWidget(new_btn)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        buttons.button(QDialogButtonBox.Ok).setText("确定 | OK")
        buttons.button(QDialogButtonBox.Cancel).setText("取消 | Cancel")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(nav)
        layout.addWidget(self._tree, 1)
        layout.addWidget(buttons)

    # ---------------- 交互 ----------------
    def _on_clicked(self, index: QModelIndex) -> None:
        path = self._model.filePath(index)
        if path:
            self._path_edit.setText(path)

    def _on_double_clicked(self, index: QModelIndex) -> None:
        """双击 = 进入该目录继续挑。"""
        if self._model.isDir(index):
            self._tree.setRootIndex(index)
            self._path_edit.setText(self._model.filePath(index))

    def _go_up(self) -> None:
        current = Path(self._path_edit.text().strip() or self.selected_path)
        parent = current.parent
        if str(parent) != str(current):
            self._tree.setRootIndex(self._model.index(str(parent)))
            self._path_edit.setText(str(parent))

    def _make_folder(self) -> None:
        base = self._path_edit.text().strip() or self.selected_path
        name, ok = QInputDialog.getText(
            self, "新建文件夹 | New Folder", "名称 | Name:"
        )
        if not ok or not name.strip():
            return
        try:
            target = Path(base) / name.strip()
            target.mkdir(parents=False, exist_ok=False)
        except OSError as exc:
            QMessageBox.warning(
                self, "创建失败 | Failed", f"无法创建：{exc} | Cannot create: {exc}"
            )
            return
        self._tree.setRootIndex(self._model.index(str(target)))
        self._path_edit.setText(str(target))

    def _on_accept(self) -> None:
        path = self._path_edit.text().strip()
        if path and Path(path).is_dir():
            self.selected_path = path
            self.accept()
            return
        QMessageBox.warning(
            self,
            "路径无效 | Invalid Path",
            "请选择一个真实存在的文件夹。\nPlease pick an existing folder.",
        )


def pick_folder(parent=None, title: str = "", start_dir: str = "") -> str:
    """弹出目录树选择框，返回选中的目录；取消返回空串。"""
    dialog = FolderPickerDialog(parent, start_dir)
    if title:
        dialog.setWindowTitle(title)
    if dialog.exec() == QDialog.Accepted:
        return dialog.selected_path
    return ""
