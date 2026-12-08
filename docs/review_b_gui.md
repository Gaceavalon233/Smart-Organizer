# 前端界面评审与返工清单

> 评审人：A（项目负责人）
> 评审对象：`gui/` 目录（成员 B 负责）
> 评审基线：`main` @ `478714d`
> 评审日期：2026-12-08
> 评审方式：实际启动运行 + 逐页截图 + 源码走查

---

## 一、总体结论

主窗口可以正常启动，程序无报错，导航骨架可用。但 B 负责的三项职责**均未达到可交付状态**：

| 职责（README 分工表） | 状态 | 证据 |
|---|---|---|
| 主窗口 | ⚠️ 骨架可用，但功能较上一版**退化** | 见第三节 |
| 首页仪表盘 | ❌ 组件已写，但**未被接入**主窗口 | 4 个版本执行 `grep dashboard gui/main_window.py` 结果均为 0 |
| 文件扫描页 | ❌ **完全未开始** | `gui/` 下仅 `__init__.py`、`dashboard.py`、`main_window.py` 三个文件 |

启动验证结果：`python -m gui.main_window` 正常，窗口标题 `Smart Organizer - 智能文件整理助手`，尺寸 1100×700，无异常日志。

---

## 二、必须返工的条目

### R1 把 `dashboard.py` 接入首页

`gui/dashboard.py` 中定义了 `Dashboard(QWidget)` 类，但整个仓库没有任何地方引用它。当前首页显示的是 `main_window.py` 里 `for` 循环创建的占位 `QLabel`，内容为一行居中文字。

**要求**：首页（索引 0）的页面容器改为 `Dashboard()` 实例，删除对应占位 label。

**验收**：打开程序，首页可见 4 张统计卡片、文件类型分布、最近整理记录三块内容。

---

### R2 修复 `dashboard.py` 的背景色渲染缺陷

当前版本存在实测可见的视觉 bug：卡片上出现深色矩形条，页面底色与卡片底色不一致，整体呈现色块拼接感。

原因是 `dashboard.py` 顶部使用了**全局选择器**：

```python
QWidget {
    background-color: #111827;
    color: #F9FAFB;
    ...
}
```

该规则会命中所有 `QLabel`，导致每个标签在浅色卡片上被画出一块 `#111827` 的深色矩形。同时对 `Dashboard` 自身（`QWidget` 子类）不生效，因为 QWidget 子类默认不绘制样式表背景，需设置 `WA_StyledBackground` 才生效。

实测取色结果（同一页面内三个互不相同的深色）：

| 区域 | 实测颜色 | 成因 |
|---|---|---|
| 卡片 `QFrame#card` | `#1F2937` | 样式表正常生效 |
| 文字区域 | `#111827` | 被 `QWidget` 规则误命中 |
| 页面空白处 | `#1E1E1E` | 系统深色调色板，样式表未覆盖 |

**要求**：把裸 `QWidget` 选择器改为精确匹配，例如：

```python
QLabel { background: transparent; }
QFrame#card { background-color: #1F2937; }
Dashboard { background-color: #111827; }
```

并在 `Dashboard.__init__` 中调用 `self.setAttribute(Qt.WA_StyledBackground, True)`。

**验收**：卡片内标签无深色矩形，页面底色统一，无 `#1E1E1E` 色块残留。

---

### R3 恢复导航栏选中态

`4b189c2` 版本中的 `switch_page()` 方法实现了选中态高亮（左边框 `3px solid #38BDF8`、背景 `#0C4A6E`、文字 `#7DD3FC`），但在 `478714d` 中被整体删除。

目前 5 个导航按钮外观完全一致，用户切换页面后无法判断当前所在位置。

**要求**：恢复选中态逻辑。推荐用 `setCheckable(True)` + `QButtonGroup` 管理互斥，样式用 `QPushButton#nav_button:checked { ... }`，避免在 `switch_page` 中逐个 `setStyleSheet`（那样会丢失继承的圆角、内边距等属性）。

**验收**：点击任一导航项，该项有明显视觉区别，其余项恢复默认态。

---

### R4 新建文件扫描页

README 分工表中 B 的职责包含文件扫描页，目前 `gui/` 下无任何相关代码。

**要求**：新建 `gui/scan_page.py`，至少包含：

