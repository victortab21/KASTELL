"""Command-line interface. Every user-facing feature is exposed as a sub-command here."""

import typer

from kastell import __version__

app = typer.Typer(
    help="KASTELL: which services and companies your devices talk to.",
    no_args_is_help=True,
)


@app.command()
def version() -> None:
    """Print the installed KASTELL version."""
    typer.echo(f"kastell {__version__}")


if __name__ == "__main__":
    app()
