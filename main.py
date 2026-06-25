"""fyfile — Translate text files from English to Chinese.

Usage:
    fyfile input.txt
    fyfile input.txt -b tencent
    fyfile input.txt -o output.txt
    fyfile input.txt -o output.txt -b tencent
    fyfile input.txt -o output.txt -b openai --model deepseek-v4-flash
    fyfile config init
"""

import logging
import sys
import time
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.status import Status

from translation import (
    TencentService,
    OpenAIService,
    load_config,
    init_config,
    get_config_path,
    DEFAULT_MODEL_NAME,
)
from translation.backend import TranslationBackend

logger = logging.getLogger(__name__)
console = Console()

app = typer.Typer(
    help="Translate text files from English to Chinese.",
    no_args_is_help=True,
)
config_app = typer.Typer(help="Manage fyfile configuration.")
app.add_typer(config_app, name="config")


def resolve_openai_provider(model_name: str, config: dict) -> str:
    """Find the provider key (deepseek, etc.) matching the given model name.

    Args:
        model_name: The model name from --model argument.
        config: The full configuration dict.

    Returns:
        Provider key string (e.g. "deepseek").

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


def create_backend(backend: str, model: str | None = None) -> TranslationBackend:
    """Create a translation backend instance based on CLI arguments."""
    if backend == "tencent":
        if model is not None:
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

    model_name = model
    if not model_name:
        # Derive default model from config so existing user configs work
        openai_config = config.get("openai", {})
        if isinstance(openai_config, dict):
            for provider_conf in openai_config.values():
                if isinstance(provider_conf, dict) and provider_conf.get("model"):
                    model_name = provider_conf["model"]
                    break
        model_name = model_name or DEFAULT_MODEL_NAME
    provider = resolve_openai_provider(model_name, config)
    service = OpenAIService(provider, config=config)

    # Override model from CLI if explicitly provided
    if model:
        service.set_model(model)

    return service


@config_app.command(name="init")
def config_init() -> None:
    """Initialize ~/.fyfile/config.yaml with default template."""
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


@app.command()
def web(
    port: Annotated[
        int,
        typer.Option(
            "-p",
            "--port",
            help="Web server port (default: 7860).",
        ),
    ] = 7860,
    share: Annotated[
        bool,
        typer.Option(
            "--share",
            help="Generate a public temporary link.",
        ),
    ] = False,
) -> None:
    """Launch the web translation UI in the default browser."""
    try:
        from translation.web import create_ui
    except ImportError:
        console.print(
            Panel(
                "[red]gradio is not installed.[/red]\n\n"
                "Install it with: pip install fyfile[web]",
                title="Error",
                border_style="red",
            )
        )
        sys.exit(1)

    demo = create_ui()
    demo.launch(
        server_port=port,
        share=share,
        inbrowser=True,
    )


@app.command()
def translate(
    infile: Annotated[
        Path,
        typer.Argument(
            help="Path to the input text file.",
        ),
    ],
    output: Annotated[
        Path | None,
        typer.Option(
            "-o",
            "--output",
            help="Output file path (default: current directory, same name as input; _zh suffix added if same as input).",
        ),
    ] = None,
    backend: Annotated[
        str,
        typer.Option(
            "-b",
            "--backend",
            help="Translation backend: tencent or openai (default: openai).",
        ),
    ] = "openai",
    model: Annotated[
        str | None,
        typer.Option(
            "-m",
            "--model",
            help=f"Model name for openai backend (default: auto-detected from config, fallback: {DEFAULT_MODEL_NAME}).",
        ),
    ] = None,
    source_lang: Annotated[
        str,
        typer.Option(
            "--source-lang",
            help="Source language code (default: auto).",
        ),
    ] = "auto",
    target_lang: Annotated[
        str,
        typer.Option(
            "--target-lang",
            help="Target language code (default: zh).",
        ),
    ] = "zh",
):
    """Translate text files from English to Chinese."""
    # Validate backend
    if backend not in ("tencent", "openai"):
        raise typer.BadParameter(
            "Must be 'tencent' or 'openai'.", param_hint="--backend"
        )

    # Create backend
    be = create_backend(backend, model)

    if not be.is_configured:
        if backend == "tencent":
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

    # Validate input file (manual check to preserve exit code 1)
    if not infile.exists():
        console.print(
            Panel(
                f"[red]Input file not found: {infile}[/red]",
                title="Error",
                border_style="red",
            )
        )
        sys.exit(1)
    if not infile.is_file():
        console.print(
            Panel(
                f"[red]Not a regular file: {infile}[/red]",
                title="Error",
                border_style="red",
            )
        )
        sys.exit(1)

    # Resolve default output path
    if output is None:
        output = Path.cwd() / infile.name
        if output.resolve() == infile.resolve():
            output = Path.cwd() / f"{infile.stem}_zh{infile.suffix}"

    # Read input
    try:
        text = infile.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        console.print(
            Panel(
                f"[red]Failed to read file as UTF-8: {infile}[/red]\n\n"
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
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("", encoding="utf-8")
        return

    # Translate with spinner
    backend_label = backend.upper()
    if backend == "openai":
        backend_label = f"OpenAI ({be.model})"

    start_time = time.time()
    with Status(
        f"[cyan]Translating with {backend_label}...",
        console=console,
        spinner="dots",
    ) as status:
        try:
            result = be.translate(
                text,
                source_lang=source_lang,
                target_lang=target_lang,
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
    output.parent.mkdir(parents=True, exist_ok=True)
    output_size = len(result["translated_text"])
    try:
        output.write_text(result["translated_text"], encoding="utf-8")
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
            f"  Input:      {infile} ({input_size:,} chars)\n"
            f"  Output:     {output} ({output_size:,} chars)\n"
            f"{token_info}"
            f"  Duration:   {elapsed:.2f}s",
            title="Success",
            border_style="green",
        )
    )


def main() -> None:
    """Entry point for the fyfile CLI."""
    # Route to config subcommand or default to translate
    if len(sys.argv) > 1 and sys.argv[1] in (
        "config",
        "web",
        "translate",
        "-h",
        "--help",
    ):
        app()
    else:
        # Default: prepend "translate" for backward-compatible CLI
        sys.argv.insert(1, "translate")
        app()


if __name__ == "__main__":
    main()
