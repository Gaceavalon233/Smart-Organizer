"""资源文件定位与图标加载。

**为什么要单独一个文件**

程序有两种运行方式，资源路径不一样：

===============  ==================================================
直接跑源码        ``assets/`` 就在仓库根目录，按 ``__file__`` 往上找两级
打包成 exe       PyInstaller 把 ``--add-data`` 的东西解到 ``sys._MEIPASS``
                 （onedir 模式下是 ``_internal/``），仓库结构不存在了
===============  ==================================================

所以路径不能写死，必须每次问 ``sys._MEIPASS`` 在不在。

调用方式（``main.py`` 里）::

    from gui.resources import app_icon
    app.setWindowIcon(app_icon())

图标本身由 ``scripts/make_icon.py`` 从 ``assets/app_icon.jpg`` 生成，
**不要手改 png / ico**，改源图后重跑那个脚本即可。
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QIcon

#: 打包后 PyInstaller 会把资源解到 sys._MEIPASS，源码运行时该属性不存在
_MEIPASS = getattr(sys, "_MEIPASS", None)

#: 仓库根目录（gui/ 的上一级）；打包后指向解包目录
ROOT = Path(_MEIPASS) if _MEIPASS else Path(__file__).resolve().parent.parent

#: 图标所在目录，打包时用 ``--add-data "assets;assets"`` 一起带上
ASSETS = ROOT / "assets"


def resource_path(*parts: str) -> Path:
    """拼出资源的绝对路径。

    Args:
        *parts: 相对 ``assets/`` 的路径片段，例如 ``"app_icon.png"``。

    Returns:
        绝对路径。文件是否存在不在这里判断，方便调用方给默认值。
    """
    return ASSETS.joinpath(*parts)


def app_icon() -> QIcon:
    """返回应用图标，缺图时返回空 QIcon（窗口照样能开，不会崩）。

    PNG 是首选：带 alpha 通道、单尺寸 1024px，Qt 自己缩放到 DPI 需要的大小。
    ICO 只在打包 exe 时给 PyInstaller 用（``--icon``），运行时不读。
    """
    for name in ("app_icon.png", "app_icon.ico"):
        path = resource_path(name)
        if path.exists():
            return QIcon(str(path))
    return QIcon()
