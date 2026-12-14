# Smart-Organizer 引擎接口说明

> **给谁看**：成员 B / C / D / E
> **代码位置**：`core/engine_api.py`（接口）、`core/models.py`（数据结构）、`gui/main_window.py`（挂载契约）
> **分支**：`develop`（`feature/engine` 已合入）
> **状态**：接口签名已冻结；六个接口均已实现，22 个单元测试通过；界面挂载契约见第五节

---

## 一、一句话原则

**界面和业务代码只调用 `core` 里的函数，任何人不要直接 `import organize`。**

organize 是底层引擎，只有成员 A 碰它。你们要文件列表、要预览结果、要执行结果，
全部通过下面这 6 个接口拿。

```python
from core import (
    scan_folder,        # 扫描文件夹
    validate_rule,      # 校验规则
    simulate_run,       # 模拟预览
    execute_run,        # 正式执行
    get_protected_dirs, # 保护目录名单
    recommend_rules,    # 智能推荐
)
from core import FileInfo, PlannedAction, ExecutionResult, ActionType, ActionStatus
```

---

## 二、接口总览

| 接口 | 干什么 | 主要调用方 | 实现方 |
|---|---|---|---|
| `scan_folder` | 扫描文件夹，返回文件信息列表 | B（文件浏览页） | A |
| `validate_rule` | 校验 YAML 规则是否合法 | C（规则编辑器） | A |
| `simulate_run` | 模拟执行，返回操作计划（不动磁盘） | E（预览页） | A |
| `execute_run` | 正式执行整理，返回结果汇总 | E（执行页）/ D（存历史） | A |
| `get_protected_dirs` | 自动检测游戏/应用/系统保护目录 | D（重复文件清理） | A（可与 D 协商） |
| `recommend_rules` | 按文件名模式推荐规则 | C（规则编辑器） | A（可与 C 协商） |

---

## 三、数据结构（返回值长什么样）

### 3.1 FileInfo — 单个文件信息

`scan_folder` 返回的就是 `list[FileInfo]`。

| 字段 | 类型 | 说明 |
|---|---|---|
| `path` | `Path` | 文件完整路径 |
| `size` | `int` | 字节大小 |
| `modified` | `datetime` | 最后修改时间 |
| `extension` | `str` | 扩展名，**含点**，如 `".pdf"` |
| `category` | `str` | 分类文本，默认 `"其他"`（图片/文档/视频/…） |

```python
FileInfo(
    path=Path("D:/资料/实验报告.docx"),
    size=245760,
    modified=datetime(2026, 12, 1, 10, 30),
    extension=".docx",
    category="文档",
)
```

### 3.2 PlannedAction — 一条操作计划

`simulate_run` 返回 `list[PlannedAction]`，成员 E 的预览表格直接遍历渲染。

| 字段 | 类型 | 说明 |
|---|---|---|
| `action_type` | `ActionType` | 操作类型枚举 |
| `source` | `Path` | 源文件路径 |
| `destination` | `Path \| None` | 目标路径；**删除操作时为 None** |
| `status` | `ActionStatus` | 状态，预览阶段一律为 `PENDING` |
| `message` | `str` | 冲突/失败原因说明，正常时为空 |

```python
PlannedAction(
    action_type=ActionType.MOVE,
    source=Path("D:/资料/实验报告.docx"),
    destination=Path("D:/整理/实验文件/实验报告.docx"),
    status=ActionStatus.PENDING,
    message="",
)
```

### 3.3 ExecutionResult — 一次执行的结果汇总

`execute_run` 返回它；成员 D 拿它写 `history` / `history_item` 表，E 拿它渲染结果页。

| 字段 | 类型 | 说明 |
|---|---|---|
| `task_id` | `str` | 任务唯一标识 |
| `started_at` | `datetime` | 开始时间 |
| `finished_at` | `datetime \| None` | 结束时间 |
| `total` | `int` | 总操作数 |
| `success_count` | `int` | 成功数 |
| `failed_count` | `int` | 失败数 |
| `actions` | `list[PlannedAction]` | 每条操作及其最终状态 |
| `log` | `str` | 完整日志文本，直接存历史表 |

### 3.4 两个枚举

