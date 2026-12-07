"""六个核心接口的基础测试（成员 A 负责）。

测试全部在 pytest 的临时目录里进行，不会碰到任何真实文件。
运行：
    .venv/Scripts/python.exe -m pytest
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core import (
    ActionStatus,
    ActionType,
    execute_run,
    get_protected_dirs,
    recommend_rules,
    scan_folder,
    simulate_run,
    summarize,
    validate_rule,
)
from core.rule_recommender import suggestion_to_yaml


def _touch(folder: Path, *names: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text("x", encoding="utf-8")


@pytest.fixture()
def sandbox(tmp_path: Path) -> tuple[Path, Path]:
    """建一个 inbox/out 的测试场地。"""
    inbox = tmp_path / "inbox"
    out = tmp_path / "out"
    _touch(
        inbox,
        "物理实验报告.docx",
        "化学实验数据.xlsx",
        "普通文档.pdf",
        "照片.jpg",
    )
    out.mkdir()
    return inbox, out


def _rule_yaml(src: Path, dst: Path, keyword: str = "实验") -> str:
    """生成一条「名称包含关键字 → 移动」的规则。

    路径统一用正斜杠（as_posix），避免 Windows 反斜杠在 YAML
    双引号字符串里被当成转义符。
    """
    return (
        "rules:\n"
        '  - name: "测试规则"\n'
        "    locations:\n"
        f'      - path: "{src.as_posix()}"\n'
        "        max_depth: 5\n"
        "    filters:\n"
        "      - name:\n"
        f"          contains: [{keyword}]\n"
        "          case_sensitive: false\n"
        "    actions:\n"
        f'      - move: "{dst.as_posix()}"\n'
    )


# ---------------------------------------------------------------------------
# scan_folder
# ---------------------------------------------------------------------------


def test_scan_folder_returns_files_with_metadata(sandbox):
    inbox, _ = sandbox
    files = scan_folder(inbox)

    assert len(files) == 4
    names = {f.path.name for f in files}
    assert names == {"物理实验报告.docx", "化学实验数据.xlsx", "普通文档.pdf", "照片.jpg"}

    doc = next(f for f in files if f.path.name == "普通文档.pdf")
    assert doc.extension == ".pdf"
    assert doc.category == "文档"
    assert doc.size > 0


def test_scan_folder_categorizes(sandbox):
    inbox, _ = sandbox
    files = scan_folder(inbox)
    categories = {f.path.name: f.category for f in files}

    assert categories["照片.jpg"] == "图片"
    assert categories["化学实验数据.xlsx"] == "文档"


def test_scan_folder_non_recursive(tmp_path):
    root = tmp_path / "root"
    _touch(root, "a.txt")
    _touch(root / "sub", "b.txt")

    recursive = scan_folder(root, recursive=True)
    flat = scan_folder(root, recursive=False)

    assert len(recursive) == 2
    assert len(flat) == 1
    assert flat[0].path.name == "a.txt"


def test_scan_folder_excludes_directory_by_name(tmp_path):
    root = tmp_path / "root"
    _touch(root, "keep.txt")
    _touch(root / "SteamLibrary", "game.dll")

    files = scan_folder(root, exclude_dirs=["SteamLibrary"])

    assert [f.path.name for f in files] == ["keep.txt"]


def test_scan_folder_excludes_directory_by_absolute_path(tmp_path):
    root = tmp_path / "root"
    _touch(root, "keep.txt")
    _touch(root / "games" / "inner", "game.dll")

    files = scan_folder(root, exclude_dirs=[str(root / "games")])

    assert [f.path.name for f in files] == ["keep.txt"]


def test_scan_folder_raises_for_missing_dir(tmp_path):
    with pytest.raises(FileNotFoundError):
        scan_folder(tmp_path / "不存在")


def test_scan_folder_raises_for_file(tmp_path):
    target = tmp_path / "a.txt"
    target.write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        scan_folder(target)


def test_summarize_counts_by_category(sandbox):
    inbox, _ = sandbox
    summary = summarize(scan_folder(inbox))

    assert summary["文档"]["count"] == 3
    assert summary["图片"]["count"] == 1
    assert summary["文档"]["size"] > 0


# ---------------------------------------------------------------------------
# validate_rule
# ---------------------------------------------------------------------------


def test_validate_rule_accepts_valid_yaml(sandbox):
    inbox, out = sandbox
    ok, message = validate_rule(_rule_yaml(inbox, out))

    assert ok is True
    assert message == ""


def test_validate_rule_rejects_empty():
    ok, message = validate_rule("")

    assert ok is False
    assert "空" in message


def test_validate_rule_rejects_unknown_field(sandbox):
    inbox, out = sandbox
    bad = _rule_yaml(inbox, out).replace("max_depth: 5", "subfolders: true")

    ok, message = validate_rule(bad)

    assert ok is False
    assert message


# ---------------------------------------------------------------------------
# simulate_run
# ---------------------------------------------------------------------------


def test_simulate_run_plans_without_touching_disk(sandbox):
    inbox, out = sandbox
    before = sorted(p.name for p in inbox.iterdir())

    actions = simulate_run(_rule_yaml(inbox, out))

    assert len(actions) == 2
    assert {a.source.name for a in actions} == {"物理实验报告.docx", "化学实验数据.xlsx"}
    assert all(a.action_type is ActionType.MOVE for a in actions)
    for action in actions:
        assert action.destination is not None
        assert action.destination.parent in (out, out.resolve())
    # 关键：模拟阶段磁盘一个文件都没动
    assert sorted(p.name for p in inbox.iterdir()) == before
    assert list(out.iterdir()) == []


def test_simulate_run_refuses_real_execution(sandbox):
    inbox, out = sandbox

    with pytest.raises(ValueError):
        simulate_run(_rule_yaml(inbox, out), simulate=False)


# ---------------------------------------------------------------------------
# execute_run
# ---------------------------------------------------------------------------


def test_execute_run_moves_matching_files(sandbox):
    inbox, out = sandbox

    result = execute_run(_rule_yaml(inbox, out))

    assert result.success_count == 2
    assert result.failed_count == 0
    assert result.total == 2
    assert result.task_id
    assert result.finished_at is not None
    assert "Move to" in result.log

    remaining = {p.name for p in inbox.iterdir()}
    moved = {p.name for p in out.iterdir()}
    assert remaining == {"普通文档.pdf", "照片.jpg"}
    assert moved == {"物理实验报告.docx", "化学实验数据.xlsx"}

    assert all(a.status is ActionStatus.SUCCESS for a in result.actions)


def test_execute_run_keeps_non_matching_files(sandbox):
    inbox, out = sandbox

    execute_run(_rule_yaml(inbox, out, keyword="这份关键字不存在"))

    assert len(list(inbox.iterdir())) == 4
    assert list(out.iterdir()) == []


def test_execute_run_third_party_flow_simulation_then_execution(sandbox):
    """验证「先预览、后执行」的完整链路与结果一致性。"""
    inbox, out = sandbox
    yaml_text = _rule_yaml(inbox, out)

    planned = simulate_run(yaml_text)
    result = execute_run(yaml_text)

    assert {a.source.name for a in planned} == {a.source.name for a in result.actions}
    assert result.success_count == len(planned)


# ---------------------------------------------------------------------------
# recommend_rules
# ---------------------------------------------------------------------------


def test_recommend_rules_finds_common_keyword(tmp_path):
    folder = tmp_path / "docs"
    _touch(
        folder,
        "物理实验报告.docx",
        "化学实验数据.xlsx",
        "生物实验笔记.md",
        "普通文档.pdf",
    )

    suggestions = recommend_rules([p for p in folder.iterdir()])

    assert suggestions
    top = suggestions[0]
    assert top["source"] == "name"
    assert top["filter_config"] == {
        "name": {"contains": ["实验"], "case_sensitive": False}
    }
    assert top["matched_count"] == 3
    assert 0 < top["confidence"] <= 1
    assert "实验" in top["reason"]


def test_recommend_rules_respects_min_support(tmp_path):
    folder = tmp_path / "docs"
    _touch(folder, "a实验.txt", "b其他.txt")

    suggestions = recommend_rules([p for p in folder.iterdir()], min_support=3)

    assert all(s["matched_count"] >= 2 for s in suggestions)
    assert not any("实验" in s["name"] for s in suggestions)


def test_recommend_rules_extension_source(tmp_path):
    folder = tmp_path / "docs"
    _touch(folder, "a.pdf", "b.pdf", "c.pdf", "d.jpg")

    suggestions = recommend_rules([p for p in folder.iterdir()], min_support=3)

    ext_items = [s for s in suggestions if s["source"] == "extension"]
    assert ext_items
    assert ext_items[0]["filter_config"] == {"extension": ["pdf"]}


def test_recommend_rules_empty_input():
    assert recommend_rules([]) == []


def test_suggestion_to_yaml_is_valid(sandbox):
    """推荐结果拼出的 YAML 必须能被引擎校验通过——这是闭环验证。"""
    inbox, out = sandbox
    files = [f.path for f in scan_folder(inbox)]

    suggestion = recommend_rules(files, min_support=2)[0]
    yaml_text = suggestion_to_yaml(
        suggestion,
        location=str(inbox),
        destination=str(out),
    )

    ok, message = validate_rule(yaml_text)
    assert ok is True, message


# ---------------------------------------------------------------------------
# get_protected_dirs
# ---------------------------------------------------------------------------


def test_get_protected_dirs_returns_string_paths():
    dirs = get_protected_dirs()

    assert isinstance(dirs, list)
    assert all(isinstance(d, str) for d in dirs)
    # 结果必须是真实存在的目录，且不能是盘符根目录
    for d in dirs:
        path = Path(d)
        assert path.is_dir()
        assert path.parent != path
    # 去重
    assert len(dirs) == len(set(dirs))
