"""Start the CLI without loading the SDK and command tree for a version check."""

from __future__ import annotations

import os
import sys

from . import __version__

VERSION_TEXT = f"ibee-cli {__version__}"


def run() -> None:
    # Typer checks _<program>_COMPLETE before parsing, even with --version.
    # The program name varies for python -m and renamed executables.
    if sys.argv[1:] == ["--version"] and not any(key.endswith("_COMPLETE") for key in os.environ):
        import click

        # Keep Click's terminal and broken-pipe handling for the single line.
        click.Command("ibee", callback=lambda: click.echo(VERSION_TEXT)).main(args=[])
        return

    from .main import app

    app()
