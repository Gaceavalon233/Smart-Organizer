# 成员 E 工作完成报告

> 背景：E 临时有事无法继续，「整理预览页」和「打包」两项由我接手完成。
> 日期：2026-12-14　分支：`main`　提交：见文末

---

## 一、交付了什么

| 项 | 文件 | 状态 |
| --- | --- | --- |
| 整理预览页 | `gui/preview_page.py`（新建，约 560 行） | ✅ 已挂载到索引 3 |
| 主窗口集成 | `gui/main_window.py`（新增 `_mount_preview_page`） | ✅ |
| 预览页测试 | `tests/test_preview_page.py`（新建，6 个用例） | ✅ |
| 打包脚本 | `scripts/build_exe.py`（新建） | ✅ 已产出可运行 exe |
| 文档更新 | `docs/交付说明.md`、`README.md` | ✅ |

现在五个页面全部是真实页面，没有占位符：

```
[0] 首页 | Dashboard   -> Dashboard
[1] 文件扫描 | File Scan -> ScanPage
[2] 规则管理 | Rules     -> RulePanel
[3] 整理预览 | Preview   -> PreviewPage   ← 本次新增
[4] 历史记录 | History   -> HistoryPage
```

---

## 二、预览页做了什么

### 2.1 完整链路

```
规则管理页 export_yaml()
      ↓  点「从规则管理加载」
simulate_run(yaml)          ← 只模拟，不动磁盘
      ↓  表格展示 计划操作 / 新增 / 覆盖 / 跳过
用户二次确认（QMessageBox）
      ↓
execute_run(yaml, token=preview_token(yaml))
      ↓
结果写库 save_execution() + 发 execute_finished → 历史页自动刷新
```

### 2.2 界面构成

- 顶部：规则来源提示 + 「从规则管理加载 / 打开 YAML 文件 / 重新预览」
- 统计条：计划操作、新增、覆盖、跳过 四个数字
- 表格：`# / 操作 / 源文件 / 目标位置 / 说明`
- 底部：状态文字 + 「执行整理」主按钮（没预览过时禁用）
- 执行后：表格状态变成"成功 / 失败"，下面展开结果区（任务号、耗时、失败明细）

### 2.3 三个设计决定，答辩可以直接讲

**① 新增 / 覆盖 / 跳过 是自己算的，不是引擎给的**

`simulate_run` 返回的 `PlannedAction.status` 在预览阶段**恒为 `PENDING`**。所以分类逻辑在页面里：

| 标签 | 判定 |
| --- | --- |
| 跳过 | `status == SKIPPED` |
| 覆盖 | 目标路径已存在 |
| 新增 | 目标路径不存在 |

顺带发现一件事：organize 默认 `on_conflict: rename_new`，冲突时目标会被**自动改名**（`实验报告1.docx` → `实验报告1 2.docx`）。如果只标"新增"，用户会疑惑文件名怎么变了。所以说明列会写「冲突，自动改名」。

**② 必须带 token，否则执行会被引擎拒绝**

上一轮给 `execute_run` 加的「先模拟后执行」约束在这里落地了：

```python
page 里先 simulate_run(yaml)             # 引擎登记这份 YAML 的指纹
执行时 execute_run(yaml, token=preview_token(yaml))
```

三种情况会抛 `PermissionError` 并提示"请重新预览"：没预览过、预览后改了 YAML、token 不符。**被拒时磁盘一个文件都不会动。**

**③ 模拟和执行都放子线程**

预览要遍历目录树，执行要真搬文件。放在主线程就是之前删掉的 `gui/file_scan.py` 那个老问题。这里用一个 20 行的 `_Worker(QThread)` 统一处理，失败信息回主线程弹窗。

---

## 三、打包做了什么

`scripts/build_exe.py` 把所有参数封进脚本，避免每个人手敲命令时漏参数：

```bat
.venv\Scripts\python.exe -m pip install pyinstaller
.venv\Scripts\python.exe scripts\build_exe.py
```

**实测结果（2026-12-14）**

| 项 | 值 |
| --- | --- |
| 打包耗时 | 约 77 秒 |
| exe 大小 | 9.5 MB |
| 产物目录 | 148.5 MB（onedir，含 Qt 依赖） |
| 启动验证 | ✅ 进程存活，窗口标题正常，五个页面渲染正常 |

脚本里的关键参数及原因：

| 参数 | 为什么必须 |
| --- | --- |
| `main.py` 作入口 | 以 `gui/main_window.py` 为入口时 `sys.path` 变成 `gui/`，里面 `from gui.dashboard import ...` 直接崩 |
| `--add-data database;database` | `schema.sql` 是运行时建表来源，属于数据文件，不自动收集；漏了首次启动就建表失败 |
| `--add-data config/ai_config.example.json;config` | 只带模板，**绝不打包 `ai_config.json`**（含用户 API Key） |
| `--collect-submodules organize` | organize 的过滤器 / 动作按名字查找，显式收集一层更稳 |
| `--windowed` | 去掉控制台黑窗；调试期要先去掉了才能看到 traceback |

---

## 四、测试情况

| 套件 | 数量 | 结果 |
| --- | --- | --- |
| pytest（引擎 + 界面 + AI + 预览页） | 75 | ✅ 全过 |
| 成员 C 的 unittest | 20 | ✅ 全过 |
| **合计** | **95** | ✅ |

预览页 6 个用例覆盖的点：

1. 初始状态：表格空、执行按钮禁用
2. **预览不许动磁盘**：断言预览前后源目录文件列表完全一致
3. 冲突说明：目标已有同名文件时，说明列必须出现"冲突 / 改名"字样
4. **执行链路**：点确认后真的搬了文件、`execute_finished` 有发出、结果交给了历史服务、执行后按钮禁用
5. 取消确认：点「否」时文件一个都不动
6. 规则页回调：`set_rule_provider` 后「从规则管理加载」能取到规则并自动预览

第 2、4 条是重点：一条证明"预览是安全的"，一条证明"执行是真的"。

---

## 五、验证方式说明

- 界面截图是在**离屏渲染**下抓的，不是"看起来差不多"，是实际布局结果（空状态、有数据状态各一张）
- exe 是**真实启动**后截的全屏，确认窗口、导航、首页卡片都渲染正常
- 打包程序验证完已关掉，没有残留进程
- `dist/` 与 `build/` 在 `.gitignore` 里，不会误提交

---

## 六、还剩什么

不影响交付，但值得知道：

1. **去一台没装 Python 的电脑跑一次 exe**。本机虽然用的是打包产物，但 venv 还在，理论上不影响，实测一次更稳。
2. **程序图标还是 PyInstaller 默认的**。想换的话：`assets/app.ico` 放一个图标，给 `build_exe.py` 加 `--icon assets/app.ico` 即可。
3. **预览页不支持逐条勾选**。当前是"整份规则一起执行"，要挑着执行得先改窄筛选条件。这算设计取舍，已写进 `docs/交付说明.md` 第五节。

---

## 七、给组员的一句话

> `main` 上新增了 `gui/preview_page.py`、`scripts/build_exe.py`，并改了 `gui/main_window.py`（加了一个挂载方法）和两份文档。**动代码前先 pull。**
>
> 预览页已经跑通了 `simulate_run → execute_run` 的完整链路，谁要接新的整理动作，照着 `preview_page.py` 里 `_on_execute` 的写法带 token 就行。
