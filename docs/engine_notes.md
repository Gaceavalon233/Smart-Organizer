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
