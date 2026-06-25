"""Gradio web UI for fyfile translation."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import gradio as gr

from translation import TencentService, OpenAIService, load_config

logger = logging.getLogger(__name__)

ENGINE_CHOICES = ["腾讯机器翻译", "大模型翻译"]
DIRECTION_CHOICES = ["英译中", "中译英"]


def load_models_from_config() -> list[str]:
    """Extract available model names from config.yaml."""
    config = load_config(auto_create=False)
    openai_config = config.get("openai", {})
    if not isinstance(openai_config, dict):
        return []
    models: list[str] = []
    for provider_conf in openai_config.values():
        if isinstance(provider_conf, dict) and provider_conf.get("model"):
            models.append(provider_conf["model"])
    return models


def _get_openai_providers(config: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return provider_name -> provider_config for valid openai providers."""
    openai_config = config.get("openai", {})
    if not isinstance(openai_config, dict):
        return {}
    return {
        k: v for k, v in openai_config.items() if isinstance(v, dict) and v.get("model")
    }


def _resolve_provider_by_model(model_name: str, config: dict[str, Any]) -> str:
    """Find provider key matching the given model name."""
    for provider_key, provider_conf in config.get("openai", {}).items():
        if isinstance(provider_conf, dict) and provider_conf.get("model") == model_name:
            return provider_key
    return ""


def handle_file_upload(file: str | None) -> str:
    """Read uploaded file content as UTF-8 text.

    Args:
        file: Path to the uploaded file, or None if no file selected.

    Returns:
        File content as string.

    Raises:
        gr.Error: If the file cannot be read or is not UTF-8 encoded.
    """
    if file is None:
        return ""
    file_path = Path(file)
    try:
        return file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise gr.Error("文件编码不支持，请使用 UTF-8 编码的文本文件")
    except OSError:
        raise gr.Error("仅支持文本文件（.txt, .md 等）")


def handle_translate(
    engine: str,
    model: str | None,
    direction: str,
    text: str,
) -> str:
    """Translate text using the selected backend.

    Args:
        engine: "腾讯机器翻译" or "大模型翻译".
        model: Model name for openai backend (may be None).
        direction: "英译中" or "中译英".
        text: Source text to translate.

    Returns:
        Translated text.

    Raises:
        gr.Error: On empty input, misconfiguration, or API failure.
    """
    if not text or not text.strip():
        raise gr.Error("请输入待翻译文本")

    # Map direction to source/target language codes
    if direction == "英译中":
        source_lang, target_lang = "en", "zh"
    elif direction == "中译英":
        source_lang, target_lang = "zh", "en"
    else:  # pragma: no cover — Dropdown restricts choices to the two above
        raise gr.Error(f"不支持的翻译方向: {direction}")

    try:
        if engine == "腾讯机器翻译":
            backend = TencentService()
        else:
            # 大模型翻译
            config = load_config(auto_create=False)
            providers = _get_openai_providers(config)
            if not providers:
                raise gr.Error("未配置大模型，请运行 `fyfile config init`")

            # Determine provider and model
            if model:
                provider = _resolve_provider_by_model(model, config)
                if not provider:
                    raise gr.Error(f"未找到模型配置: {model}")
            else:
                # Single model case — use the only available provider
                provider = next(iter(providers))

            backend = OpenAIService(provider, config=config)
            if model:
                backend.set_model(model)

        if not backend.is_configured:
            if engine == "腾讯机器翻译":
                raise gr.Error(
                    "腾讯云凭证未配置，请设置 TENCENT_SECRET_ID "
                    "和 TENCENT_SECRET_KEY 环境变量"
                )
            else:
                raise gr.Error(
                    "大模型未配置，请检查 ~/.fyfile/config.yaml "
                    "并设置对应的 API_KEY 环境变量"
                )

        result = backend.translate(
            text, source_lang=source_lang, target_lang=target_lang
        )
        return result["translated_text"]

    except gr.Error:
        raise
    except Exception as exc:
        logger.exception("Translation failed")
        return f"❌ 翻译失败: {exc}"


