"""Command-line interface. Every user-facing feature is exposed as a sub-command here."""

import typer

from kastell import __version__
from kastell.config import load_settings, mask_secret

app = typer.Typer(
    help="KASTELL: which services and companies your devices talk to.",
    no_args_is_help=True,
)


@app.command()
def version() -> None:
    """Print the installed KASTELL version."""
    typer.echo(f"kastell {__version__}")


@app.command()
def config() -> None:
    """Show the active settings (secrets are masked)."""
    s = load_settings()
    typer.echo(f"LLM endpoint : {s.llm_base_url}")
    typer.echo(f"LLM model    : {s.llm_model}")
    typer.echo(f"LLM enabled  : {s.llm_enabled}")
    typer.echo(f"LLM API key  : {mask_secret(s.llm_api_key)}")
    typer.echo(f"HMAC key     : {mask_secret(s.hmac_key)}")
    typer.echo(f"Upstream DNS : {s.upstream_dns}")
    typer.echo(f"Data dir     : {s.data_dir}")
    typer.echo(f"Retention    : {s.retention_days} days")


if __name__ == "__main__":
    app()
