# fyfile CLI 框架迁移设计规格

## 概述

将 fyfile 的命令行参数解析从标准库 `argparse` 迁移到 `typer`，利用类型提示驱动的方式简化代码、删除 argparse 样板测试，同时保持 CLI 接口完全兼容。

## 选型决策

选择 **Typer** 而非 Click 或保持 argparse：

- 项目已是 Python 3.11+，全面使用类型提示
- 项目已依赖 `rich` 做终端 UI，两者生态契合
- Typer 底层基于 Click，成熟稳定
- `typer.testing.CliRunner` 让测试更干净（不再 monkeypatch `sys.argv`）
- 函数签名即 CLI 定义，代码最精简

## CLI 接口（不变）

```
fyfile INPUT -o OUTPUT -b {tencent,openai} [选项]
fyfile config init
```

| 参数 | 类型 | 说明 |
|------|------|------|
| `INPUT` | 位置参数 | 输入文件路径 |
| `-o, --output` | 必需 | 输出文件路径 |
| `-b, --backend` | 必需 | `tencent` 或 `openai` |
| `-m, --model` | 可选 | 模型名，仅 openai 后端。默认 `glm-4-flash` |
| `--source-lang` | 可选 | 源语言，默认 `auto` |
| `--target-lang` | 可选 | 目标语言，默认 `zh` |

## main.py 改造

### 当前结构 → 迁移后

```
main.py (401 行)                    main.py (~250 行)
├── build_translate_parser() 38行   ├── app = typer.Typer()
├── build_config_parser() 9行       ├── config_app = typer.Typer()
├── main() 手动路由 12行            │
├── resolve_openai_provider()       ├── translate()           ← 翻译命令
├── create_backend()                ├── config_init()         ← config init 命令
├── handle_config_init()            ├── resolve_openai_provider()  ← 不变
└── main()                          ├── create_backend()          ← 简化参数
                                    └── main() → app()            ← 1 行
```

### 关键简化

| 当前代码 | 迁移后 |
|---|---|
| `build_translate_parser()` 手动定义参数 | 删除，参数定义在 `translate()` 函数签名中 |
| `build_config_parser()` 手动定义子命令 | 删除，用 `@config_app.command()` 替代 |
| `main()` 中检查 `sys.argv[1] == "config"` 手动路由 | 删除，Typer 自动路由子命令 |
| 手动 `Path(args.input).exists()` + `.is_file()` 校验 | `typer.Argument(exists=True, file_okay=True)` 内置 |
| `argparse.Namespace` 属性访问 | 普通函数参数，类型安全 |

### backend 参数校验

Typer 的 `Option` 不支持原生 `choices`。在 `translate()` 函数开头手动校验：

```python
if backend not in ("tencent", "openai"):
    raise typer.BadParameter("Must be 'tencent' or 'openai'")
```

### 子命令路由

```python
app = typer.Typer()
config_app = typer.Typer()
app.add_typer(config_app, name="config")

@app.command()
def translate(...): ...

@config_app.command(name="init")
def config_init(): ...
```

## 其他文件

| 文件 | 变更 |
|---|---|
| `translation/config.py` | 不变 |
| `translation/backend.py` | 不变 |
| `translation/tencent.py` | 不变 |
| `translation/openai.py` | 不变 |
| `translation/__init__.py` | 不变 |
| `pyproject.toml` | 添加 `typer` 依赖 |
| `tests/test_main.py` | 部分重写（见测试策略） |
| `tests/test_config.py` | 不变 |

## 测试策略

### 测试变更一览

| 当前测试 | 处理方式 |
|---|---|
| `TestBuildTranslateParser` (~45行) | **删除** — Typer 内置保证参数解析正确性 |
| `TestBuildConfigParser` (~10行) | **删除** — 子命令路由由 Typer 内置保证 |
| `TestResolveOpenaiProvider` (~25行) | 保留不变 |
| `TestCreateBackend` (~65行) | 保留，args 构造从 `argparse.Namespace` 改为普通参数 |
| `TestHandleConfigInit` (~50行) | 保留，改用 `CliRunner` 替代 sys.argv monkeypatch |
| `TestMainIntegration` (~110行) | 保留，改用 `CliRunner` |

### CliRunner 替代 sys.argv monkeypatch

**当前方式：**
```python
monkeypatch.setattr(sys, "argv", ["fyfile", str(input), "-o", str(output), "-b", "tencent"])
main()
```

**迁移后：**
```python
from typer.testing import CliRunner

runner = CliRunner()
result = runner.invoke(app, [str(input), "-o", str(output), "-b", "tencent"])
assert result.exit_code == 0
```

优势：不污染全局状态，可直接断言 exit_code / stdout / stderr。

### 净效果

- 删除约 55 行 argparse 验证测试
- test_main.py 从 388 行缩减到 ~300 行
- `_make_args()` 辅助函数不再需要

## 错误处理（不变）

| 场景 | 行为 |
|---|---|
| 输入文件不存在 | Typer `exists=True` 自动拦截，exit 2 |
| 非 UTF-8 编码 | `UnicodeDecodeError` 捕获 → Panel → exit 1 |
| 空文件 | 警告 Panel → 写空输出 |
| 后端未配置 | `is_configured` 检查 → Panel → exit 1 |
| API 调用失败 | `except Exception` → Panel → exit 2 |
| 输出写入失败 | `OSError` 捕获 → Panel → exit 1 |

## 文件变更清单

| 操作 | 文件 |
|---|---|
| 修改 | `main.py` — argparse → typer 重构 |
| 修改 | `pyproject.toml` — 添加 typer 依赖 |
| 修改 | `tests/test_main.py` — 删除 argparse 测试，CliRunner 改写 |

## 兼容性

CLI 接口完全向后兼容，所有现有参数和子命令行为不变。
