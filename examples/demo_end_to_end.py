"""端到端演示：扫描 → 推荐规则 → 模拟预览 → 正式整理。

全程在系统临时目录里进行，跑完自动清理，不会碰到你的真实文件。

运行：
    .venv/Scripts/python.exe examples/demo_end_to_end.py
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

# 允许从仓库根目录直接运行本脚本
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import (  # noqa: E402
    execute_run,
    get_protected_dirs,
    recommend_rules,
    scan_folder,
    simulate_run,
    summarize,
)
from core.rule_recommender import suggestion_to_yaml  # noqa: E402

#: 造一批有代表性的假文件
SAMPLE_FILES = [
    "物理实验报告.docx",
    "化学实验数据.xlsx",
    "生物实验笔记.md",
    "大学物理实验指导.pdf",
    "普通文档.pdf",
    "照片.jpg",
    "课程安排.txt",
]


def build_sandbox() -> tuple[Path, Path]:
    """在临时目录里建 inbox / out 两个文件夹并放入假文件。"""
    root = Path(tempfile.mkdtemp(prefix="smart_organizer_demo_"))
    inbox = root / "inbox"
    out = root / "out"
    inbox.mkdir()
    out.mkdir()
    for name in SAMPLE_FILES:
        (inbox / name).write_text(f"模拟内容：{name}", encoding="utf-8")
    return inbox, out


def main() -> None:
    inbox, out = build_sandbox()
    print(f"测试目录：{inbox.parent}\n")

    try:
        # ---- 1. 扫描 ----
        files = scan_folder(inbox)
        print(f"【1】扫描完成，共 {len(files)} 个文件")
        for category, stat in summarize(files).items():
            print(f"     {category}: {stat['count']} 个，{stat['size']} 字节")
        print()

        # ---- 2. 智能推荐 ----
        suggestions = recommend_rules([f.path for f in files], min_support=2)
        print(f"【2】推荐 {len(suggestions)} 条规则")
        for index, item in enumerate(suggestions[:3], start=1):
            print(
                f"     {index}. {item['name']}  置信度 {item['confidence']:.0%}"
                f"  命中 {item['matched_count']} 个"
            )
            print(f"        理由：{item['reason']}")
        print()

        if not suggestions:
            print("没有可推荐的规则，演示结束")
            return

        # ---- 3. 用第一条推荐生成规则 YAML ----
        yaml_text = suggestion_to_yaml(
            suggestions[0],
            location=str(inbox),
            destination=str(out),
        )
        print("【3】根据推荐生成的规则：")
        print("\n".join("     " + line for line in yaml_text.splitlines()))
        print()

        # ---- 4. 模拟预览 ----
        planned = simulate_run(yaml_text)
        print(f"【4】模拟预览：计划处理 {len(planned)} 个文件（磁盘未改动）")
        for action in planned:
            dest = action.destination.name if action.destination else "-"
            print(f"     {action.source.name}  →  {dest}")
        print(f"     此时 inbox 仍有 {len(list(inbox.iterdir()))} 个文件")
        print()

        # ---- 5. 正式执行 ----
        result = execute_run(yaml_text)
        print(
            f"【5】执行完成：成功 {result.success_count} 个，"
            f"失败 {result.failed_count} 个，任务号 {result.task_id}"
        )
        print(f"     inbox 剩余：{[p.name for p in inbox.iterdir()]}")
        print(f"     out 内容：{[p.name for p in out.iterdir()]}")
        print()

        # ---- 6. 保护目录检测 ----
        protected = get_protected_dirs()
        print(f"【6】自动检测到 {len(protected)} 个保护目录，例如：")
        for path in protected[:6]:
            print(f"     {path}")
        print(f"     ……（完整名单供重复文件清理排除使用）")

    finally:
        shutil.rmtree(inbox.parent, ignore_errors=True)
        print("\n临时目录已清理")


if __name__ == "__main__":
    main()
