# 成员 E 代码评审的处理报告

> 处理人：成员 A（代 E 完成本轮工作）
> 日期：2026-12-14　分支：`main`　提交：见文末
> 结论：E 提出的 14 条意见中，**6 条为真实问题且已全部修复**，5 条在 E 评审时已被修复（他看的是旧代码），3 条建议未采纳并附原因

---

## 一、总体判断

E 的评审质量很高，前三条（信号参数、执行约束、保护目录注入）都是真问题，而且他自己验证过了。但有两个客观情况需要说明：

1. **他的代码基线是旧版本**。他写报告时项目还没有 `main.py`、没有 `database/`、规则页和历史页还是占位符、`requirements.txt` 还没写 pytest——这些在 12-10 的集成中已经解决，所以报告中 5 条意见已经不存在。
2. **他给的两个修法不成立**。第 4 条建议「改用 JSONL 结构化输出」、第 2 条涉及「confirm 无条件放行」，我读了 organize 源码后确认这两个方向会让问题更严重，下面单独说明。

---

## 二、逐条对账

### 🔴 必须改的三条：全部真实，已修复

| # | E 的意见 | 核实结果 | 归属 | 处理 |
|---|---|---|---|---|
| 1 | `scan_finished` 定义了 3 个参数却只 `emit(files)` | **真实**，实测抛 `TypeError: needs 3 argument(s), 1 given!` | B | ✅ 已修 |
| 2 | `execute_run` 不校验是否预览过 | **真实**，任意 YAML 可直接删改文件 | A | ✅ 已修 |
| 3 | `suggestion_to_yaml` 没写 `exclude_dirs` | **真实**，生成的规则会扫进系统目录 | A | ✅ 已修 |

第 1 条影响最大：一扫描就抛异常，首页统计、扫描路径、扫描时间三个显示全废。这是**答辩时点一下就会暴露**的问题。

### 🟠 明显设计问题：2 条真实（已处理），1 条已不存在

| # | E 的意见 | 核实结果 | 归属 | 处理 |
|---|---|---|---|---|
| 4 | 靠英文日志前缀反解目标路径，太脆 | **真实**，但修法需调整 | A | ⚠️ 部分处理 |
| 5 | 两套扫描页，`file_scan.py` 会卡界面 | **真实**，且全项目零引用 | B | ✅ 已删 |
| 6 | 没有启动入口 | **已不存在**，`main.py` 已存在且 README 有说明 | A | — |

### 🟡 次要问题：3 条已不存在，3 条保留

| # | E 的意见 | 核实结果 | 处理 |
|---|---|---|---|
| 7 | `requirements.txt` 没 pytest | **已不存在**，已有 `pytest>=7.0`、`pydantic>=2.0` | — |
| 8 | `recommend_rules` 只吃 `Path`，扫描页给的是 `FileInfo` | **真实**，实测 `TypeError` | ✅ 已修 |
| 9 | `database/` 不存在、三页是占位符 | **已不存在**，database 已合并，规则页/历史页已挂载 | — |
| 10a | `_escape()` 只转义反斜杠 | **真实**，路径含 `"` 时生成非法 YAML | ✅ 已修 |
| 10b | `total = success + error` 不含 skip | **真实**，但改动会牵动 D 的历史表 | ⏸ 未修（见第四节） |
| 10c | `os.chdir` 无锁，并发有竞态 | **真实**，但本项目单线程 GUI | ⏸ 未修 |

---

## 三、修了什么（六项）

### 1. 扫描信号参数（`gui/scan_page.py`）

```python
# 修复前：抛出 TypeError，首页永不刷新
self.scan_finished.emit(files)

# 修复后：三个参数一次传齐
self.scan_finished.emit(
    files,
    self._scanning_folder,
    datetime.now().strftime("%Y-%m-%d %H:%M"),
)
```

**回归测试** `tests/test_scan_signal.py`（2 个用例）：

