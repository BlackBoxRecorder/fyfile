"""fyfile — Translate text files from English to Chinese.

Usage:
    fyfile input.txt -o output.txt -b tencent
    fyfile input.txt -o output.txt -b openai
    fyfile input.txt -o output.txt -b openai --model deepseek-chat
"""

import argparse
import logging
import sys
import time
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.status import Status

from translation import (
    TencentService,
    OpenAIService,
    load_config,
    init_config,
    get_config_path,
)
from translation.backend import TranslationBackend

logger = logging.getLogger(__name__)
console = Console()


def build_translate_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the translate (default) command."""
    parser = argparse.ArgumentParser(
        prog="fyfile",
        description="Translate text files from English to Chinese.",
    )
    parser.add_argument(
        "input",
        type=str,
        help="Path to the input text file.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=str,
        required=True,
        help="Path to the output file.",
    )
    parser.add_argument(
        "-b",
        "--backend",
        type=str,
        required=True,
        choices=["tencent", "openai"],
        help="Translation backend: tencent or openai (GLM/DeepSeek).",
    )
    parser.add_argument(
        "-m",
        "--model",
        type=str,
        default=None,
        help="Model name for openai backend (default: glm-4-flash).",
    )
    parser.add_argument(
        "--source-lang",
        type=str,
        default="auto",
        help="Source language code (default: auto).",
    )
    parser.add_argument(
        "--target-lang",
        type=str,
        default="zh",
        help="Target language code (default: zh).",
    )
    return parser


def build_config_parser() -> argparse.ArgumentParser:
    """Build the argument parser for the 'config' subcommand."""
    parser = argparse.ArgumentParser(
        prog="fyfile config",
        description="Manage fyfile configuration.",
    )
    subparsers = parser.add_subparsers(dest="config_action")
    subparsers.add_parser("init", help="Initialize ~/.fyfile/config.yaml")
    return parser


def resolve_openai_provider(model_name: str, config: dict) -> str:
    """Find the provider key (glm/deepseek) matching the given model name.

    Args:
        model_name: The model name from --model argument.
        config: The full configuration dict.

    Returns:
        Provider key string (e.g. "glm", "deepseek").

    Raises:
        SystemExit: If no provider matches the model name.
    """
    openai_config = config.get("openai", {})
    if not isinstance(openai_config, dict):
        console.print(
            Panel(
                f"[red]Invalid config: 'openai' must be a mapping, got {type(openai_config).__name__}[/red]",
                title="Error",
                border_style="red",
            )
        )
        sys.exit(1)

    for provider_key, provider_conf in openai_config.items():
        if provider_conf.get("model") == model_name:
            return provider_key

    available = [
        f"  {k}: {v.get('model', 'unknown')}" for k, v in openai_config.items()
    ]
    console.print(
        Panel(
            f"[red]Unknown model: {model_name}[/red]\n\n"
            f"Available models in ~/.fyfile/config.yaml:\n" + "\n".join(available),
            title="Error",
            border_style="red",
        )
    )
    sys.exit(1)


def create_backend(args: argparse.Namespace) -> TranslationBackend:
    """Create a translation backend instance based on CLI arguments."""
    if args.backend == "tencent":
        if args.model is not None:
            console.print(
                Panel(
                    "[yellow]Warning: --model is ignored for the tencent backend.[/yellow]",
                    title="Warning",
                    border_style="yellow",
                )
            )
        return TencentService()

    # openai backend
    config = load_config()
    if not config:
        console.print(
            Panel(
                "[red]Failed to load configuration file.[/red]\n\n"
                "~/.fyfile/config.yaml could not be read or created.\n"
                "Please check directory permissions and YAML format.",
                title="Error",
                border_style="red",
            )
        )
        sys.exit(1)

    model_name = args.model or "glm-4-flash"
    provider = resolve_openai_provider(model_name, config)
    service = OpenAIService(provider, config=config)

    # Override model from CLI if explicitly provided
    if args.model:
        service.set_model(args.model)

    return service


def handle_config_init() -> None:
    """Handle the 'fyfile config init' subcommand."""
    config_path = get_config_path()
    if config_path is None:
        console.print(
            Panel(
                "[red]Could not determine home directory.[/red]",
                title="Error",
                border_style="red",
            )
        )
        sys.exit(1)

    status = init_config(force=False)
    if status == "created":
        console.print(
            Panel(
                f"[green]✓ Config file created[/green]\n\n  {config_path}",
                title="Success",
                border_style="green",
            )
        )
        return

    if status == "exists":
        from rich.prompt import Confirm

        if Confirm.ask(
            f"[yellow]Config file already exists:[/yellow] {config_path}\nOverwrite?",
            default=False,
        ):
            overwrite_status = init_config(force=True)
            if overwrite_status == "created":
                console.print(
                    Panel(
                        f"[green]✓ Config file overwritten[/green]\n\n  {config_path}",
                        title="Success",
                        border_style="green",
                    )
                )
            else:
                console.print(
                    Panel(
                        f"[red]Failed to overwrite config file.[/red]\n\n{config_path}",
                        title="Error",
                        border_style="red",
                    )
                )
                sys.exit(1)
        else:
            console.print(
                Panel(
                    "Config file already exists.\nSkipped.",
                    title="Notice",
                    border_style="yellow",
                )
            )
        return

    # status == "error"
    console.print(
        Panel(
            f"[red]Failed to create config file.[/red]\n\n{config_path}",
            title="Error",
            border_style="red",
        )
    )
    sys.exit(1)


def main() -> None:
    """Main entry point for fyfile CLI."""
    # Route subcommands by inspecting argv — only intercept when it is
    # clearly a config subcommand (not a file named "config").
    if (
        len(sys.argv) > 1
        and sys.argv[1] == "config"
        and (len(sys.argv) == 2 or sys.argv[2] in ("init", "-h", "--help"))
    ):
        config_parser = build_config_parser()
        config_args = config_parser.parse_args(sys.argv[2:])
        if config_args.config_action == "init":
            handle_config_init()
            return
        config_parser.print_help()
        return

    # Default: translation
    parser = build_translate_parser()
    args = parser.parse_args()

    # Validate input file
    input_path = Path(args.input)
    if not input_path.exists():
        console.print(
            Panel(
                f"[red]Input file not found: {args.input}[/red]",
                title="Error",
                border_style="red",
            )
        )
        sys.exit(1)
    if not input_path.is_file():
        console.print(
            Panel(
                f"[red]Not a regular file: {args.input}[/red]",
                title="Error",
                border_style="red",
            )
        )
        sys.exit(1)

    # Create backend
    backend = create_backend(args)

    if not backend.is_configured:
        if args.backend == "tencent":
            hint = "Please set TENCENT_SECRET_ID and TENCENT_SECRET_KEY"
        else:
            hint = "Please set the required environment variable and configure ~/.fyfile/config.yaml"
        console.print(
            Panel(
                f"[red]Translation backend is not configured.[/red]\n\n{hint}",
                title="Error",
                border_style="red",
            )
        )
        sys.exit(1)

    # Read input
    try:
        with open(input_path, "r", encoding="utf-8") as f:
            text = f.read()
    except UnicodeDecodeError:
        console.print(
            Panel(
                f"[red]Failed to read file as UTF-8: {args.input}[/red]\n\n"
                "Please ensure the file is UTF-8 encoded.",
                title="Error",
                border_style="red",
            )
        )
        sys.exit(1)

    input_size = len(text)
    if input_size == 0:
        console.print(
            Panel(
                "[yellow]Input file is empty. Writing empty output.[/yellow]",
                title="Warning",
                border_style="yellow",
            )
        )
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("", encoding="utf-8")
        return

    # Translate with spinner
    backend_label = args.backend.upper()
    if args.backend == "openai":
        model_display = args.model or "glm-4-flash"
        backend_label = f"OpenAI ({model_display})"

    start_time = time.time()
    with Status(
        f"[cyan]Translating with {backend_label}...",
        console=console,
        spinner="dots",
    ) as status:
        try:
            result = backend.translate(
                text,
                source_lang=args.source_lang,
                target_lang=args.target_lang,
            )
        except Exception as e:
            status.stop()
            console.print(
                Panel(
                    f"[red]Translation failed: {e}[/red]",
                    title="Error",
                    border_style="red",
                )
            )
            sys.exit(2)

    elapsed = time.time() - start_time

    # Write output
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_size = len(result["translated_text"])
    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(result["translated_text"])
    except OSError as e:
        console.print(
            Panel(
                f"[red]Failed to write output file: {e}[/red]",
                title="Error",
                border_style="red",
            )
        )
        sys.exit(1)

    # Success panel
    token_info = ""
    if "usage" in result:
        u = result["usage"]
        token_info = (
            f"  Tokens:     {u['total_tokens']:,} "
            f"(in: {u['prompt_tokens']:,}, out: {u['completion_tokens']:,})\n"
        )
    console.print(
        Panel(
            f"[green]✓ Translation complete[/green]\n\n"
            f"  Backend:    {backend_label}\n"
            f"  Input:      {args.input} ({input_size:,} chars)\n"
            f"  Output:     {args.output} ({output_size:,} chars)\n"
            f"{token_info}"
            f"  Duration:   {elapsed:.2f}s",
            title="Success",
            border_style="green",
        )
    )


if __name__ == "__main__":
    main()