```python
class ActionType(str, Enum):
    MOVE = "move"      # 移动
    COPY = "copy"      # 复制
    DELETE = "delete"  # 删除（走回收站）

class ActionStatus(str, Enum):
    PENDING = "pending"  # 预览阶段待执行
    SUCCESS = "success"  # 执行成功
    FAILED = "failed"    # 执行失败
    SKIPPED = "skipped"  # 冲突跳过
```

**用枚举，不要自己写字符串**。比较时写 `p.action_type == ActionType.MOVE`，
显示时写 `p.action_type.value`（得到 `"move"` 这种字符串）。

---

## 四、逐个接口说明

### 4.1 `scan_folder` — 扫描文件夹（B 用）

```python
scan_folder(
    folder: Path,
    recursive: bool = True,
    exclude_dirs: list[str] | None = None,
) -> list[FileInfo]
```

- **只读**，不会改动任何文件
- `folder`：根目录，`Path` 类型
- `recursive`：是否递归子文件夹
- `exclude_dirs`：排除的目录名列表（游戏/应用/系统保护名单），先按"目录名字符串"传

**B 的用法示例：**

```python
from core import scan_folder
from pathlib import Path

files = scan_folder(Path("D:/资料"), recursive=True, exclude_dirs=["Steam", "Windows"])
for f in files:
    print(f.path.name, f.size, f.extension, f.modified)
```

> 注意：扫描可能耗时，**必须放到后台线程**（`QThread` 或 `QRunnable`），
> 否则主界面会卡死。

---

### 4.2 `validate_rule` — 校验规则（C 用）

```python
validate_rule(yaml_content: str) -> tuple[bool, str]
```

- `yaml_content`：**规则 YAML 文本字符串**（不是文件路径、不是 dict）
- 返回 `(是否合法, 错误信息)`，合法时第二个元素为空字符串

**C 的用法示例：**

```python
from core import validate_rule

ok, msg = validate_rule(yaml_text)
if not ok:
    self.show_error_message(msg)   # 界面上直接提示，别等执行才报错
```

> 建议：规则编辑器里用户一改表单就调一次，实时显示"✓ 规则有效"或红字报错。

---

### 4.3 `simulate_run` — 模拟预览（E 用）

```python
simulate_run(yaml_content: str, simulate: bool = True) -> list[PlannedAction]
```

- **不改动磁盘**，只是把"会发生什么"返回给你
- `simulate` 参数保留恒为 `True`，不用管

**E 的用法示例：**

```python
from core import simulate_run

plans = simulate_run(yaml_text)
for p in plans:
    print(f"{p.source}  ->  {p.destination}  [{p.action_type.value}]")
```

> 预览表格三列就够：源路径、目标路径、操作类型。删除操作 `destination` 为 None，显示成 "→ 回收站"。

---

### 4.4 `execute_run` — 正式执行（E / D 用）

```python
execute_run(
    yaml_content: str,
    *,
    token: str | None = None,
    force: bool = False,
) -> ExecutionResult
```

- **会真的移动文件**
- **受「先模拟后执行」约束**：必须先 `simulate_run` 预览**同一份 YAML**，否则抛 `PermissionError`。这是代码级约束，不是口头约定。
- 执行一次后预览记录立即作废，想再执行需要重新预览。
- `token`：可选。传预览页拿到的 `preview_token(yaml_text)`，额外校验「预览的规则」和「执行的规则」是同一份。
- `force=True`：只在脚本 / 测试里显式跳过校验，**GUI 不要传**。
- 返回 `ExecutionResult`

**E 的用法示例：**

```python
from core import execute_run, preview_token, simulate_run

planned = simulate_run(yaml_text)      # 1. 先预览（这一步同时登记）
token = preview_token(yaml_text)       # 2. 记下指纹，防界面拿错规则
# ... 用户点「确认执行」 ...
result = execute_run(yaml_text, token=token)
print(f"成功 {result.success_count}，失败 {result.failed_count}")
```

**被拒绝的三种情况**（都抛 `PermissionError`，磁盘不会被改动）：

| 情况 | 拦的是什么 |
|---|---|
| 从未 `simulate_run` 过 | 绕过预览直接删改文件 |
| 预览后 YAML 被改过 | 用户看到的计划是 A，实际执行的是 B |
| `token` 与 YAML 不符 | 界面把别的规则传了进来 |

