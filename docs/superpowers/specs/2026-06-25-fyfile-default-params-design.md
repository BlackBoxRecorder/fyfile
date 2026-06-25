# fyfile 默认命令行参数优化设计

## 概述

将 `--output` 和 `--backend` 从必选参数改为可选参数，提供合理的默认值，降低日常使用门槛。

## 需求

1. `--backend` 默认值为 `openai`
2. `--output` 默认输出到当前目录，文件名与输入文件名一致
3. 当默认输出路径与输入文件路径相同时（同名冲突），自动在文件扩展名前加 `_zh` 后缀，如 `foo.txt` → `foo_zh.txt`

## 方案选择

**方案 A：函数体内动态解析（选定）** — `output` 默认 `None`，在 `translate()` 函数体内根据 `infile` 计算出实际路径。

- 优点：简单直接，改动最小，逻辑集中
- 缺点：`--help` 无法自动显示动态默认值（通过 help 文本说明弥补）

不选方案 B（Typer callback 钩子）因为对这个小改动而言过度设计，增加不必要的复杂度。

## 参数声明变更

### `--backend` / `-b`

```python
# 之前
backend: Annotated[str, typer.Option("-b", "--backend", help="...")]

# 之后
backend: Annotated[
    str,
    typer.Option("-b", "--backend", help="Translation backend: tencent or openai (default: openai)."),
] = "openai"
```

### `--output` / `-o`

```python
# 之前
output: Annotated[Path, typer.Option("-o", "--output", help="...")]

# 之后
output: Annotated[
    Path | None,
    typer.Option("-o", "--output", help="Output file path (default: ./<input_name> in current directory, auto-renamed with _zh if same as input)."),
] = None
```

## 动态解析逻辑

位置：输入文件校验通过后、读取文件内容前（`main.py` translate 函数，当前 line 291 之后）。

```python
if output is None:
    default_name = infile.name
    output = Path.cwd() / default_name
    if output.resolve() == infile.resolve():
        output = Path.cwd() / f"{infile.stem}_zh{infile.suffix}"
```

## 使用示例

```text
fyfile input.txt                    # output → ./input.txt, backend → openai
fyfile input.txt -b tencent         # output → ./input.txt, backend → tencent
fyfile input.txt -o result.txt      # 指定输出
fyfile input.txt -o result.txt -b tencent
fyfile config init
```

## 错误处理 & 边界情况

| 场景 | 行为 |
|---|---|
| 输入文件不在当前目录 | 默认 output 写到 `./<name>`，无冲突 |
| 输入文件在当前目录 | 输出自动加 `_zh`，如 `foo.txt` → `foo_zh.txt` |
| 输出目录不存在 | 现有 `output.parent.mkdir(parents=True, exist_ok=True)` 已覆盖 |
| 省略 `--backend` 但未配置 openai | 现有错误提示逻辑不变，提示配置 config.yaml |
| 省略 `--backend` 但未设置 API key | 现有 `is_configured` 检查不变 |

## 测试计划

### 现有测试

全部显式传入 `-o` 和 `-b`，行为不变，无需修改。

### 新增测试

| 测试场景 | 预期 |
|---|---|
| 省略 `--backend` | 默认 openai，创建 OpenAIService |
| 省略 `--output`，输入在别的目录 | 输出到 `./<输入文件名>` |
| 省略 `--output`，输入在当前目录 | 输出到 `./<stem>_zh.<ext>` |
| 省略两者 | 默认 openai + 动态 output |
| `--help` 输出 | 显示 `[default: openai]` 和 output 默认说明 |
| 显式传 `-o` 仍覆盖默认 | 行为不变 |

测试注意事项：
- 需 monkeypatch `Path.cwd` 控制当前目录
- 同名冲突测试需构造输入文件在 cwd 下的场景

## 涉及文件

- `main.py` — 参数声明 + 动态解析逻辑 + 使用示例注释
- `tests/test_main.py` — 新增默认参数测试用例
