"""重复文件检测（成员 D）。

安全设计（对应团队文档的「特别提醒」）：
    1. 只检测、只展示，**绝不自动删除**——find_duplicates 纯只读；
    2. 删除必须由用户在界面上确认后，调用 delete_files(..., confirm=True)，
       且走回收站（send2trash），不做永久删除；
    3. 检测前先取 core.engine_api.get_protected_dirs() 的保护目录名单，
       路径落在名单内的文件直接跳过，防止把游戏 / 程序文件当重复误删。

返回格式（给重复文件页用，纯 dict，不依赖新类型）：
    [
        {
            "sha256": "ab12…",           # 组标识：内容哈希
            "size": 12345,               # 单个文件字节数
            "files": [
                {"path": "D:/a.txt", "size": 12345,
                 "modified": "2026-12-01T10:00:00", "keep": True},   # 建议保留
                {"path": "D:/b.txt", "size": 12345,
                 "modified": "2026-12-05T09:00:00", "keep": False},  # 建议删除
            ],
            "wasted_bytes": 12345,       # 按建议删除后可释放的空间
        },
        ...
    ]
    每组 ≥2 个文件，按 wasted_bytes 降序；keep=True 是修改时间最早的
    一个（一般视为原始文件），其余是删除候选。

作者：成员 D（数据库 + 特色功能）
"""

from __future__ import annotations

import os
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable

from core.engine_api import get_protected_dirs
from core.models import FileInfo

_HASH_CHUNK = 1024 * 1024  # 分块读取，1 MiB，避免大文件撑爆内存


def _sha256(path: Path) -> str | None:
    """计算文件 SHA-256；文件被占用 / 无权限时返回 None（跳过）。"""
    import hashlib

    digest = hashlib.sha256()
    try:
        with open(path, "rb") as fh:
            while True:
                chunk = fh.read(_HASH_CHUNK)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def _norm(path: Path) -> str:
    """解析路径并统一大小写（Windows 盘符/路径不区分大小写）。"""
    try:
        resolved = path.resolve()
    except OSError:
        resolved = path
    return os.path.normcase(str(resolved))


def _is_protected(path: Path, protected: Iterable[str]) -> bool:
    """路径本身或任意上级目录在保护名单内则跳过。"""
    target = _norm(path)
    return any(
        target == d or target.startswith(d + os.sep)
        for d in protected
    )


def find_duplicates(
    files: list[FileInfo],
    protected_dirs: list[str] | None = None,
    min_size: int = 1,
    on_progress: Callable[[int, int], None] | None = None,
) -> list[dict]:
    """用 SHA-256 找出内容相同的文件组。纯只读，不删除任何文件。

    Args:
        files: scan_folder 的返回值（FileInfo 列表）
        protected_dirs: 额外的排除目录；不传时自动使用
            get_protected_dirs() 返回的游戏 / 应用 / 系统保护名单
        min_size: 小于该字节数的文件不参与检测。默认 1，即跳过空文件
            （几十个 0 字节空文件会刷屏重复列表，没有整理价值）；
            传 0 则空文件也参与
        on_progress: 进度回调 (已哈希文件数, 需哈希文件总数)，供界面进度条

    Returns:
        重复组列表，按可释放空间降序。每组 files 里 keep=True 的建议
        保留，其余是删除候选——实际删除请走 delete_files 并让用户确认。
    """
    if protected_dirs is None:
        protected_dirs = get_protected_dirs()
    protected = {_norm(Path(p)) for p in protected_dirs}

    # 第一步：按大小预分组——大小唯一的文件不可能有重复，省掉哈希
    by_size: dict[int, list[FileInfo]] = defaultdict(list)
    for info in files:
        if info.size < min_size:
            continue  # 空文件 / 过小文件不参与
        if _is_protected(info.path, protected):
            continue
        try:
            info.path.stat()
        except OSError:
            continue  # 文件已被删除 / 无权限
        by_size[info.size].append(info)

    candidates = [infos for infos in by_size.values() if len(infos) >= 2]
    total_to_hash = sum(len(infos) for infos in candidates)

    # 第二步：只对候选文件做 SHA-256，按哈希分组
    by_hash: dict[str, list[FileInfo]] = defaultdict(list)
    hashed = 0
    for infos in candidates:
        for info in infos:
            digest = _sha256(info.path)
            if digest is not None:
                by_hash[digest].append(info)
            hashed += 1
            if on_progress is not None:
                on_progress(hashed, total_to_hash)

    # 第三步：整理输出（每组至少 2 个文件才算重复）
    groups: list[dict] = []
    for digest, infos in by_hash.items():
        if len(infos) < 2:
            continue
        infos.sort(key=lambda i: (i.modified, str(i.path).lower()))
        files_out = []
        for index, info in enumerate(infos):
            files_out.append(
                {
                    "path": str(info.path),
                    "size": info.size,
                    "modified": info.modified.isoformat(timespec="seconds"),
                    "keep": index == 0,  # 修改时间最早的视为原始文件，建议保留
                }
            )
        groups.append(
            {
                "sha256": digest,
                "size": infos[0].size,
                "files": files_out,
                "wasted_bytes": infos[0].size * (len(files_out) - 1),
            }
        )

    groups.sort(key=lambda g: g["wasted_bytes"], reverse=True)
    return groups


def delete_files(
    paths: list[Path | str],
    confirm: bool = False,
) -> tuple[int, list[str]]:
    """把文件送进回收站（不是永久删除）。

    双重保险：必须显式传 confirm=True 才执行。界面上要先弹确认框，
    用户点了「确定」之后再以 confirm=True 调用。

    Returns:
        (成功删除的数量, 出错信息列表)——单个文件失败不影响其余文件
    """
    if not confirm:
        raise ValueError(
            "删除重复文件必须先经用户确认：请弹窗确认后以 confirm=True 调用"
        )

    try:
        from send2trash import send2trash
    except ImportError as exc:  # pragma: no cover - 依赖缺失提示
        raise RuntimeError(
            "缺少 send2trash，请执行：pip install Send2Trash"
        ) from exc

    deleted = 0
    errors: list[str] = []
    for raw in paths:
        path = Path(raw)
        try:
            if not path.exists():
                raise FileNotFoundError(f"文件不存在：{path}")
            send2trash(str(path))
            deleted += 1
        except Exception as exc:  # noqa: BLE001 - 逐文件容错
            errors.append(f"{path}: {exc}")
    return deleted, errors
