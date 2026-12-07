"""自动检测需要保护的目录（供成员 D 的重复文件清理使用）。

为什么需要这个：
    移动/复制类操作是「规则驱动」的，规则没命中就不会动文件，天然安全。
    但重复文件清理是「特征驱动」的——按哈希比对，不看规则。
    游戏库里的共享 DLL、资源包本身就是大量重复文件，一旦被当成重复项
    清掉，游戏直接废掉。所以这类功能必须先排除「程序目录」。

检测来源（全部只读，不需要管理员权限）：
    1. Windows 卸载注册表 —— 覆盖绝大多数安装类软件
    2. Steam 注册表 + libraryfolders.vdf —— 覆盖跨盘的游戏库
    3. Epic 清单文件 —— 覆盖 Epic 的游戏/引擎
    4. 系统固定目录 —— Windows / Program Files / AppData 等

已知局限（答辩时要能说清楚）：
    绿色软件、解压即用的游戏没有注册记录，检测不到；
    这类对象靠「整理规则不匹配程序扩展名」作为第一道防线。

作者：成员 A（引擎对接）
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

#: 系统固定目录（用环境变量取，兼容非 C 盘系统）
_SYSTEM_ENV_VARS = (
    "SystemRoot",          # C:\Windows
    "ProgramFiles",        # C:\Program Files
    "ProgramFiles(x86)",   # C:\Program Files (x86)
    "ProgramW6432",
    "ProgramData",         # C:\ProgramData
    "LOCALAPPDATA",        # ...\AppData\Local
    "APPDATA",             # ...\AppData\Roaming
)

#: 系统盘根下的固定目录名
_SYSTEM_DIR_NAMES = ("$Recycle.Bin", "System Volume Information", "Recovery")

#: 注册表里卸载信息的三个位置（64位 / 32位 / 当前用户）
_UNINSTALL_KEYS = (
    ("HKLM", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKLM", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ("HKCU", r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
)

#: Steam 安装路径可能登记的注册表位置
_STEAM_KEYS = (
    ("HKCU", r"Software\Valve\Steam", ("SteamPath",)),
    ("HKLM", r"SOFTWARE\WOW6432Node\Valve\Steam", ("InstallPath",)),
    ("HKLM", r"SOFTWARE\Valve\Steam", ("InstallPath", "SteamPath")),
)

#: VDF 里的路径写成  "path"    "D:\\SteamLibrary"
_VDF_PATH_RE = re.compile(r'"path"\s+"([^"]+)"', re.IGNORECASE)


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------


def _normalize(raw: str) -> Path | None:
    """把注册表/配置文件里读到的字符串整理成合法目录路径。

    注册表里的值经常带引号、尾部反斜杠，或者指向文件而不是目录，
    这里统一清洗；不是真实目录的一律丢弃。
    """
    text = str(raw).strip().strip('"').strip()
    if not text:
        return None
    try:
        path = Path(text)
    except (OSError, ValueError):
        return None
    if not path.is_dir():
        return None
    # 只有盘符根目录（如 D:\）不纳入保护——排除整个盘等于禁用功能
    if path.parent == path:
        return None
    try:
        return path.resolve()
    except OSError:
        return None


def _collapse(paths: list[Path]) -> list[Path]:
    """去掉被父目录覆盖的子目录，避免名单里出现一堆嵌套项。

    例如同时有 C:\\Program Files 和 C:\\Program Files\\WeChat，
    后者已被前者覆盖，删掉即可。
    """
    ordered = sorted(set(paths), key=lambda p: len(p.parts))
    kept: list[Path] = []
    for path in ordered:
        if any(parent == path or parent in path.parents for parent in kept):
            continue
        kept.append(path)
    return kept


# ---------------------------------------------------------------------------
# 各来源检测
# ---------------------------------------------------------------------------


def _system_dirs() -> list[Path]:
    """系统固定目录。"""
    found: list[Path] = []
    for var in _SYSTEM_ENV_VARS:
        value = os.environ.get(var)
        if value:
            path = _normalize(value)
            if path:
                found.append(path)

    # 再用已知的默认路径兜底（环境变量缺失时）
    for default in (
        r"C:\Windows",
        r"C:\Program Files",
        r"C:\Program Files (x86)",
        r"C:\ProgramData",
    ):
        path = _normalize(default)
        if path:
            found.append(path)

    # 系统盘根下的回收站等
    system_drive = os.environ.get("SystemDrive", "C:")
    for name in _SYSTEM_DIR_NAMES:
        path = _normalize(f"{system_drive}\\{name}")
        if path:
            found.append(path)

    return found


def _uninstall_locations() -> list[Path]:
    """从卸载注册表枚举已安装软件的位置。"""
    try:
        import winreg  # noqa: PLC0415  — 仅 Windows 可用，延迟导入
    except ImportError:
        return []

    hives = {
        "HKLM": winreg.HKEY_LOCAL_MACHINE,
        "HKCU": winreg.HKEY_CURRENT_USER,
    }
    found: list[Path] = []

    for hive_name, subkey in _UNINSTALL_KEYS:
        hive = hives[hive_name]
        try:
            root = winreg.OpenKey(hive, subkey)
        except OSError:
            continue

        with root:
            index = 0
            while True:
                try:
                    entry = winreg.EnumKey(root, index)
                    index += 1
                except OSError:
                    break

                try:
                    with winreg.OpenKey(root, entry) as app_key:
                        value, _ = winreg.QueryValueEx(app_key, "InstallLocation")
                except OSError:
                    continue

                path = _normalize(value)
                if path:
                    found.append(path)

    return found


def _steam_install_path() -> Path | None:
    """读注册表拿 Steam 安装目录。"""
    try:
        import winreg  # noqa: PLC0415
    except ImportError:
        return None

    hives = {
        "HKLM": winreg.HKEY_LOCAL_MACHINE,
        "HKCU": winreg.HKEY_CURRENT_USER,
    }

    for hive_name, subkey, value_names in _STEAM_KEYS:
        try:
            with winreg.OpenKey(hives[hive_name], subkey) as key:
                for value_name in value_names:
                    try:
                        raw, _ = winreg.QueryValueEx(key, value_name)
                    except OSError:
                        continue
                    path = _normalize(raw)
                    if path:
                        return path
        except OSError:
            continue

    return None


def _parse_vdf_paths(vdf_path: Path) -> list[Path]:
    """从 libraryfolders.vdf 里提取所有游戏库路径。

    VDF 是 Valve 的私有格式，但路径字段格式固定，用正则提取足够可靠，
    不必引入额外的 VDF 解析依赖。
    """
    try:
        text = vdf_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []

    found: list[Path] = []
    for match in _VDF_PATH_RE.findall(text):
        # VDF 里反斜杠是转义的，需要还原
        path = _normalize(match.replace("\\\\", "\\"))
        if path:
            found.append(path)
    return found


def _steam_libraries() -> list[Path]:
    """Steam 全部游戏库目录。"""
    install = _steam_install_path()
    if install is None:
        return []

    found = [install]
    vdf = install / "steamapps" / "libraryfolders.vdf"
    if vdf.exists():
        found.extend(_parse_vdf_paths(vdf))
    return found


def _epic_locations() -> list[Path]:
    """从 Epic 的清单文件里读游戏安装位置。"""
    program_data = os.environ.get("ProgramData", r"C:\ProgramData")
    manifest_dir = (
        Path(program_data)
        / "Epic"
        / "EpicGamesLauncher"
        / "Data"
        / "Manifests"
    )
    if not manifest_dir.is_dir():
        return []

    found: list[Path] = []
    for item in manifest_dir.glob("*.item"):
        try:
            data = json.loads(item.read_text(encoding="utf-8", errors="ignore"))
        except (OSError, json.JSONDecodeError):
            continue
        location = data.get("InstallLocation")
        if isinstance(location, str):
            path = _normalize(location)
            if path:
                found.append(path)
    return found


# ---------------------------------------------------------------------------
# 对外入口
# ---------------------------------------------------------------------------


def get_protected_dirs() -> list[str]:
    """返回需要保护的目录列表（绝对路径字符串，已去重、已合并嵌套）。

    Returns:
        路径字符串列表；在非 Windows 或无任何检测结果时返回空列表。
    """
    candidates: list[Path] = []
    candidates.extend(_system_dirs())
    candidates.extend(_uninstall_locations())
    candidates.extend(_steam_libraries())
    candidates.extend(_epic_locations())

    return [str(path) for path in _collapse(candidates)]


def detect_details() -> dict[str, list[str]]:
    """按来源分类返回检测结果，便于在界面上「显示检测到了什么」。

    答辩演示时用这个展示"自动识别了 N 个程序目录"很有说服力。
    """
    return {
        "系统目录": [str(p) for p in _collapse(_system_dirs())],
        "已安装应用": [str(p) for p in _collapse(_uninstall_locations())],
        "Steam 游戏库": [str(p) for p in _collapse(_steam_libraries())],
        "Epic 游戏": [str(p) for p in _collapse(_epic_locations())],
    }