**D 的用法示例（存历史）：**

```python
result = execute_run(yaml_text, token=token)
# history 表：result.task_id / started_at / finished_at / 计数 / result.log
# history_item 表：遍历 result.actions，逐条存 source / destination / status
```

---

### 4.5 `get_protected_dirs` — 保护目录名单（D 用）

```python
get_protected_dirs() -> list[str]
```

- 自动读取注册表、Steam 库配置等，返回游戏/应用/系统目录列表
- **D 的重复文件清理必须调用它**，把结果当作排除名单，否则会把游戏文件当"重复"误删

**D 的用法示例：**

```python
from core import get_protected_dirs

protected = get_protected_dirs()
# 清理重复文件时，路径落在 protected 里的直接跳过
```

---

### 4.6 `recommend_rules` — 智能推荐（C 用）

```python
recommend_rules(files: Iterable[Path | str | FileInfo],
                min_support: int = 3, max_rules: int = 5) -> list[dict]
```

**`files` 直接传扫描结果就行**——`scan_folder()` 返回的 `list[FileInfo]`、
`list[Path]`、路径字符串都接受，不需要手动转 `Path`。

返回 dict 列表，每个 dict 字段固定：

| key | 类型 | 说明 |
|---|---|---|
| `name` | `str` | 推荐规则名，如 "按实验归类" |
| `filter_config` | `dict` | organize 兼容的过滤器配置 |
| `matched_files` | `list[Path]` | 命中的文件列表 |
| `matched_count` | `int` | 命中数量 |
| `confidence` | `float` | 置信度 0~1，界面可显示成百分比 |
| `reason` | `str` | 推荐理由，如 "检测到 4 个文件包含'实验'" |
| `source` | `str` | `name`（按文件名）或 `extension`（按扩展名） |

**C 的用法示例：**

```python
from core import recommend_rules, scan_folder

infos = scan_folder(folder)          # list[FileInfo]，直接传
for s in recommend_rules(infos):
    # 界面卡片：s["reason"] + [采用并编辑] 按钮
    # 点"采用"时把 s["filter_config"] 填进规则表单
    pass
```

**生成的规则自带安全排除名单**

`suggestion_to_yaml()` 产出的 YAML 会写入 `exclude_dirs`（Windows / Program Files /
ProgramData / `.git` / `node_modules` / `venv` 等 14 项）。

organize 自身只默认排除 `.git` / `.svn`，不注入的话「整理 C 盘」这类规则会扫进系统目录。

```python
from core import suggestion_to_yaml

yaml_text = suggestion_to_yaml(s, location=src, destination=dst)

# 想额外挡掉某个目录（例如具体的游戏库）：
yaml_text = suggestion_to_yaml(
    s, location=src, destination=dst, exclude_dirs=["SteamLibrary"]
)
```

---

## 五、界面挂载契约（成员 B 必须提供）

> 这一节不是 `core/` 的接口，而是**界面层**的协作契约，由 A 定义。
> 目的：C / D / E 各自写好的页面能挂进主窗口，**不需要修改 `gui/main_window.py`**。

### 5.1 页面位置与索引

五个页面位置固定，`MainWindow` 必须用**类属性常量**暴露索引，其他人不要直接写数字：

```python
class MainWindow(QMainWindow):
    PAGE_DASHBOARD = 0   # 首页仪表盘   —— B
    PAGE_SCAN      = 1   # 文件扫描     —— B
    PAGE_RULES     = 2   # 规则管理     —— C
    PAGE_PREVIEW   = 3   # 整理预览     —— E
    PAGE_HISTORY   = 4   # 历史记录     —— D
```

### 5.2 挂载方法

```python
def register_page(self, index: int, widget: QWidget) -> None:
    """把页面组件挂到指定位置，替换该位置的占位页。"""
```

必须满足：

- `MainWindow.__init__` 执行完就能调用，**不依赖任何用户操作**
- 内部把 `QStackedWidget` 里该索引的占位页换成新页，**索引保持不变**（导航按钮顺序不能乱）
- 同一个 `index` 重复注册视为覆盖，后注册的生效
- 主窗口**不介入**页面内部逻辑，只负责挂载

### 5.3 各成员怎么接

