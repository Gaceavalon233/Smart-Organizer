"""成员 D：重复文件检测测试。

覆盖团队验收清单里的「重复检测：识别相同内容」、保护目录排除，
以及「删除必须确认 + 走回收站」的安全约束。
"""

from datetime import datetime
from pathlib import Path

import pytest

from core import duplicate_detector
from core.duplicate_detector import delete_files, find_duplicates
from core.models import FileInfo


def _info(path: Path) -> FileInfo:
    st = path.stat()
    return FileInfo(
        path=path,
        size=st.st_size,
        modified=datetime.fromtimestamp(st.st_mtime),
        extension=path.suffix.lower(),
        category="其他",
    )


@pytest.fixture()
def tree(tmp_path):
    """a.txt / b.txt 内容相同，c.txt 内容不同。"""
    (tmp_path / "a.txt").write_text("hello world", encoding="utf-8")
    (tmp_path / "b.txt").write_text("hello world", encoding="utf-8")
    (tmp_path / "c.txt").write_text("different content", encoding="utf-8")
    return tmp_path


def test_groups_files_with_same_content(tree):
    # 显式传空保护名单：不依赖真实机器的 get_protected_dirs()
    # （本机保护名单含 AppData\Local，pytest 临时目录恰好在它下面）
    groups = find_duplicates(
        [_info(p) for p in tree.glob("*.txt")], protected_dirs=[]
    )

    assert len(groups) == 1
    group = groups[0]
    assert len(group["sha256"]) == 64  # SHA-256 十六进制长度
    assert len(group["files"]) == 2

    names = {Path(f["path"]).name for f in group["files"]}
    assert names == {"a.txt", "b.txt"}

    keeps = [f for f in group["files"] if f["keep"]]
    assert len(keeps) == 1  # 每组只建议保留一个
    assert group["wasted_bytes"] == group["size"] * 1


def test_unique_size_files_are_skipped(tree):
    """大小唯一的文件不可能是重复，不产生分组。"""
    groups = find_duplicates([_info(tree / "c.txt")], protected_dirs=[])
    assert groups == []


def test_protected_dirs_are_excluded(tree, monkeypatch):
    """保护目录里的重复文件不算——防止把游戏/程序文件当重复误删。"""
    protected = tree / "protected"
    protected.mkdir()
    (protected / "x.bin").write_bytes(b"same bytes")
    (protected / "y.bin").write_bytes(b"same bytes")

    monkeypatch.setattr(
        duplicate_detector, "get_protected_dirs", lambda: [str(protected)]
    )
    files = [_info(p) for p in tree.rglob("*") if p.is_file()]

    groups = find_duplicates(files)
    assert len(groups) == 1
    names = {Path(f["path"]).name for f in groups[0]["files"]}
    assert names == {"a.txt", "b.txt"}  # 不含 protected 里的 x/y


def test_delete_requires_confirmation(tree):
    """不确认就删除 → 直接抛错，双保险的第一层。"""
    with pytest.raises(ValueError, match="确认"):
        delete_files([tree / "a.txt"])


def test_delete_moves_to_trash(tree):
    """确认后删除走回收站，文件从原位置消失。"""
    pytest.importorskip("send2trash")

    target = tree / "a.txt"
    deleted, errors = delete_files([target], confirm=True)

    assert deleted == 1
    assert errors == []
    assert not target.exists()  # 已被移入回收站


def test_delete_reports_missing_file(tree):
    """删除不存在的文件：计入 errors，不影响其余文件。"""
    pytest.importorskip("send2trash")

    deleted, errors = delete_files(
        [tree / "not_here.txt", tree / "a.txt"], confirm=True
    )
    assert deleted == 1
    assert len(errors) == 1
    assert "not_here.txt" in errors[0]


def test_empty_files_skipped_by_default(tree):
    """默认跳过空文件：几十个 0 字节文件刷屏重复列表没有价值。"""
    (tree / "e1.txt").write_bytes(b"")
    (tree / "e2.txt").write_bytes(b"")

    groups = find_duplicates(
        [_info(p) for p in tree.glob("*.txt")], protected_dirs=[]
    )
    names = {Path(f["path"]).name for g in groups for f in g["files"]}
    assert names == {"a.txt", "b.txt"}  # 不含两个空文件


def test_empty_files_included_when_min_size_zero(tree):
    """min_size=0 时空文件也参与检测。"""
    (tree / "e1.txt").write_bytes(b"")
    (tree / "e2.txt").write_bytes(b"")

    groups = find_duplicates(
        [_info(p) for p in tree.glob("*.txt")],
        protected_dirs=[],
        min_size=0,
    )
    empty_group = [g for g in groups if g["size"] == 0]
    assert len(empty_group) == 1
    names = {Path(f["path"]).name for f in empty_group[0]["files"]}
    assert names == {"e1.txt", "e2.txt"}
