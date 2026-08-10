"""CliRunner tests for the drm logout command."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from drm.cli import app
from drm.core.errors import LogoutError
from drm.core.paths import TokenDeleteResult

runner = CliRunner()


def test_logout_success_message_and_exit_code():
    """Mocked DELETED result prints confirmation and exits 0."""
    with patch(
        "drm.commands.logout.delete_token", return_value=TokenDeleteResult.DELETED
    ):
        result = runner.invoke(app, ["logout"])

    assert result.exit_code == 0
    assert "Logged out" in result.output


def test_logout_no_session_message_and_exit_code():
    """Mocked NOT_FOUND result prints no-session message and exits 0."""
    with patch(
        "drm.commands.logout.delete_token", return_value=TokenDeleteResult.NOT_FOUND
    ):
        result = runner.invoke(app, ["logout"])

    assert result.exit_code == 0
    assert "No active session" in result.output


def test_logout_filesystem_error_exit_code():
    """LogoutError raised by core results in non-zero exit."""
    with patch(
        "drm.commands.logout.delete_token",
        side_effect=LogoutError(Path("/fake/token.json"), "Permission denied"),
    ):
        result = runner.invoke(app, ["logout"])

    assert result.exit_code == 1


def test_logout_appears_in_help():
    """The top-level --help lists the logout command."""
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "logout" in result.output


def test_logout_help_shows_description():
    """logout --help describes removing/clearing the token."""
    result = runner.invoke(app, ["logout", "--help"])

    assert result.exit_code == 0
    output_lower = result.output.lower()
    assert "token" in output_lower
    assert "remove" in output_lower or "clear" in output_lower


def test_logout_no_required_args():
    """Invoking logout with no arguments succeeds (no required params)."""
    with patch(
        "drm.commands.logout.delete_token", return_value=TokenDeleteResult.DELETED
    ):
        result = runner.invoke(app, ["logout"])

    assert result.exit_code == 0


def test_logout_unrecognized_arg_fails():
    """Passing an unrecognized flag results in non-zero exit."""
    result = runner.invoke(app, ["logout", "--bogus"])

    assert result.exit_code != 0