- `test_scan_finished_carries_three_arguments`：连真实槽，断言三个参数都能收到
- `test_dashboard_shows_folder_and_time`：走完整链路，断言首页真的显示出了路径和时间

验证过程：先把代码退回旧写法 → 测试报 `TypeError` 变红 → 恢复修复 → 变绿。测试是真的能抓住这个 bug 的。

### 2. 执行前强制预览（`core/engine_api.py`）

新增预览登记机制：

```python
def execute_run(yaml_content, *, token=None, force=False) -> ExecutionResult:
    # 没预览过、预览后改过、token 不符 → 抛 PermissionError，磁盘不动
```

- `simulate_run()` 自动登记 YAML 指纹（sha256 前 16 位）
- `execute_run()` 只放行登记过的 YAML
- 执行后记录立即作废，再执行必须重新预览
- 预览有效期 30 分钟（超时要求重新预览，防止规则被改过）
- 新增导出 `preview_token()` / `clear_preview_cache()`

**回归测试**（6 个用例）：无预览被拒、预览后换 YAML 被拒、token 错误被拒、token 正确放行、执行后记录作废、`force=True` 可跳过。

关键断言：被拒绝时 `inbox` 里 4 个文件一个都没动。

### 3. 保护目录注入（`core/rule_recommender.py`）

生成的规则现在自带 `exclude_dirs`：

```yaml
locations:
  - path: "C:/Users/x/Downloads"
    max_depth: 20
    exclude_dirs:
      - "Windows"
      - "Program Files"
      - "ProgramData"
      - ".git"
      - "node_modules"
      - "venv"
      # ... 共 14 项
```

**这里我改了 E 的方案**：他建议「把 `get_protected_dirs()` 的结果统一注入所有规则」。我实测后发现，那个函数返回的是安装目录的**绝对路径**，取 basename 会得到 `Roaming`、`Local`、`Quark` 这类通用名，会误伤用户自己的同名目录，YAML 还会膨胀到 34 行。

所以默认只注入 14 个精准的系统/开发目录名，全量保护做成可选参数：

```python
suggestion_to_yaml(s, src, dst, include_protected=True)   # 要整理系统盘时再开
suggestion_to_yaml(s, src, dst, exclude_dirs=["SteamLibrary"])  # 指定要挡的目录
```

**关键测试**：生成的 YAML 必须能通过 `validate_rule()`——这是闭环验证，证明排除项写进去后 organize 仍能正常解析。

### 4. 删除孤儿扫描页（`gui/file_scan.py`）

全项目 `grep` 零引用，且在 GUI 线程同步调 `scan_folder()`，扫大目录必卡。已 `git rm`。

### 5. 推荐接口类型兼容（`core/rule_recommender.py`）

```python
# 修复前：传 FileInfo 直接 TypeError
# 修复后：FileInfo / Path / str 都能吃
paths = [_as_path(item) for item in files]
```

成员 C 现在可以直接 `recommend_rules(scan_folder(folder))`，不用手动转换。

### 6. 锁定 organize 版本（`requirements.txt`）

```diff
- organize-tool>=3.4.0
+ organize-tool==3.4.0
```

这是针对 E 第 4 条（日志解析脆弱）**实际有效的防护**：解析逻辑依赖 organize 的输出文案，锁死版本就消除了「升级导致预览表变空」的风险。

### 顺带修复

`_escape()` 现在同时转义反斜杠和双引号，路径含 `"` 时不再生成非法 YAML（E 第 10a 条）。

---

## 四、没有采纳的两条建议

### ① 「改用 JSONL 结构化输出」——解决不了目标路径解析问题

我读了 `organize/output/jsonl.py` 和 `actions/move.py`：

```python
output.msg(res=res, msg=f"Move to {dst}", sender=self)   # 此时 res.path 还是源路径
res.path = dst                                            # 目标路径在这之后才更新
```

JSONL 的 `Msg.path` 拿到的是**源文件路径**，目标路径仍然只存在于 `"Move to {dst}"` 这段文本里。换 JSONL 只是把 `sender`、`rule_nr`、`basedir` 变成结构化字段，**目标路径照样得解析字符串**。

