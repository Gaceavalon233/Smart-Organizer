"""一键打 Windows 安装包（Inno Setup 6.7+）。

用法（在仓库根目录）::

    .venv\\Scripts\\python.exe scripts\\build_installer.py

先跑 ``scripts\\build_exe.py`` 生成 ``dist\\SmartOrganizer\\``，本脚本再调用
``ISCC.exe`` 编译 ``scripts\\installer.iss``，产物为
``dist\\Smart-Organizer-Setup-x64-<版本>.exe``。

## 环境

需要装 Inno Setup 6.7+，本机没有时用 winget 装（不需要管理员权限）::

    winget install --id JRSoftware.InnoSetup --exact

脚本会在常见位置找 ``ISCC.exe``，找不到就报错退出。

## 改版本号

``scripts\\installer.iss`` 顶部 ``AppVersion`` 与 ``VersionInfoVersion`` 两处一起改。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ISS = ROOT / "scripts" / "installer.iss"
DIST = ROOT / "dist" / "SmartOrganizer"
README_SRC = ROOT / "scripts" / "README_dist.txt"
README_DST = DIST / "README.txt"


def find_iscc() -> Path | None:
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 6" / "ISCC.exe",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def main() -> int:
    if not (DIST / "SmartOrganizer.exe").exists():
        print(f"找不到 {DIST / 'SmartOrganizer.exe'}，先跑 scripts/build_exe.py")
        return 1

    if README_SRC.exists():
        shutil.copyfile(README_SRC, README_DST)
        print(f"说明文件已写入：{README_DST}")

    iscc = find_iscc()
    if iscc is None:
        print("找不到 Inno Setup 6（ISCC.exe）。请先执行：")
        print("    winget install --id JRSoftware.InnoSetup --exact")
        return 1

    args = [str(iscc), str(ISS)]
    print("执行：", " ".join(args))
    completed = subprocess.run(args, cwd=ROOT)
    if completed.returncode != 0:
        return completed.returncode

    setups = sorted((ROOT / "dist").glob("Smart-Organizer-Setup-x64-*.exe"),
                    key=lambda p: p.stat().st_mtime, reverse=True)
    if setups:
        print(f"\n安装包完成：{setups[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
