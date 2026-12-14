"""一键打包成 Windows 可执行程序（成员 E）。

用法（在仓库根目录）::

    .venv\\Scripts\\python.exe scripts\\build_exe.py

产物：``dist\\SmartOrganizer\\SmartOrganizer.exe``（onedir 模式）。

## 几个不能省的参数

``--add-data database;database``
    ``database/schema.sql`` 是运行时建表的来源，属于**数据文件**，
    PyInstaller 不会自动收集。漏了它，打包出来的程序第一次启动就建表失败。

``--windowed``
    去掉控制台黑窗，双击运行才像正常软件。调试期先去掉它，否则
    traceback 全被吞掉，看不到任何报错。

``--icon assets\\app_icon.ico``
    写进 exe 的图标资源，资源管理器 / 任务栏 / 快捷方式看到的就是它。
    只给 ``.png`` 也行（PyInstaller 会用 Pillow 转），但多尺寸的 ico 更清晰。
    **同时**还要 ``--add-data assets``，因为窗口图标是运行时读 png 的，
    ico 只存在于 exe 的 PE 资源里，Qt 拿不到。

``--collect-submodules organize``
    organize-tool 的过滤器 / 动作虽然是自己 import 的，但它按名字查找
    插件的行为在某些版本里会漏；显式收集一层更稳。

``config/ai_config.json`` **不能打包**：里面是用户自己的 API Key。
仓库里只有 ``ai_config.example.json`` 模板，打进去的是模板。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "SmartOrganizer"
ICON = ROOT / "assets" / "app_icon.ico"


def main() -> int:
    if not ICON.exists():
        print(f"找不到图标 {ICON}，先跑 scripts/make_icon.py")
        return 1

    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        NAME,
        # exe 的图标资源（资源管理器、快捷方式看这个）
        "--icon",
        str(ICON),
        # 窗口图标是运行时读 assets/app_icon.png，必须把整个目录带进去
        "--add-data",
        f"{ROOT / 'assets'}{os.pathsep}assets",
        # 建表脚本与 AI 配置模板必须随程序一起走
        "--add-data",
        f"{ROOT / 'database'}{os.pathsep}database",
        "--add-data",
        f"{ROOT / 'config' / 'ai_config.example.json'}{os.pathsep}config",
        "--collect-submodules",
        "organize",
        # 入口必须是根目录 main.py：以 gui/main_window.py 为入口时
        # sys.path 会变成 gui/，里面的 from gui.xxx import 直接崩
        str(ROOT / "main.py"),
    ]

    print("执行：", " ".join(args))
    completed = subprocess.run(args, cwd=ROOT)
    if completed.returncode != 0:
        print("\n打包失败。先去掉 --windowed 再跑一次，才能看到完整报错。")
        return completed.returncode

    exe = ROOT / "dist" / NAME / f"{NAME}.exe"
    print(f"\n打包完成：{exe}")
    print(f"整个 {exe.parent.name}/ 目录一起拷贝，缺文件会启动失败。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
