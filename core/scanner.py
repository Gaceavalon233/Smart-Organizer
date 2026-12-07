"""文件扫描实现（供成员 B 的文件浏览页使用）。

设计要点：
    1. 纯只读——只调用 stat()，绝不修改、移动、删除任何文件。
    2. 通过 os.walk 的剪枝能力跳过排除目录，被排除的目录连遍历都不进入，
       所以扫整个 D 盘也不会因为游戏库/程序目录而变慢。
    3. 权限不足或文件被占用时跳过该条目，不中断整体扫描
       （Windows 下 System Volume Information 之类会抛 PermissionError）。

作者：成员 A（引擎对接）
"""

from __future__ import annotations

import os
import stat as stat_module
from datetime import datetime
from pathlib import Path

from core.models import FileInfo

#: 扩展名 → 分类。查不到的一律归为「其他」
_CATEGORY_MAP: dict[str, str] = {}

for _ext in (
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".ico",
    ".tif", ".tiff", ".heic", ".raw",
):
    _CATEGORY_MAP[_ext] = "图片"

for _ext in (
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".txt", ".md", ".rtf", ".csv", ".odt", ".ods", ".odp",
    ".epub", ".mobi",
):
    _CATEGORY_MAP[_ext] = "文档"

for _ext in (
    ".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm",
    ".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg",
):
    _CATEGORY_MAP[_ext] = "音视频"

for _ext in (
    ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso",
):
    _CATEGORY_MAP[_ext] = "压缩包"

for _ext in (
    ".py", ".js", ".ts", ".java", ".c", ".h", ".cpp", ".hpp", ".cs",
    ".go", ".rs", ".rb", ".php", ".html", ".css", ".json", ".xml",
    ".yaml", ".yml", ".sql", ".sh", ".bat", ".ps1",
):
    _CATEGORY_MAP[_ext] = "代码"

for _ext in (".exe", ".msi", ".dll", ".sys", ".apk", ".dmg"):
    _CATEGORY_MAP[_ext] = "程序"


def categorize(extension: str) -> str:
    """按扩展名给出分类名。"""
    return _CATEGORY_MAP.get(extension.lower(), "其他")


def _split_excludes(
    exclude_dirs: list[str] | None,
) -> tuple[set[str], list[Path]]:
    """把排除项拆成「目录名集合」和「绝对路径列表」。

    用户在界面上可能填 `Steam` 这样的目录名，也可能填
    `D:\\SteamLibrary` 这样的完整路径，两种都支持。
    """
    names: set[str] = set()
    paths: list[Path] = []
    for raw in exclude_dirs or []:
        item = raw.strip()
        if not item:
            continue
        candidate = Path(item)
        # 带分隔符或盘符的当作路径处理，其余当作目录名
        if candidate.is_absolute() or "\\" in item or "/" in item:
            try:
                paths.append(candidate.resolve())
            except OSError:
                continue
        else:
            names.add(item.lower())
    return names, paths


def _is_excluded(
    directory: Path,
    names: set[str],
    paths: list[Path],
) -> bool:
    """判断一个目录是否该被跳过。"""
    if directory.name.lower() in names:
        return True
    for excluded in paths:
        if directory == excluded or excluded in directory.parents:
            return True
    return False


def scan_folder(
    folder: Path,
    recursive: bool = True,
    exclude_dirs: list[str] | None = None,
) -> list[FileInfo]:
    """扫描文件夹，返回文件信息列表。

    Args:
        folder: 要扫描的根目录
        recursive: 是否递归子文件夹
        exclude_dirs: 排除项，支持目录名（如 "Steam"）或绝对路径

    Returns:
        FileInfo 列表，按路径字符串排序，保证同一目录多次扫描顺序一致

    Raises:
        FileNotFoundError: 目录不存在
        NotADirectoryError: 给定的是文件而不是目录
    """
    root = Path(folder).expanduser()
    if not root.exists():
        raise FileNotFoundError(f"目录不存在：{root}")
    if not root.is_dir():
        raise NotADirectoryError(f"不是目录：{root}")

    root = root.resolve()
    names, paths = _split_excludes(exclude_dirs)

    results: list[FileInfo] = []

    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        # 就地修改 dirnames 即可让 os.walk 不进入这些目录
        dirnames[:] = [
            d
            for d in dirnames
            if not _is_excluded(Path(dirpath) / d, names, paths)
        ]

        for filename in filenames:
            full_path = Path(dirpath) / filename
            try:
                st = full_path.stat()
            except OSError:
                continue  # 被占用 / 无权限 / 已被删除

            if not stat_module.S_ISREG(st.st_mode):
                continue  # 跳过符号链接、设备文件等

            extension = full_path.suffix.lower()
            results.append(
                FileInfo(
                    path=full_path,
                    size=st.st_size,
                    modified=datetime.fromtimestamp(st.st_mtime),
                    extension=extension,
                    category=categorize(extension),
                )
            )

        if not recursive:
            break  # os.walk 首个迭代即根目录本身

    results.sort(key=lambda info: str(info.path).lower())
    return results


def summarize(files: list[FileInfo]) -> dict[str, dict[str, int]]:
    """按分类汇总文件数量与总大小，供首页仪表盘使用。

    Returns:
        {"图片": {"count": 12, "size": 3456789}, ...}
    """
    summary: dict[str, dict[str, int]] = {}
    for info in files:
        bucket = summary.setdefault(info.category, {"count": 0, "size": 0})
        bucket["count"] += 1
        bucket["size"] += info.size
    return summary
