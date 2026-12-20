# Smart-Organizer

基于规则的文件整理工具：在原 `organize` 引擎之上做 Windows 图形化封装，
提供文件扫描、可视化规则、模拟预览、正式整理、重复文件检测和历史记录。

## 环境准备

```bash
python -m venv .venv
.venv/Scripts/activate          # Windows
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

> 包名是 `organize-tool`，不是 `organize`。国内务必加清华源，官方源只有十几 KB/s。

## 运行程序

```bash
.venv/Scripts/python.exe main.py                 # 推荐：正式入口，和打包用的同一个
.venv/Scripts/python.exe -m gui.main_window      # 开发时也可以这样起
```

> 用 `python.exe` 而不是 `pythonw.exe`，出报错才能在终端看见；确认没问题后想不开黑窗口，再换成 `pythonw.exe`。

## 直接运行（安装版）

不想配置 Python 环境、只想使用软件时，用群主发的安装包 `Smart-Organizer-Setup-x64-1.1.0.exe`：

1. 双击安装包，一路点「下一步」；默认装到当前用户目录（`%LOCALAPPDATA%\Programs\Smart Organizer`），不需要管理员权限。
2. 装完从桌面或开始菜单的「Smart Organizer」启动，无需安装 Python 或配置依赖。
3. 卸载：设置 → 应用 → Smart Organizer。规则和历史记录在 `%APPDATA%\SmartOrganizer\`，卸载不会删。
4. 首次启动若提示「Windows 已保护你的电脑」，点「更多信息 → 仍要运行」（未购买数字签名证书，正常现象）。
5. 若要用 AI 规则推荐（大模型版），在软件「规则管理」页点「⚙」填接口地址 / API Key / 模型，保存到 `%APPDATA%\SmartOrganizer\ai_config.json`；不填会自动走本地推荐（离线可用），密钥不要提交到仓库。

开发用绿色版可跑 `scripts/build_exe.py` 生成到 `dist/SmartOrganizer/`，整个目录一起拷，缺 `_internal/` 会启动失败。

## 快速验证

```bash
.venv/Scripts/python.exe -m pytest                       # 75 个用例（引擎 + 界面 + AI 接口）
cd smart_organizer && ../.venv/Scripts/python.exe -m unittest discover -s tests -t .   # 成员 C 的 20 个
.venv/Scripts/python.exe examples/demo_end_to_end.py     # 端到端演示（在临时目录跑，安全）
```

## 打包

```bash
.venv/Scripts/python.exe -m pip install pyinstaller
.venv/Scripts/python.exe scripts/build_exe.py
```

产物在 `dist/SmartOrganizer/`，**整个目录一起拷**，只给 exe 会缺依赖。
细节与踩坑见 `docs/交付说明.md` 第三节。

## 目录结构

```
core/           引擎层：六个对外接口 + AI 推荐 + 保护目录（只允许成员 A 修改）
gui/            PySide6 界面：主窗口 / 首页 / 扫描 / 预览 / 历史 / 主题
database/       SQLite 存储
smart_organizer/ 成员 C 的规则模块（独立包，可直接嵌入）
docs/           接口说明与 organize 实测备忘
examples/       演示脚本与 Mock 数据
tests/          pytest 用例
scripts/        打包、构建等辅助脚本
config/         规则模板与默认配置
assets/         图标、图片等静态资源
```

## 分工

| 成员 | 负责 |
|---|---|
| A | `core/` 引擎封装、接口定义、代码审核 |
| B | 主窗口、首页仪表盘、文件扫描页 |
| C | 规则编辑器、YAML 生成、智能推荐接入 |
| D | SQLite 表设计、历史记录、重复文件检测 |
| E | 模拟预览页、结果页、测试、打包 |

接口说明见 `docs/api_reference.md`，底层引擎细节见 `docs/engine_notes.md`。