```python
from gui.main_window import MainWindow

window = MainWindow()

# 成员 B：自己的两个页面
window.register_page(MainWindow.PAGE_DASHBOARD, Dashboard())
window.register_page(MainWindow.PAGE_SCAN, ScanPage())

# 成员 C：规则编辑器
window.register_page(MainWindow.PAGE_RULES, RuleEditorPage())

# 成员 E：预览页
window.register_page(MainWindow.PAGE_PREVIEW, PreviewPage())

# 成员 D：历史记录
window.register_page(MainWindow.PAGE_HISTORY, HistoryPage(db_path))

window.show()
```

> **谁来拼装**：由成员 E 在打包时写统一的入口 `main.py`，在里面完成全部
> `register_page` 调用。各页面模块之间**互相不 import**，避免循环依赖。

### 5.4 页面组件的通用要求

所有页面组件（B/C/D/E 都一样）：

1. 继承 `QWidget`，构造函数**不接收** `MainWindow` 参数 —— 避免和主窗口强耦合
2. 耗时操作（扫描、执行）自己开 `QThread`，不许阻塞主线程，否则界面卡死
3. 需要跨页面通信时用 Qt 信号（`Signal`），不要直接持有别的页面对象
4. 出错用 `QMessageBox` 提示，不要把异常抛给主窗口

---

## 六、按人分工的行动清单

### 成员 B — GUI 首页 + 文件扫描
- [ ] 主窗口提供 `PAGE_*` 索引常量和 `register_page(index, widget)`（**见第五节**，C/D/E 都在等这个）
- [ ] 调 `scan_folder` 拿文件列表
- [ ] `FileInfo.path / size / extension / modified / category` 渲染成表格
- [ ] 扫描放后台线程，主窗口不卡
- [ ] 首页统计：按 `extension` 或 `category` 分组计数

### 成员 C — 规则管理
- [ ] 规则编辑器生成 YAML 字符串
- [ ] 每次改动调 `validate_rule` 实时校验
- [ ] 智能推荐面板调 `recommend_rules`，展示 `reason` / `confidence`
- [ ] "采用"按钮把 `filter_config` 回填表单

### 成员 D — 数据库 + 重复检测
- [ ] 建 SQLite 四张表（rules / history / history_item / duplicate）
- [ ] `execute_run` 的返回值拆开存 history + history_item
- [ ] 重复检测前调 `get_protected_dirs`，拿到保护名单做排除
- [ ] 删除重复文件走回收站（`send2trash`，organize 已依赖）

### 成员 E — 预览 + 测试 + 打包
- [ ] 预览页遍历 `simulate_run` 返回的 `PlannedAction` 列表
- [ ] 确认后才调 `execute_run`
- [ ] 结果页展示 `ExecutionResult` 的计数和失败明细
- [ ] 测试用例覆盖 6 个接口
- [ ] 最后 PyInstaller 打包

---

## 七、必须知道的几个坑

1. **包名是 `organize-tool`，不是 `organize`**
   ```bash
   pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
   ```
   国内直接连 PyPI 只有十几 KB/s，**必须加清华源**。

2. **`subfolders` 在 3.4.0 已废弃**，递归用 `max_depth`（详见 `docs/engine_notes.md`）。
   如果你们要手写 YAML，别照着老教程写 `subfolders: true`。

3. **先模拟、后执行**：任何写磁盘的操作都必须先 `simulate_run`，用户确认后才能 `execute_run`。

4. **接口已实现，不再是 stub**：六个接口都有真实实现，可以直接调用。
   如果想脱离真实目录做界面调试，用 `examples/mock_data.py` 里的
   `mock_files()` / `mock_actions()` / `mock_result()` / `mock_suggestions()`，
   它们返回的对象类型和真实接口完全一致，换真调用时界面代码不用改。

5. **提交规矩**：各自在自己的 `feature/xxx` 分支提交，完成后提 PR 给 A 审核合并到 `develop`。
   不要直接推 `main`。

---

## 八、接口要改怎么办

接口签名**已经冻结**。如果你开发中发现某个字段不够用（比如 `FileInfo` 想要个 `hash` 字段），
**不要自己改 `core/models.py`**，先在群里说，由 A 统一改签名并通知所有人。
否则五个人各改各的，最后合不上。

---

> 有疑问直接在群里 @ 成员 A。这份文档随接口更新会同步修改。
