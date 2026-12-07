# organize-tool 3.4.0 实测备忘（成员 A/C 必读）

> 本文档中的结论全部来自本机真实运行验证，而非文档推测。
> 环境：Python 3.13.14 / organize-tool 3.4.0 / Windows

## 1. 包名与导入

```bash
pip install organize-tool      # PyPI 包名是 organize-tool
```

```python
import organize                # 但 import 名是 organize
from organize import Config, Rule
```

⚠️ 不要写 `pip install organize`——那是另一个包。

## 2. 两条主力调用路径

### 路径 A：加载整份 YAML 配置（推荐 GUI 使用）

```python
from organize import Config

config = Config.from_string(yaml_text)     # 从字符串加载
# 或 config = Config.from_path(Path("rules.yaml"))

config.execute(simulate=True)              # 模拟：只打印计划，不动磁盘
config.execute(simulate=False)             # 执行：真实移动/复制
```

`Config.execute` 签名：
```
execute(self, simulate=True, output=None, tags=None, skip_tags=None, working_dir='.') -> None
```

### 路径 B：单条 Rule

```python
rule.execute(simulate=True, output=output)   # 返回 ReportSummary
# ReportSummary 里有 success / errors 计数
```

## 3. ⚠️ 最重要的坑：`subfolders` 已废弃

网上很多老教程写 `subfolders: true`，**在 3.4.0 会直接报 ValidationError**：
```
rules.0.locations.0.subfolders
  Unexpected keyword argument
```

**正确写法**——用 `max_depth` / `min_depth`：

```yaml
locations:
  - path: "D:/资料"
    max_depth: 1        # 只扫描当前层及下一层
    # 不写或 inherit = 继承全局默认（无限递归）
```

## 4. Location 类的完整可用字段（3.4.0 实测）

| 字段 | 默认值 | 说明 |
|---|---|---|
| `path` | 必填 | 根目录 |
| `min_depth` | 0 | 最小递归深度 |
| `max_depth` | inherit | 最大递归深度（替代旧版 subfolders） |
| `search` | breadth | 遍历方式 |
| `exclude_files` | set() | 排除文件名 |
| `exclude_dirs` | set() | 排除目录名（保护名单塞这里） |
| `system_exclude_files` | lambda | 系统文件名排除 |
| `system_exclude_dirs` | lambda | 系统目录排除（**默认只有 .git 和 .svn**） |
| `filter` / `filter_dirs` | None | 额外过滤 |
| `ignore_errors` | False | 忽略错误继续 |

## 5. 名称筛选的正确写法

```yaml
filters:
  - name:
      contains:
        - 实验
```

实测：文件夹内 4 个文件（化学实验数据.xlsx / 物理实验报告.docx / 普通文档.pdf / 照片.jpg），
该过滤器**精确命中前 2 个，后 2 个不动**，输出 `success 2 / fail 0`。

## 6. 输出格式（给成员 E 的预览页用）

```python
from organize.output import Default, JSONL
config.execute(simulate=True, output=JSONL())
```

- `Default()`：人类可读的终端输出
- `JSONL()`：结构化输出，**成员 E 的预览页可以直接解析它生成表格**

## 7. 安全相关实测

- `send2trash` 是依赖之一 → 删除动作默认走回收站，可恢复
- `execute(simulate=True)` 确实不移动文件（实测 sandbox 前后文件数一致）
- `system_exclude_dirs` 默认只有 `.git` / `.svn` → Windows 系统目录、游戏目录**不自动保护**，必须自己配 `exclude_dirs`

## 8. Output 协议：预览清单是怎么拿到的

`organize.output.Output` 是一个 **Protocol**（不是基类），只要求实现四个方法：

```python
start(simulate, config_path, working_dir)
msg(res, msg, sender, level="info")     # 所有动作都在这里报告
confirm(res, msg, default, sender) -> bool
end(success_count, error_count)
```

关键结论：**动作没有结构化返回值，只发一条人看的文本**。

| 动作 | 发出的消息 |
|---|---|
| move | `Move to <绝对目标路径>` |
| copy | `Copy to <绝对目标路径>` |
| rename | `Renaming to <新文件名>`（只有名字，要拼回原目录） |
| delete | `Deleting <路径>` |
| trash | `Trash "<路径>"` |
| 冲突 | sender 为 `conflict`，文本含 `Skipped.` 表示该文件被跳过 |

所以 `core/output_recorder.py` 做的事就是：实现这 4 个方法 → 按 sender 名判断动作类型 →
从消息文本里解析目标路径 → 转成 `PlannedAction`。

`sender` 可能是动作实例、过滤器实例或字符串，用鸭子类型判断即可：

```python
name = getattr(sender, "action_config", None) or getattr(sender, "filter_config", None)
label = name.name if name else str(sender)
```

## 9. ⚠️ 第二个坑：`Config.execute()` 会改变当前工作目录

源码里 `execute()` 第一件事就是 `os.chdir(working_path)`，**执行完不会还原**。

在 GUI 进程里这会导致所有相对路径错位（包括 PyInstaller 打出的资源路径），
所以 `core/engine_api.py` 里统一用 try/finally 保存并还原 cwd：

```python
previous = Path.cwd()
try:
    config.execute(simulate=simulate, output=recorder)
finally:
    os.chdir(previous)
```

## 10. 过滤器字段速查（写 YAML 生成逻辑时看这里）

```yaml
# 名称：支持 startswith / contains / endswith / match(通配符)
- name: {contains: [实验], case_sensitive: false}

# 扩展名：不带点，写成列表
- extension: [pdf, docx]
```

注意 `name.endswith` 比较的是**去掉扩展名后的主名**，不是完整文件名。

## 11. 当前实现状态

`core/` 的六个接口均已实现，`tests/` 下 22 个用例通过：

```bash
.venv/Scripts/python.exe -m pytest
.venv/Scripts/python.exe examples/demo_end_to_end.py   # 端到端演示
```
