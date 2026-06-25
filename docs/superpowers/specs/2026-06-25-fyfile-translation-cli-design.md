# fyfile 翻译 CLI 设计规格

## 概述

一个 Python 命令行工具，将英文文本文件全文翻译为中文并保存。支持两个翻译后端：腾讯云机器翻译和 OpenAI 兼容的大模型翻译（GLM/DeepSeek）。

## 核心决策

| 决策 | 选择 |
|------|------|
| 翻译粒度 | 全文整体翻译 |
| 输出方式 | 命令行指定输出路径 (`-o`) |
| 大模型接入 | OpenAI 兼容统一适配器 |
| API Key | 各后端独立环境变量 |
| 模型配置 | `~/.fyfile/config.yaml` |
| 依赖管理 | `uv add` |

## 架构

```
fyfile/
├── main.py                  # CLI 入口：argparse 参数解析 + 翻译编排
├── translation/
│   ├── __init__.py
│   ├── backend.py           # TranslationBackend Protocol 定义
│   ├── tencent.py           # TencentService（从 tencent_translation.py 迁移）
│   └── openai.py            # OpenAIService（新增，OpenAI 兼容）
├── pyproject.toml
```

### 后端协议

```python
class TranslationBackend(Protocol):
    @property
    def is_configured(self) -> bool: ...

    def translate(self, text: str, source_lang: str = "auto", target_lang: str = "zh") -> dict[str, str]:
        """返回 {'translated_text': ..., 'source_lang': ..., 'target_lang': ...}"""
```

两个后端 `TencentService` 和 `OpenAIService` 各自实现该协议。

## CLI 接口

```
fyfile <输入文件> -o <输出文件> -b <后端> [选项]
```

### 参数

| 参数 | 必需 | 说明 |
|------|------|------|
| `input` | 是 | 位置参数，输入文件路径 |
| `-o, --output` | 是 | 输出文件路径 |
| `-b, --backend` | 是 | 后端选择：`tencent` 或 `openai` |
| `-m, --model` | 否 | 模型名，仅 openai 后端。默认 `glm-4-flash` |
| `--source-lang` | 否 | 源语言，默认 `auto` |
| `--target-lang` | 否 | 目标语言，默认 `zh` |

### 环境变量

| 变量 | 后端 | 说明 |
|------|------|------|
| `TENCENT_SECRET_ID` | tencent | 腾讯云 SecretId |
| `TENCENT_SECRET_KEY` | tencent | 腾讯云 SecretKey |
| `GLM_API_KEY` | openai (glm) | 智谱 API Key |
| `DEEPSEEK_API_KEY` | openai (deepseek) | DeepSeek API Key |

### OpenAI 后端 System Prompt

```
You are a professional translator. Translate the following text from {source} to {target}.

CRITICAL RULES:
1. Preserve ALL Markdown formatting exactly as-is (headings, bold, italic, links, code blocks, lists, tables, etc.)
2. Only translate natural language text, do NOT modify any Markdown syntax, URLs, or image paths
3. Keep the same structure: line breaks, blank lines, indentation must remain unchanged
4. Do NOT add, remove, or modify any characters that are part of Markdown syntax
5. Code blocks and inline code must NOT be translated
```

### 配置文件 `~/.fyfile/config.yaml`

```yaml
openai:
  glm:
    base_url: https://open.bigmodel.cn/api/paas/v4/
    model: glm-4-flash
  deepseek:
    base_url: https://api.deepseek.com/v1/
    model: deepseek-chat
```

- API Key 只走环境变量（安全）
- model、base_url 等走配置文件
- CLI `--model` 参数可覆盖配置中的 model

## 模型选择流程（openai 后端）

```
--model 参数未提供 → 默认 "glm-4-flash" → 匹配 config 中 glm.model → 使用 glm
--model 指定 "deepseek-chat" → 在 config 各 provider 中匹配 → 使用 deepseek
--model 指定未匹配的值 → 报错提示
```

匹配到 provider 后，用对应环境变量 `{PROVIDER}_API_KEY` 和配置中的 `base_url` 创建客户端。

## 终端 UI（rich）

使用 `rich` 库提供友好的终端交互：

- 翻译过程中显示 **spinner 动画**（`[cyan]正在翻译...`）
- 完成后成功/失败用 **绿色/红色 Panel** 展示
- 显示关键信息：文件大小、耗时、token 用量（LLM 后端）

## 翻译流程

```
1. 解析命令行参数
2. openai 后端时加载 ~/.fyfile/config.yaml
3. 根据 -b + -m 创建后端实例
4. 检查 backend.is_configured → 未配置则报错退出 (exit 1)
5. 读取输入文件（UTF-8）
6. 显示 spinner 动画，调用 backend.translate(text, source_lang, target_lang)
7. 停止 spinner，写入输出文件（UTF-8，自动创建父目录）
8. 用 rich Panel 展示翻译结果摘要
```

## Markdown 保真

LLM 翻译时在 system prompt 中明确要求：

- 保留所有 Markdown 语法不动（`#` `**` `[]()` 代码块等）
- 只翻译自然语言文本内容
- 不改变任何符号、链接 URL、图片路径

腾讯 API 后端不保证 Markdown 保真，作为已知限制。

## 错误处理

| 场景 | 行为 |
|------|------|
| 输入文件不存在 | 报错，exit 1 |
| 输出路径父目录不存在 | 自动创建 |
| 环境变量未设置 | 启动时 is_configured 检查，给出具体缺失提示 |
| API 调用失败 | 捕获异常打印，exit 2 |
| 文件编码非 UTF-8 | 以 UTF-8 尝试，失败则报错 |
| 配置文件不存在 | openai 后端给出提示，tencent 后端忽略 |

## 依赖

通过 `uv add` 添加：

- `httpx` — 已有（腾讯 API 所用）
- `openai` — OpenAI 兼容 API 客户端
- `pyyaml` — 配置文件解析
- `rich` — 终端美化（spinner 动画、彩色输出）

## 文件变更清单

| 操作 | 文件 |
|------|------|
| 改写 | `main.py` — 完整 CLI 入口 |
| 删除 | `tencent_translation.py` — 内容迁移 |
| 新增 | `translation/__init__.py` |
| 新增 | `translation/backend.py` — Protocol 定义 |
| 新增 | `translation/tencent.py` — 迁移并小改 |
| 新增 | `translation/openai.py` — 新增 |
| 修改 | `pyproject.toml` — uv add 自动更新 |
