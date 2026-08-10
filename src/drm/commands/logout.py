"""The drm logout command — remove the stored authentication token."""

from __future__ import annotations

import typer

from drm.core.paths import TokenDeleteResult, delete_token


def logout() -> None:
    """Remove the stored authentication token."""
    result = delete_token()
    if result is TokenDeleteResult.DELETED:
        typer.echo("Logged out \u2014 token removed.")
    else:
        typer.echo("No active session.")
