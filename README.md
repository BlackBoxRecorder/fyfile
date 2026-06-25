# fyfile

CLI tool to translate English text files to Chinese via Tencent Cloud or OpenAI-compatible LLMs (GLM/DeepSeek).

## Installation

```bash
pip install .
```

## Usage

```bash
fyfile <input> -o <output> -b <backend> [options]
```

### Backend: Tencent Cloud

```bash
export TENCENT_SECRET_ID=your_id
export TENCENT_SECRET_KEY=your_key
fyfile input.txt -o output.txt -b tencent
```

### Backend: OpenAI-compatible (GLM / DeepSeek)

Create `~/.fyfile/config.yaml`:

```yaml
openai:
  glm:
    base_url: https://open.bigmodel.cn/api/paas/v4/
    model: glm-4.7-flash
  deepseek:
    base_url: https://api.deepseek.com/v1/
    model: deepseek-v4-flash
```

```bash
export GLM_API_KEY=your_key
fyfile input.txt -o output.txt -b openai
fyfile input.txt -o output.txt -b openai --model deepseek-v4-flash
```

## Options

| Option | Required | Description |
|--------|----------|-------------|
| `input` | Yes | Input file path (UTF-8) |
| `-o, --output` | Yes | Output file path |
| `-b, --backend` | Yes | `tencent` or `openai` |
| `-m, --model` | No | Model name (openai only, default: glm-4.7-flash) |
| `--source-lang` | No | Source language (default: auto) |
| `--target-lang` | No | Target language (default: zh) |
