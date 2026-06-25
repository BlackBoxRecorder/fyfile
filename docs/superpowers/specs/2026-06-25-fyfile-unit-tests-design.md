# fyfile 单元测试设计规格

## 概述

为 fyfile 翻译 CLI 工具编写分层测试：纯逻辑层用单元测试覆盖代码正确性，集成层用真实 API 调用验证端到端行为。测试框架使用 pytest。带真实 API 调用的测试用例通过 `@pytest.mark.integration` 标记，支持按需跳过。

## 核心决策

| 决策 | 选择 |
|------|------|
| 测试框架 | pytest |
| 测试策略 | 分层混合：纯单元 + 真实 API 集成测试 |
| 集成测试标记 | `@pytest.mark.integration`，`pytest -m "not integration"` 跳过 |
| 集成测试前提 | 依赖真实环境变量和 `~/.fyfile/config.yaml`，配置缺失则测试失败 |
| 对外部依赖态度 | 不 mock API/HTTP，真实调用；纯逻辑测试不依赖网络 |

## 文件结构

```
fyfile/
├── tests/
│   ├── __init__.py
│   ├── conftest.py           # 共享 fixtures（临时目录、样本文件等）
│   ├── test_config.py        # config.py 配置加载逻辑（纯单元）
│   ├── test_tencent.py       # TencentService 签名逻辑（单元）+ 翻译调用（集成）
│   ├── test_openai.py        # OpenAIService 配置/模型逻辑（单元）+ 翻译调用（集成）
│   └── test_main.py          # CLI 参数解析、后端创建、错误处理（单元）+ 端到端流程（集成）
```

## pytest 配置（pyproject.toml）

```toml
[tool.pytest.ini_options]
markers = [
    "integration: tests that require real API calls and valid credentials",
]
testpaths = ["tests"]
```

## 依赖变更

在 `pyproject.toml` 的 `[project]` 中添加 `[project.optional-dependencies]`：

```toml
[project.optional-dependencies]
dev = ["pytest>=8.0"]
```

## Fixtures 设计（conftest.py）

| Fixture | 作用域 | 说明 |
|---------|--------|------|
| `temp_dir` | function | `tmp_path` 别名，提供临时工作目录 |
| `sample_en_file` | function | 创建一个临时英文文本文件，返回 Path |
| `sample_md_file` | function | 创建一个含 Markdown 的英文文本文件，返回 Path |
| `sample_config_yaml` | function | 在 `tmp_path/.fyfile/` 下创建模拟 config.yaml |
| `empty_file` | function | 创建一个空文件 |

## 测试用例设计

### test_config.py — 配置加载（全部纯单元）

| # | 测试场景 | 预期 |
|---|---------|------|
| 1 | 配置文件存在且格式正确 | 返回解析后的 dict，含 `openai` 键 |
| 2 | 配置文件不存在（`~/.fyfile/config.yaml` 路径无文件） | 返回空 `{}` |
| 3 | 配置文件 YAML 格式错误 | 返回空 `{}` |
| 4 | 配置文件存在但内容为空（null/空文档） | 返回空 `{}` |

实现要点：
- 利用 `tmp_path` + `monkeypatch` 修改 `Path.home()` 或直接 patch `load_config` 中的 config_path。
- 每种场景创建一个临时 yaml 文件传给 `load_config`（或 monkeypatch `config_path`）。
- 格式错误场景验证 `caplog` 中有 warning 日志。

### test_tencent.py — 腾讯云服务

#### 纯单元（无需网络）

| # | 测试场景 | 预期 |
|---|---------|------|
| 1 | 环境变量 `TENCENT_SECRET_ID`/`_KEY` 均未设置 `is_configured` | `False` |
| 2 | 仅设置 `SECRET_ID`，未设 `SECRET_KEY` | `False` |
| 3 | 环境变量已设置时 `is_configured` | `True` |
| 4 | 未配置时调用 `translate()` | 抛 `ValueError`，信息包含 "not configured" |
| 5 | `_sign()` HMAC-SHA256 输出正确性 | 用已知 key+msg 验证 hex digest 结果 |
| 6 | `_build_headers()` 返回必须的签名字段 | Authorization 含 `TC3-HMAC-SHA256`、Credential、SignedHeaders、Signature；Content-Type 为 `application/json; charset=utf-8`；Host 为 `tmt.tencentcloudapi.com`；X-TC-Action 为 `TextTranslate` |

#### 集成（标记 `@pytest.mark.integration`）

| # | 测试场景 | 预期 |
|---|---------|------|
| 7 | 翻译简单英文到中文（`source_lang="auto"`, `target_lang="zh"`） | `translated_text` 非空字符串，包含中文字符 |
| 8 | 指定源语言 `en` → `zh` | 正常返回 |
| 9 | 返回结果字典 key 完整 | 包含 `translated_text`、`source_lang`、`target_lang` |

### test_openai.py — OpenAI 服务

#### 纯单元（无需网络）

| # | 测试场景 | 预期 |
|---|---------|------|
| 1 | provider="glm"，环境变量 `GLM_API_KEY` 未设置时 `is_configured` | `False` |
| 2 | provider="deepseek"，环境变量 `DEEPSEEK_API_KEY` 未设置时 `is_configured` | `False` |
| 3 | 未配置时调用 `translate()` | 抛 `ValueError` |
| 4 | `set_model("custom-model")` 后 `model` 属性 | 返回 `"custom-model"` |
| 5 | 实例化时 `model` 属性来自配置文件 | 与 `~/.fyfile/config.yaml` 中 provider.model 一致 |
| 6 | provider 在 config 中不存在时有合理行为 | `base_url` 为空，`is_configured` 为 `False` |

