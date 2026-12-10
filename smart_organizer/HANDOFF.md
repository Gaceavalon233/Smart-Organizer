# 规则模块交接说明（成员 C 交付）

交付目录：`smart_organizer/`。本模块只做**规则编辑、规则列表、rule_data ↔ YAML 转换与 YAML 校验**；
文件整理的执行由成员 A 负责，主窗口集成由成员 B 负责。本模块不直接改动用户文件。

## 1. 文件清单

| 文件 | 作用 |
| --- | --- |
| `core/rule_manager.py` | rule_data ↔ YAML 双向转换、执行参数提取 |
| `core/rule_validator.py` | 复用 `organize.Config.from_string()` 做校验，错误翻成中文 |
| `gui/rule_editor.py` | 四组选项编辑器，实时预览 YAML |
| `gui/rule_list.py` | 规则列表的 JSON 存取、增删改、启用/停用 |
| `gui/rule_panel.py` | **装配好的面板**，B 直接放进主窗口即可 |
| `main.py` | 独立演示入口，不是最终主窗口 |
| `tests/` | 20 个单元测试（无头可跑） |

## 2. 运行与自测

```bat
E:\Python\python.exe E:\Python\大二学习\大二上大作业\smart_organizer\main.py
E:\Python\python.exe -m unittest discover -s E:\Python\大二学习\大二上大作业\smart_organizer\tests -v
```

依赖：`organize-tool 3.4.0`、`PyYAML`、`PySide6`、`pydantic`（当前 `E:\Python\python.exe` 已具备）。
换机器时若 `import organize` 失败，设环境变量 `ORGANIZE_REPO` 指向克隆仓库根目录
（即包含 `organize/organize/__init__.py` 的那一层）。模块也会自动识别当前工作目录
和各级父目录下的 `organize/` 仓库；若该目录被 Python 误当成 namespace package，
导入层会自动清理缓存后重试。

## 3. rule_data 契约（稳定接口）

```python
{
  "name": "整理 PDF",                 # str
  "location": ["D:/Downloads"],       # list[str]，多个目录
  "subfolders": False,                # bool
  "targets": "files",                 # "files" | "dirs"
  "filters": [
    {"type": "extension", "value": ["pdf"], "negate": False},
    {"type": "size", "value": [">500MB"]},
    {"type": "name", "value": {"contains": "报告"}},
    {"type": "lastmodified", "value": {"days": 30, "mode": "newer"}},
    {"type": "empty", "value": None},
    {"type": "duplicate", "value": {"detect_original_by": "first_seen"}},
  ],                                   # negate 可选；GUI 支持以上 6 种 filter
  "filter_mode": "all",               # "all" | "any" | "none"
  "actions": [
    {"type": "move", "dest": "D:/PDF/", "on_conflict": "rename_new"},
  ],                                   # 支持 move/copy/rename/trash/echo
  "tags": [],                          # set/list[str]，可选
  "enabled": True,                     # bool
  # 以下 4 项是执行参数，绝不写进 YAML：
  "simulate": True,
  "confirm_before_run": True,
  "run_tags": [],
  "skip_tags": [],
}
```

`duplicate` filter 是**按内容哈希查字节完全相同的文件**，`detect_original_by` 只决定
"同组里谁算原文件"，不是"按文件名找重复"。截图里的旧提示已更正。

## 4. 给成员 B：主窗口集成

```python
from smart_organizer import RulePanel

self.rule_panel = RulePanel()
layout.addWidget(self.rule_panel)

# 取当前编辑的规则 / 全部已保存规则
rule_data = self.rule_panel.current_rule_data()
rules = self.rule_panel.rules()

# 导出给执行端（会先校验每一条，返回 YAML 字符串；传 path 可写文件）
yaml_text = self.rule_panel.export_yaml()

# JSON 持久化（可选）
self.rule_panel.save_json("rules.json")
self.rule_panel.load_json("rules.json")
```

面板内部已接好 `列表选中 → 编辑器`、`保存当前规则 → 校验 → 写入列表`，
并对外发出 `ruleDataChanged(dict)` 与 `rulesChanged()` 信号。

也可以只用裸控件：`from smart_organizer import RuleEditor, RuleList`，
自己调用 `rule_list.upsert_rule(editor.get_rule_data())`。

## 5. 给成员 A：执行端对接

```python
from smart_organizer import execution_options, validate_yaml
from organize import Config

result = validate_yaml(yaml_text)          # 先校验
assert result.ok, result.errors
config = Config.from_string(yaml_text)
opts = execution_options(rule_data)         # simulate / confirm / tags / skip_tags
if opts.confirm_before_run:
    ...                                     # 这里做你自己的确认弹窗
config.execute(simulate=opts.simulate, tags=opts.tags, skip_tags=opts.skip_tags)
```

`split_execution_options(data)` 旧签名仍保留，返回 `(simulate, tags, skip_tags)`。
`rule_data_to_yaml(data)` 只生成单条规则的 YAML，`export_yaml()` 生成完整 `rules:` 配置。

## 6. 安全约定

- `simulate` 默认 `True`，GUI 的"执行前确认"默认勾选；执行端必须尊重这两个值。
- 严禁拿 `C:/` + 包含子文件夹 + `trash` 这类配置直接跑；先用小测试目录。
- `duplicate` + `trash` 会移走字节完全相同的副本，执行前先备份并预演。
- `Config.execute()` 会切换当前工作目录，主窗口调用后注意恢复。

## 7. 已知边界

- GUI 只暴露 6 种 filter / 5 种 action；用 YAML 手写的其他类型能被校验和导出，
  但 GUI 不支持编辑。
- `name` filter 在 GUI 里只暴露 `contains` 一种写法；复杂匹配请用 YAML 直接编辑。
- `tags` 保留在 rule_data 里供执行端使用，但 GUI 暂不提供编辑控件。
