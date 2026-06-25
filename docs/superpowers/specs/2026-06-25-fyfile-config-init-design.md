# fyfile config init 子命令设计规格

## 概述

新增 `fyfile config init` 子命令，让用户可以显式创建默认配置文件 `~/.fyfile/config.yaml`，而不依赖 openai 后端翻译时的隐式自动创建。

## 命令行接口

```
fyfile config init
```

- 无额外参数
- **配置文件不存在** → 创建 `~/.fyfile/config.yaml` 并写入默认模板，显示成功面板
- **配置文件已存在** → 交互式确认（`y/N`），用户确认后覆写，否则跳过

## 实现方案

### 职责拆分

| 位置 | 职责 |
|------|------|
| `main.py` | 注册 `config` 子解析器 + `init` 子命令；交互确认逻辑；rich Panel 输出 |
| `translation/config.py` | 新增 `init_config(force: bool = False) -> str` 函数，纯逻辑无 UI |

### init_config() 函数

```python
def init_config(force: bool = False) -> str:
    """Create ~/.fyfile/config.yaml with default template.

    Args:
        force: If True, overwrite existing file.

    Returns:
        Status string: "created", "exists", or "error".
    """
```

行为：
1. 文件不存在 → 创建父目录 → 原子写入（tmp + rename，复用现有模式）→ 返回 `"created"`
2. 文件存在 + `force=False` → 返回 `"exists"`
3. 文件存在 + `force=True` → 覆写 → 返回 `"created"`
4. 写入失败 → 返回 `"error"`

### main.py 集成

在 `build_arg_parser()` 中添加子解析器层级：

```
fyfile
├── (原有翻译子命令，保持默认行为)
└── config
    └── init
```

使用 `argparse` subparser。翻译参数保持为位置参数，`config` 通过子命令区分。关键点：当用户输入 `fyfile config init` 时，不进入翻译流程，仅执行配置初始化。

### 交互确认

使用 `rich.prompt.Confirm` 处理已存在文件的确认：

```
$ fyfile config init
Config file already exists: ~/.fyfile/config.yaml
Overwrite? [y/N]:
```

- 用户输入 `y`/`yes` → 调用 `init_config(force=True)` → 成功面板
- 用户输入 `n`/`no`/回车 → 跳过面板

### 终端 UI

```
# 创建成功
╭──────────── Success ────────────╮
│ ✓ Config file created           │
│   ~/.fyfile/config.yaml         │
╰─────────────────────────────────╯

# 已存在跳过
╭──────────── Notice ─────────────╮
│ Config file already exists.     │
│ Skipped.                        │
╰─────────────────────────────────╯

# 写入失败
╭──────────── Error ──────────────╮
│ Failed to create config file.   │
│ ~/.fyfile/config.yaml           │
╰─────────────────────────────────╯
```

## 与现有逻辑的关系

- `load_config()` **保持不变**——继续在 openai 后端翻译时自动创建配置文件（fallback 行为）
- `config init` 是新加的**显式入口**，让用户在翻译前就能确认配置就位
- 两者的模板内容完全一致（共用 `DEFAULT_CONFIG_TEMPLATE`）
- 两者互不冲突：`init` 创建后 `load_config()` 直接读取；用户跳过 `init` 直接翻译也完全正常

## 测试策略

| 类型 | 测试内容 |
|------|----------|
| 单元测试 `test_config.py` | `init_config(force=False)` 创建新文件；`init_config(force=False)` 文件已存在返回 `"exists"`；`init_config(force=True)` 覆写已有文件；写入权限不足返回 `"error"` |
| 单元测试 `test_main.py` | `config init` 子命令被正确解析；Translating args 与 `config init` 互不干扰 |

## 文件变更清单

| 操作 | 文件 |
|------|------|
| 修改 | `translation/config.py` — 新增 `init_config()` 函数 |
| 修改 | `main.py` — 添加 `config init` 子命令解析与处理 |
| 修改 | `tests/test_config.py` — 新增 `init_config` 单元测试 |
| 修改 | `tests/test_main.py` — 新增子命令解析测试 |
