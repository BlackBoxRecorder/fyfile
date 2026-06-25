# fyfile

CLI tool to translate English text files to Chinese via Tencent Cloud or OpenAI-compatible LLMs (DeepSeek).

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

### Backend: OpenAI-compatible (DeepSeek)

Create `~/.fyfile/config.yaml`:

```yaml
openai:
  deepseek:
    base_url: https://api.deepseek.com/v1/
    model: deepseek-v4-flash
```

```bash
export DEEPSEEK_API_KEY=your_key
fyfile input.txt -o output.txt -b openai
fyfile input.txt -o output.txt -b openai --model deepseek-v4-flash
```

## Options

| Option | Required | Description |
|--------|----------|-------------|
| `input` | Yes | Input file path (UTF-8) |
| `-o, --output` | Yes | Output file path |
| `-b, --backend` | Yes | `tencent` or `openai` |
| `-m, --model` | No | Model name (openai only, default: deepseek-v4-flash) |
| `--source-lang` | No | Source language (default: auto) |
| `--target-lang` | No | Target language (default: zh) |

## Testing

### Install dev dependencies

```bash
uv sync --dev
```

### Run unit tests

```bash
uv run pytest tests/ -v
```

Unit tests use mocked backends and do **not** require real API credentials.

### Run integration tests

Integration tests call real APIs and require valid credentials:

```bash
# Tencent Cloud
export TENCENT_SECRET_ID=your_id
export TENCENT_SECRET_KEY=your_key

# OpenAI / DeepSeek
export DEEPSEEK_API_KEY=your_key

uv run pytest tests/ -v -m integration
```

To run all tests (unit + integration):

```bash
uv run pytest tests/ -v -m ""
```

> **Note:** Integration tests are auto-skipped when the required environment variables are not set.