#### 集成（标记 `@pytest.mark.integration`）

| # | 测试场景 | 预期 |
|---|---------|------|
| 7 | GLM 翻译英文 Markdown 文本 | `translated_text` 含中文，Markdown 语法符（`#`, `**`, `[]()`）原样保留 |
| 8 | DeepSeek 翻译英文 Markdown 文本 | 同上 |
| 9 | 返回结果含 `usage` token 统计 | `total_tokens` > 0，含 `prompt_tokens` 和 `completion_tokens` |
| 10 | 返回结果字典 key 完整 | 包含 `translated_text`、`source_lang`、`target_lang` |

### test_main.py — CLI 编排

#### 纯单元

| # | 测试场景 | 预期 |
|---|---------|------|
| 1 | `build_arg_parser()` 解析完整参数 | `args.input`、`args.output`、`args.backend`、`args.model` 正确 |
| 2 | `build_arg_parser()` 缺少 `-o` | `SystemExit` |
| 3 | `build_arg_parser()` 缺少 `-b` | `SystemExit` |
| 4 | `build_arg_parser()` 的 `-b` 值非法（非 tencent/openai） | `SystemExit` |
| 5 | `build_arg_parser()` 不传 `--model` 时默认 `None` | `args.model is None` |
| 6 | `resolve_openai_provider("glm-4-flash", config)` | 返回 `"glm"` |
| 7 | `resolve_openai_provider("deepseek-chat", config)` | 返回 `"deepseek"` |
| 8 | `resolve_openai_provider("unknown-model", config)` | `sys.exit(1)`，错误信息含 "Unknown model" |
| 9 | `resolve_openai_provider` 的 config 中 `openai` 不是 dict | `sys.exit(1)`，含 type 错误信息 |
| 10 | `create_backend(tencent)` 不带 `--model` | 返回 `TencentService` 实例 |
| 11 | `create_backend(tencent)` 带 `--model` 参数 | 打印 warning（含 "ignored"），仍返回 `TencentService` |
| 12 | `create_backend(openai)` 配置文件不存在 | `sys.exit(1)`，含 "not found" |
| 13 | `create_backend(openai)` 默认 model "glm-4-flash" | 返回 `OpenAIService("glm")` |

#### 集成（标记 `@pytest.mark.integration`）

| # | 测试场景 | 预期 |
|---|---------|------|
| 14 | `main()` 完整流程：英文文件 → tencent 翻译 → 输出文件 | 输出文件存在，内容非空且含中文 |
| 15 | `main()` 完整流程：英文 Markdown 文件 → openai 翻译 → 输出文件 | 输出文件存在，Markdown 语法保留 |
| 16 | `main()` 输入文件不存在 | exit 1，stderr 含 "not found" |
| 17 | `main()` 输入文件为空 | exit 0，输出文件存在且为空 |
| 18 | `main()` 输入文件非 UTF-8 编码 | exit 1，错误信息含 "UTF-8" |

## 翻译样本内容

用于集成测试的输入样本：

**纯英文文本**（`sample_en`）：
```
Hello world. This is a test file for translation.
The quick brown fox jumps over the lazy dog.
```

**Markdown 文本**（`sample_md`）：
```markdown
# Getting Started

This guide will help you **set up** the project.

## Prerequisites

- Node.js >= 18
- Python >= 3.11

## Installation

Run the following command:

```bash
npm install
```

For more details, see the [documentation](https://example.com/docs).
```

## 测试执行方式

```bash
# 仅纯单元测试（快速，无需网络）
pytest -m "not integration" -v

# 仅集成测试（需已配置环境变量和 config.yaml）
pytest -m "integration" -v

# 全部测试
pytest -v
```

## 错误处理预期

集成测试的前提条件：环境变量和 `~/.fyfile/config.yaml` 已正确配置。测试本身不做额外验证配置有效性的逻辑——如果配置缺失或 API Key 无效，测试会因真实 API 调用失败而直接失败。这是设计意图：测试反映真实运行状态。

## 实现注意事项

### monkeypatch 策略

纯单元测试需要隔离真实的 `~/.fyfile/config.yaml` 和环境变量：

- **test_config.py**：patch `Path.home()` 指向 `tmp_path`，在 `tmp_path/.fyfile/` 下创建测试用 yaml。
- **test_tencent.py 单元测试**：
  - `is_configured` 测试用 `monkeypatch.delenv()` 清除/设置环境变量。
  - `_sign()` 和 `_build_headers()` 是纯静态方法，直接构造实例调用。
- **test_openai.py 单元测试**：
  - 需同时 patch 配置路径（`load_config` 或 `monkeypatch.setattr(Path, "home", ...)`）和环境变量。
  - `provider` 不存在的场景：patch `load_config` 返回不含该 provider 的 dict。
- **test_main.py 单元测试**：
  - `build_arg_parser()` 直接传参测试，不依赖文件系统。
  - `resolve_openai_provider()` 传入构造好的 dict，无需 patch。
  - `create_backend(openai)` 测试默认 model：需要 patch `load_config` 返回有效配置。
  - `create_backend(tencent)` 测试：无需 patch，只测逻辑分支。

### test_main.py 集成测试要点

- `main()` 调用 `sys.exit()`，测试需用 `pytest.raises(SystemExit)` 捕获，并通过 `capsys` 读取 stderr 验证错误信息。
- 成功流程的端到端测试需用 `monkeypatch.setattr(sys, "argv", [...])` 注入 CLI 参数，并提供 `tmp_path` 下的输入文件。
- `main()` 内部使用 `rich.console.Console` 输出，`capsys` 可捕获其输出。