- 目录选择控件（`QFileDialog.getExistingDirectory`）
- 递归深度选择（对应引擎的 `max_depth` 参数）
- 「开始扫描」按钮
- 扫描结果表格（列：文件名、类型、大小、修改时间、所在目录）
- 调用 `core.scan_folder()` 获取数据

**注意**：`core` 的六个接口签名已冻结，见 `docs/api_reference.md`，直接调用即可，不要修改 `core/` 下任何文件。

**验收**：选一个测试目录，点扫描后表格能列出文件，文件数与资源管理器一致。

---

### R5 为主窗口增加页面挂载接口

当前 `main_window.py` 用 `for name in page_names` 硬编码创建 5 个占位 `QWidget`，C（规则编辑器）、D（历史记录）、E（预览页）完成后**没有任何入口把自己的页面放进 `QStackedWidget`**，只能直接改 `main_window.py`，五个人改同一文件必然冲突。

**要求**（此契约由 A 定义）：`MainWindow` 暴露以下方法，页面注册与页面内容解耦：

```python
def register_page(self, index: int, widget: QWidget) -> None:
    """把成员提供的页面组件挂载到指定索引，替换占位页。"""
```

同时 `page_names` 改为类属性常量 `PAGE_NAMES`，供 C/D/E 引用索引，避免魔法数字。

**验收**：C/D/E 能通过 `MainWindow.register_page(2, RuleEditorPage())` 挂载自己的页面，无需修改 `main_window.py` 内部逻辑。

---

### R6 仪表盘数据改为真实来源

`dashboard.py` 中的统计数字（`1,286` 文件、`356` 图片、`428` 文档、`86` 视频、三条整理记录）全部为硬编码字符串，与真实扫描结果无关。

**要求**：改为接收数据结构并动态渲染，例如 `Dashboard.update_stats(total, by_type, recent_records)`。数据来源优先接 `core.scan_folder()`；历史记录依赖 D 的 `database` 模块，可先留接口、显示空状态提示。

**验收**：扫描不同目录后，首页数字随之变化。

---

## 三、需要说明的历史问题

B 的提交顺序显示功能经历过一次回退：

| 提交 | 说明 |
|---|---|
| `6076485` | 首次创建主窗口（102 行） |
| `4feace3` | 新增 `dashboard.py`（206 行） |
| `4b189c2` | 增补中英双语，主窗口升级为深色主题并加入选中态（+152/−45） |
| `478714d` | **删除 102 行**，退回浅色最简版（窗口 1200×750 缩为 1100×700，删除副标题、footer、选中态、手型指针） |

请 B 说明 `478714d` 的回退原因。如果是深色模式下文字不可见导致的，那是可修的：要么按 R2 的方式补 `WA_StyledBackground`，要么在 `main()` 中显式设置 `QApplication.setStyle("Fusion")` 并配浅色调色板，强制统一外观、规避系统深色模式干扰。

不回退的理由：回退后 `dashboard.py` 仍是深色，主窗口是浅色，两套主题并存，风格割裂。

---

## 四、工程与流程要求

1. **分支**：本次代码直接提交到了 `main`，`develop` 至今没有 `gui/`。请把 `feature/gui` 开 PR 合入 **`develop`**，`main` 只在阶段性发布时由 `develop` 合入。
2. **不要修改 `core/`**：引擎层只允许 A 修改，需要新接口请提 issue。
3. **`requirements.txt` 已含 PySide6**，不要额外引入图形库。
4. 提交前自测：`python -m gui.main_window` 能启动、五个导航能切、无报错弹窗。

---

## 五、复验清单

A 收到 PR 后会执行以下检查，全部通过才合入 `develop`：

- [ ] `python -m gui.main_window` 启动无报错
- [ ] `grep -c "dashboard" gui/main_window.py` 结果 ≥ 1（R1）
- [ ] 首页可见统计卡片、类型分布、最近记录（R1）
- [ ] 卡片内无深色矩形条，无 `#1E1E1E` 色块（R2）
- [ ] 5 个导航项点击后当前项有高亮（R3）
- [ ] `gui/scan_page.py` 存在且能扫描出真实文件（R4）
- [ ] `MainWindow.register_page()` 可用（R5）
- [ ] 仪表盘数字随扫描结果变化（R6）
- [ ] 窗口拉伸至最大化、缩至最小，文字无截断、控件不重叠
