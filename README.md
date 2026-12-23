# Smart Organizer 智能文件整理助手

中文版 | [English Version ↓](#smart-organizer)

> 基于 organize 引擎的 Windows 图形化文件整理工具
> 版本：v1.1.0　更新：2026-12-21　分支：`main`　状态：五个页面全部可用，安装版已发布
> 支持系统：Windows 10 / 11（64 位）

---

## 一、项目简介

Smart Organizer 是一个基于规则的文件整理工具：在原 `organize` 引擎之上做了 Windows 图形化封装，提供**文件扫描、可视化规则、模拟预览、正式整理、执行历史**的完整流程。不用手写 YAML，规则可视化编辑，整理前先看模拟结果，确认后才动文件。

## 二、功能特性

| 功能 | 说明 |
| --- | --- |
| 五页可视化界面 | 首页仪表盘、文件扫描、规则管理、整理预览、历史记录 |
| 三步主流程 | 顶部步骤条引导「扫描 → 建规则 → 预览」，跨页自动带参数；历史记录随时可查，不算必走步骤 |
| 安全护栏 | 必须先模拟预览、二次确认才执行；系统保护目录默认排除，不会被规则扫到 |
| AI 规则推荐 | 规则页「✨ AI 推荐」：候选规则带命中文件数、置信度和理由，「采用并编辑」自动填充；支持大模型与本地算法，失败自动降级 |
| 规则能力 | 按文件类型 / 名称关键词 / 大小 / 修改时间 / 空文件 / 重复文件筛选，满足全部、任一、均不满足三种组合；动作支持移动到文件夹、复制、重命名、移到回收站、仅记录 |
| 重复文件检测 | 基于内容哈希判断重复，检测与执行前自动排除保护目录 |
| 历史记录 | 每次执行自动落库（SQLite），记录任务号、耗时、成功/失败明细，支持查看与清理 |
| 中英双语界面 | 按钮、表头、字段名等短文案为「中文 / English」对照 |
| 安装版分发 | Inno Setup 中文向导，一键安装，带图标与卸载程序 |

## 三、界面预览

![首页仪表盘](docs/images/01_dashboard.png)

| 文件扫描 | 规则管理 |
| --- | --- |
| ![文件扫描](docs/images/02_scan.png) | ![规则管理](docs/images/03_rules.png) |

| 整理预览 | 历史记录 |
| --- | --- |
| ![整理预览](docs/images/04_preview.png) | ![历史记录](docs/images/05_history.png) |

> 截图位于 `docs/images/`，均为当前版本实测抓取。AI 推荐弹窗、目录选择对话框属于二级窗口，未单独截图。

## 四、快速开始

### 方式一：安装版（推荐）

1. 到 [Releases 页面](https://github.com/Gaceavalon233/Smart-Organizer/releases/latest) 下载 `Smart-Organizer-Setup-x64-1.1.0.exe`，双击，一路「下一步」；默认装到当前用户目录，不需要管理员权限
2. 从桌面或开始菜单的「Smart Organizer」启动，无需 Python 环境
3. 卸载：设置 → 应用 → Smart Organizer。规则与历史数据在 `%APPDATA%\SmartOrganizer\`，卸载不会删
4. 首次启动若提示「Windows 已保护你的电脑」，点「更多信息 → 仍要运行」（未做数字签名，属正常现象）

### 方式二：源码运行

需要 Python 3.10+（开发用 3.14）。

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv\Scripts\python.exe main.py
```

- 包名是 `organize-tool` 不是 `organize`；国内建议加清华源
- 用 `python.exe` 而不是 `pythonw.exe`，报错才看得见
- `requirements.txt` 把 `organize-tool` 锁在 `3.4.0`：预览页靠解析它的输出来生成计划，升级改了文案会让预览表变空

### 方式三：自己打包

```bat
.venv\Scripts\python.exe -m pip install pyinstaller
.venv\Scripts\python.exe scripts\build_exe.py         :: 绿色版 -> dist\SmartOrganizer\
.venv\Scripts\python.exe scripts\build_installer.py   :: 安装包（需先装 Inno Setup 6）
```

绿色版必须**整个 `dist\SmartOrganizer\` 目录一起拷**，只给 exe 会缺 `_internal/` 启动失败。细节见 `docs/交付说明.md`。

## 五、三步走完主流程

> 演示或测试请用专门的**测试目录**，不要拿真实工作目录开刀 —— 执行整理**不可撤销**。

1. **扫描**：选目录（Windows 原生选择框）→ 开始扫描，表格列出全部文件及分类
2. **建规则**：
   - 不会写规则 → 点「✨ AI 推荐」，挑一条候选 →「采用并编辑」→ 补「移动到哪个文件夹」→ 保存到列表
   - 或点「新建规则」手动填写筛选条件与动作；扫描目录已自动带入规则页
   - 保存后可点「去预览 →」
3. **整理预览**：点「从规则管理加载」→ 自动模拟 → 核对「新增 / 覆盖 / 跳过」→ 确认无误点「执行整理」

执行完想回头看记录？侧栏「历史记录」随时可查，预览页也有「查看历史」按钮。任何一步迷路，点顶部步骤条即可跳回对应页面。

## 六、AI 规则推荐配置

| 项 | 说明 |
| --- | --- |
| 入口 | 规则管理页 →「✨ AI 推荐」（需先完成一次扫描） |
| 设置 | 旁边的「⚙」：推荐方式（本地 / 大模型 / 示例）、接口地址、API Key、模型、超时 |
| 配置文件 | `%APPDATA%\SmartOrganizer\ai_config.json`（自动生成，不会进仓库） |
| 大模型示例 | 接口 `https://api.deepseek.com/v1`，模型 `deepseek-chat`，Key 填自己的 |
| 降级策略 | 没配 Key、接口失败、返回格式不对 → 自动回落本地算法，弹窗顶部提示降级原因 |

> AI 只上传**文件名列表**，不上传文件内容；命中数由程序在本地按真实扫描结果实算。

## 七、技术栈与架构

- **界面**：PySide6（Qt 6），自定义浅色主题（`gui/theme.py`）
- **引擎**：organize-tool 3.4.0、PyYAML、pydantic
- **存储**：SQLite（运行时位于 `%APPDATA%\SmartOrganizer\smartorganizer.db`）
- **打包**：PyInstaller（onedir）+ Inno Setup 6
- **测试**：pytest + unittest

```
main.py          正式入口（图标、主题、任务栏标识）
core/            引擎层：扫描、执行、模拟预览、重复检测、历史服务、AI 推荐、保护目录
gui/             PySide6 主界面：主窗口 / 首页 / 扫描 / 预览 / 历史 / 步骤条 / 主题 / 目录选择器
smart_organizer/ 规则模块（独立包）：规则编辑器、规则列表、AI 推荐弹窗与设置窗
database/        SQLite 存储层
scripts/         打包（build_exe / build_installer / installer.iss）、图标生成、截图抓取
config/          规则模板与 AI 配置样例
assets/          图标等静态资源
docs/            使用说明、交付说明、接口说明与截图
examples/        端到端演示脚本
tests/           pytest 用例
```

数据流：

```
扫描 -> 规则 -> 模拟预览 -> 二次确认 -> 执行（需持预览令牌） -> 落库 -> 历史页刷新
```

## 八、测试与验证

```bat
.venv\Scripts\python.exe -m pytest
cd smart_organizer && ..\.venv\Scripts\python.exe -m unittest discover -s tests -t .
.venv\Scripts\python.exe examples\demo_end_to_end.py
```

- pytest **78** 个用例：引擎接口 34、AI 推荐 13、历史 10、重复检测 8、预览页 6、历史页 5、扫描信号 2
- 规则模块 unittest **20** 个用例
- 合计共 **98** 个自动化用例，全部通过

## 九、已知限制

1. **执行不可撤销**：引擎没有回滚能力，整理前务必先看模拟预览，并尽量用测试目录
2. **未做数字签名**：安装包首次运行会有 Windows SmartScreen 提示
3. **仅处理本地磁盘**：不处理网络路径与压缩包内部
4. **AI 推荐只看文件名**：不读取文件内容；大模型质量取决于所配模型，本地模式是分词聚类，准确度有限
5. **历史记录存本机**：不跨设备同步

## 十、团队分工

| 成员 | 负责内容 |
| --- | --- |
| [@Gaceavalon233](https://github.com/Gaceavalon233) | `core/` 引擎封装、接口定义、模拟预览管线、AI 推荐后端、代码审核与集成 |
| [@1756132034-ai](https://github.com/1756132034-ai) | 主窗口与导航、首页仪表盘、文件扫描页 |
| [@Nicro-somthing](https://github.com/Nicro-somthing) | 规则模块：规则编辑器、规则列表、YAML 生成与校验、智能推荐接入 |
| [@li-xue-fei](https://github.com/li-xue-fei) | SQLite 表设计、历史记录、重复文件检测 |
| [@Light-rain-ltr](https://github.com/Light-rain-ltr) | 整理预览页、结果页、测试、打包分发 |

> 整理预览页、打包分发、AI 推荐界面、双语与流程引导等由 [@Gaceavalon233](https://github.com/Gaceavalon233) 和 [@1756132034-ai](https://github.com/1756132034-ai) 在原分工基础上接手完成。

## 相关文档

- `docs/使用说明.md` —— 面向测试人员的逐步操作指南与排错清单
- `docs/交付说明.md` —— 架构、接口、打包与发布说明
- `docs/api_reference.md` / `docs/engine_notes.md` —— 引擎接口与底层注意事项

---
---

# Smart Organizer

[中文版 ↑](#smart-organizer-智能文件整理助手) | English

> A Windows desktop tool for rule-based file organization, built on the `organize` engine
> Version: v1.1.0 · Updated: 2026-12-21 · Branch: `main` · Status: all five pages ready, installer released
> Supported OS: Windows 10 / 11 (64-bit)

## 1. Overview

Smart Organizer is a rule-based file organizer that wraps the `organize` engine in a Windows GUI. It covers the full workflow — **scan, visual rules, dry-run preview, execution and history** — so you never edit YAML by hand: design rules visually, inspect the simulated plan, and only touch files after you confirm.

## 2. Features

| Feature | Description |
| --- | --- |
| Five-page GUI | Dashboard, File Scan, Rules, Preview and History |
| Three-step workflow | A step bar at the top guides Scan → Rules → Preview and carries context across pages; History is always available and not part of the required flow |
| Safety guardrails | Dry-run preview and a second confirmation are mandatory before execution; protected system folders are excluded by default |
| AI rule suggestion | "AI Suggest" on the Rules page returns candidates with hit counts, confidence and reasons; "Adopt & Edit" prefills the editor; supports LLM and local heuristic backends with automatic fallback |
| Rule capabilities | Filter by file type, name keyword, size, modified time, empty file and duplicates (all / any / none); actions: move, copy, rename, trash, echo-only |
| Duplicate detection | Content-hash based detection; protected folders excluded before scanning |
| History | Every run is stored in SQLite with task id, duration and per-file results; viewable and cleanable |
| Bilingual UI | Short strings displayed as "中文 / English" |
| Installer | Inno Setup wizard, one-click per-user install, app icon and uninstaller included |

## 3. Screenshots

See the five screenshots above (Dashboard, File Scan, Rules, Preview, History). They are stored in `docs/images/` and captured from the current build.

## 4. Quick Start

### Option 1: Installer (recommended)

1. Download `Smart-Organizer-Setup-x64-1.1.0.exe` from the [Releases page](https://github.com/Gaceavalon233/Smart-Organizer/releases/latest), run it and click Next through the wizard. It installs per-user by default and needs no admin rights.
2. Launch "Smart Organizer" from the desktop or Start menu; Python is not required.
3. To uninstall, go to Settings → Apps → Smart Organizer. Rules and history remain in `%APPDATA%\SmartOrganizer\` and are not removed.
4. If Windows SmartScreen warns on first launch, choose "More info → Run anyway" — the binary is not code-signed.

### Option 2: Run from source

Requires Python 3.10+ (developed on 3.14).

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv\Scripts\python.exe main.py
```

- The package is `organize-tool`, not `organize`; use a PyPI mirror if you are in China.
- Use `python.exe` rather than `pythonw.exe` so errors remain visible in the console.
- `organize-tool` is pinned to `3.4.0` in `requirements.txt`: the preview page parses its output, and upstream wording changes would silently empty the plan table.

### Option 3: Build it yourself

```bat
.venv\Scripts\python.exe -m pip install pyinstaller
.venv\Scripts\python.exe scripts\build_exe.py         :: portable build -> dist\SmartOrganizer\
.venv\Scripts\python.exe scripts\build_installer.py   :: installer (requires Inno Setup 6)
```

Copy the whole `dist\SmartOrganizer\` folder — the exe alone fails without `_internal/`. See `docs/交付说明.md` for details.

## 5. The Three-Step Workflow

> Always test on a dedicated scratch folder — execution is **irreversible**.

1. **Scan**: pick a folder (native Windows dialog) and scan; all files and their categories are listed.
2. **Rules**:
   - Not sure how to write rules? Click "AI Suggest", pick a candidate, "Adopt & Edit", choose the target folder, then save it to the list.
   - Or click "New Rule" and fill filters and actions manually; the scanned folder is prefilled.
   - Click "Go to Preview →" after saving.
3. **Preview**: click "Load from Rules" to run the simulation, review New / Overwrite / Skip, then click "Execute".

History is always available from the sidebar and via the "View History" button on the Preview page. If you lose your place, click the step bar at the top to jump between pages.

## 6. AI Rule Suggestion Setup

| Item | Description |
| --- | --- |
| Entry | Rules page → "AI Suggest" (after at least one scan) |
| Settings | Gear icon next to it: backend (local / LLM / mock), base URL, API key, model, timeout |
| Config file | `%APPDATA%\SmartOrganizer\ai_config.json` (auto-generated, never committed) |
| LLM example | Base URL `https://api.deepseek.com/v1`, model `deepseek-chat`, your own key |
| Fallback | Missing key, request failure or malformed reply → falls back to the local heuristic with a notice at the top of the dialog |

> Only the **file name list** is sent to the LLM, never file contents; hit counts are computed locally against the actual scan results.

## 7. Tech Stack & Architecture

- **GUI**: PySide6 (Qt 6) with a custom light theme (`gui/theme.py`)
- **Engine**: organize-tool 3.4.0, PyYAML, pydantic
- **Storage**: SQLite at `%APPDATA%\SmartOrganizer\smartorganizer.db` at runtime
- **Packaging**: PyInstaller (onedir) + Inno Setup 6
- **Tests**: pytest + unittest

```
main.py          official entry (icon, theme, taskbar identity)
core/            engine layer: scan, execute, simulation, duplicates, history, AI advisor, protected dirs
gui/             PySide6 UI: main window / dashboard / scan / preview / history / step bar / theme / folder picker
smart_organizer/ rules module (standalone package): rule editor, rule list, AI suggest and settings dialogs
database/        SQLite storage layer
scripts/         packaging (build_exe / build_installer / installer.iss), icon generation, screenshots
config/          rule templates and AI config example
assets/          icons and static resources
docs/            usage manual, delivery notes, API notes and screenshots
examples/        end-to-end demo script
tests/           pytest cases
```

Data flow:

```
scan -> rules -> simulate_run -> confirm -> execute_run (preview token required) -> save_execution -> refresh history
```

## 8. Tests & Verification

```bat
.venv\Scripts\python.exe -m pytest
cd smart_organizer && ..\.venv\Scripts\python.exe -m unittest discover -s tests -t .
.venv\Scripts\python.exe examples\demo_end_to_end.py
```

- pytest: **78** tests — engine API 34, AI advisor 13, history 10, duplicates 8, preview page 6, history page 5, scan signal 2
- Rule module unittest: **20** tests
- **98** automated tests in total, all passing

## 9. Known Limitations

1. **Irreversible execution**: the engine has no rollback; always review the preview first and test on a scratch folder.
2. **Not code-signed**: Windows SmartScreen may warn on the first launch of the installer.
3. **Local disks only**: network paths and archive contents are not handled.
4. **AI suggestion uses file names only**: file contents are not read; LLM quality depends on the chosen model, and the local backend is a keyword-clustering heuristic.
5. **Local history**: records stay on this machine and do not sync across devices.

## 10. Team

| Member | Responsibilities |
| --- | --- |
| [@Gaceavalon233](https://github.com/Gaceavalon233) | `core/` engine wrapper, APIs, simulation pipeline, AI advisor backend, code review and integration |
| [@1756132034-ai](https://github.com/1756132034-ai) | Main window and navigation, dashboard, file scan page |
| [@Nicro-somthing](https://github.com/Nicro-somthing) | Rules module: rule editor, rule list, YAML generation and validation, suggestion integration |
| [@li-xue-fei](https://github.com/li-xue-fei) | SQLite schema, history, duplicate detection |
| [@Light-rain-ltr](https://github.com/Light-rain-ltr) | Preview page, result views, tests, packaging |

> The preview page, packaging, AI suggestion UI, bilingual strings and workflow guidance were completed by [@Gaceavalon233](https://github.com/Gaceavalon233) and [@1756132034-ai](https://github.com/1756132034-ai) on top of the original division.

## Related Docs

- `docs/使用说明.md` — step-by-step manual and troubleshooting checklist for testers
- `docs/交付说明.md` — architecture, APIs, packaging and release notes
- `docs/api_reference.md` / `docs/engine_notes.md` — engine API reference and caveats