def on_engine_change(engine: str) -> gr.Dropdown:
    """Handle engine dropdown change — update model dropdown visibility/choices.

    When switching to 大模型翻译:
    - Multiple models: show dropdown with choices
    - Single model: hide dropdown (auto-use the only model)
    - No models: hide dropdown (error shown on translate)

    When switching to 腾讯机器翻译: hide dropdown.
    """
    if engine != "大模型翻译":
        return gr.Dropdown(choices=[], value=None, visible=False, interactive=False)

    models = load_models_from_config()
    if len(models) <= 1:
        value = models[0] if models else None
        return gr.Dropdown(
            choices=models, value=value, visible=False, interactive=False
        )

    return gr.Dropdown(
        choices=models,
        value=models[0],
        visible=True,
        interactive=True,
    )


def create_ui() -> gr.Blocks:
    """Build and return the Gradio Blocks UI."""
    with gr.Blocks(title="fyfile 翻译工具") as demo:
        # ── Title ──
        gr.Markdown(
            """<h1 style="text-align: center;">fyfile 翻译工具</h1>""",
        )

        # ── Engine / Direction / Model row ──
        with gr.Row():
            engine_dd = gr.Dropdown(
                choices=ENGINE_CHOICES,
                value="腾讯机器翻译",
                label="翻译引擎",
                scale=1,
            )
            direction_dd = gr.Dropdown(
                choices=DIRECTION_CHOICES,
                value="英译中",
                label="翻译方向",
                scale=1,
            )
            model_dd = gr.Dropdown(
                choices=[],
                value=None,
                label="模型",
                visible=False,
                interactive=False,
                scale=1,
            )

        # ── Input / Output columns ──
        with gr.Row(equal_height=True):
            with gr.Column(scale=1):
                input_area = gr.TextArea(
                    label="输入文本",
                    placeholder="在此输入或拖放文件...",
                    lines=15,
                )
                file_upload = gr.File(
                    label="上传文件",
                    file_types=[
                        ".txt",
                        ".md",
                        ".text",
                        ".markdown",
                        ".json",
                        ".yaml",
                        ".yml",
                        ".py",
                        ".csv",
                        ".html",
                        ".xml",
                        ".rst",
                        ".tex",
                    ],
                    type="filepath",
                )
            with gr.Column(scale=1):
                output_area = gr.TextArea(
                    label="翻译结果",
                    lines=15,
                    interactive=False,
                )
                with gr.Row():
                    copy_btn = gr.Button("📋 复制", scale=1, elem_id="copy-btn")
                    clear_btn = gr.Button("🗑 清空", scale=1)

        # ── Translate button ──
        translate_btn = gr.Button("🔄 翻译", variant="primary")

        # ── Event bindings ──

        # Engine change → update model dropdown
        engine_dd.change(
            fn=on_engine_change,
            inputs=[engine_dd],
            outputs=[model_dd],
        )

        # File upload → fill input textarea
        file_upload.change(
            fn=handle_file_upload,
            inputs=[file_upload],
            outputs=[input_area],
        )

        # Translate (with loading feedback)
        translate_btn.click(
            fn=lambda: (
                gr.Button("⏳ 翻译中...", interactive=False, variant="secondary"),
                "",
            ),
            inputs=[],
            outputs=[translate_btn, output_area],
            queue=False,
        ).then(
            fn=handle_translate,
            inputs=[engine_dd, model_dd, direction_dd, input_area],
            outputs=[output_area],
        ).then(
            fn=lambda: gr.Button("🔄 翻译", interactive=True, variant="primary"),
            inputs=[],
            outputs=[translate_btn],
        )

        # Copy to clipboard (via JavaScript with visual feedback)
        copy_btn.click(
            fn=None,
            js="""
            (text) => {
                if (!text) return;
                const btn = document.querySelector('#copy-btn');
                navigator.clipboard.writeText(text).then(() => {
                    if (btn) {
                        const orig = btn.textContent;
                        btn.textContent = '✅ 已复制';
                        setTimeout(() => { btn.textContent = orig; }, 1500);
                    }
                }).catch(() => { alert('复制失败，请手动复制'); });
            }
            """,
            inputs=[output_area],
        )

        # Clear output
        clear_btn.click(
            fn=lambda: "",
            inputs=[],
            outputs=[output_area],
        )

    return demo