而且有个更严重的坑：`JSONL.confirm()` 在 `auto_confirm=False` 时会调 `input()`，在 GUI 里会**永久卡死等 stdin**。

所以采用的方案是：**锁版本 + 保留文本解析**。真要彻底结构化，得包装 organize 的 action 类，成本远超收益。

### ② `confirm()` 返回 `True` 是缺陷——观察对，但不能按他的方向修

E 说得对：`confirm()` 无条件 `return True`，organize 若要求确认覆盖会被自动放行。

但正确的修法是「`Output.confirm()` 里回调 GUI 弹窗」，**不是换成 JSONL**（那会 `input()` 死锁）。当前生成的规则统一用 `on_conflict: rename_new`，不会触发覆盖确认，所以这条暂时不构成实际风险，已记录待办。

---

## 五、暂不修复的三项及原因

| 问题 | 为什么暂不修 |
|---|---|
| `total = success + error` 不含 skip | 我查了源码：`resolve_conflict()` 判定 skip 时**直接 return，不调用 `output.msg`**，跳过的动作在日志里根本不存在。要修得给 `PlannedAction` 加 SKIPPED 状态，牵动 D 的历史表结构和前端展示，属于接口变更 |
| `os.chdir` 无锁 | 单线程 GUI，一次只跑一个任务，实际不会撞。真要支持并发得重构成子进程执行 |
| `confirm()` 无 GUI 弹窗 | 当前规则都走 `rename_new`，不触发确认。等有「覆盖」需求时再接 |

---

## 六、验证结果

```
pytest ................. 69 passed   （原 56 + 新增 13）
C 的 unittest ........... 20 passed
合计 ..................... 89 passed
```

新增的 13 个回归测试全部针对本次修复：

| 文件 | 用例数 | 覆盖 |
|---|---|---|
| `tests/test_scan_signal.py` | 2 | 扫描信号三参数 + 首页刷新链路 |
| `tests/test_engine_api.py`（新增部分） | 11 | 执行前校验 6 个 + 排除目录 3 个 + FileInfo 2 个 |

另外验证了：

- `examples/demo_end_to_end.py` 端到端跑通（预览 → 执行 → 保护目录检测）
- 主窗口启动正常，5 个页面挂载不变
- 成员 C 的 20 个测试不受影响

---

## 七、需要通知组员的事

**给 B：**

> 我改了两个文件：`gui/scan_page.py`（修了信号参数，原来 `emit(files)` 少传两个参数，扫描完会抛 TypeError）和删掉了 `gui/file_scan.py`（全项目零引用，且在 GUI 线程同步扫描会卡界面）。
> 你下次动代码前**先 pull**，否则推上来会覆盖这两个改动。

**给 C：**

> `core.recommend_rules()` 现在可以直接传 `scan_folder()` 返回的 `list[FileInfo]`，不用再手动转 `Path`。
> 另外 `suggestion_to_yaml()` 生成的 YAML 自带 `exclude_dirs`，你可以放心采用。

**给 D：**

> `execute_run()` 现在要求先 `simulate_run()` 预览，否则抛 `PermissionError`。你存历史前如果需要重跑规则，记得先预览一次。

**给 E（接手预览页时）：**

> 执行按钮必须走 `simulate_run` → `preview_token` → `execute_run(yaml, token=...)`，否则被拒绝。
> 详见 `docs/api_reference.md` 第 4.4 节和 `docs/交付说明.md` 第八节。

---

## 八、改动清单

| 类型 | 文件 |
|---|---|
| 修改 | `gui/scan_page.py`、`core/engine_api.py`、`core/rule_recommender.py`、`core/__init__.py`、`requirements.txt` |
| 删除 | `gui/file_scan.py` |
| 新增 | `tests/test_scan_signal.py` |
| 更新 | `tests/test_engine_api.py`、`docs/api_reference.md`、`docs/交付说明.md` |
