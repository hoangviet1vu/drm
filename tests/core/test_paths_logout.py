"""Tests for core/paths.py — delete_token() logic."""

from __future__ import annotations

import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from typer.testing import CliRunner

from drm.cli import app
from drm.core.errors import LogoutError
from drm.core.paths import (
    TokenData,
    TokenDeleteResult,
    delete_token,
    save_token,
)


class TestDeleteToken:
    """Unit tests for delete_token() behaviour."""

    def test_delete_token_success(self, monkeypatch, tmp_path):
        """Save a token, delete it, assert DELETED and file gone."""
        token_path = tmp_path / "drm" / "token.json"
        monkeypatch.setattr("drm.core.paths.get_token_path", lambda: token_path)

        data = TokenData(
            token="eyJ-test-token",
            server="https://airflow.example.com",
            expires_at="2026-07-24T10:00:00+00:00",
        )
        save_token(data)
        assert token_path.exists()

        result = delete_token()

        assert result is TokenDeleteResult.DELETED
        assert not token_path.exists()

    def test_delete_token_when_no_file_exists(self, monkeypatch, tmp_path):
        """Call delete_token with no token file, assert NOT_FOUND."""
        token_path = tmp_path / "drm" / "token.json"
        monkeypatch.setattr("drm.core.paths.get_token_path", lambda: token_path)

        result = delete_token()

        assert result is TokenDeleteResult.NOT_FOUND

    def test_delete_token_raises_on_permission_error(self, monkeypatch, tmp_path):
        """Monkeypatch Path.unlink to raise PermissionError, assert LogoutError."""
        token_path = tmp_path / "drm" / "token.json"
        monkeypatch.setattr("drm.core.paths.get_token_path", lambda: token_path)

        # Create the file so exists() returns True
        data = TokenData(token="tok", server="https://a.com", expires_at=None)
        save_token(data)

        monkeypatch.setattr(
            Path,
            "unlink",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                PermissionError("Access is denied")
            ),
        )

        with pytest.raises(LogoutError) as exc_info:
            delete_token()

        assert exc_info.value.path == token_path
        assert "Access is denied" in exc_info.value.reason

    def test_delete_token_does_not_read_file(self, monkeypatch, tmp_path):
        """Monkeypatch read methods, call delete_token, assert none were called."""
        token_path = tmp_path / "drm" / "token.json"
        monkeypatch.setattr("drm.core.paths.get_token_path", lambda: token_path)

        data = TokenData(token="secret-tok", server="https://a.com", expires_at=None)
        save_token(data)

        read_text_mock = MagicMock(side_effect=AssertionError("read_text called"))
        read_bytes_mock = MagicMock(side_effect=AssertionError("read_bytes called"))
        open_mock = MagicMock(side_effect=AssertionError("open called"))

        monkeypatch.setattr(Path, "read_text", read_text_mock)
        monkeypatch.setattr(Path, "read_bytes", read_bytes_mock)
        monkeypatch.setattr(Path, "open", open_mock)

        result = delete_token()

        assert result is TokenDeleteResult.DELETED
        read_text_mock.assert_not_called()
        read_bytes_mock.assert_not_called()
        open_mock.assert_not_called()

    def test_delete_token_preserves_parent_directory(self, monkeypatch, tmp_path):
        """Save a token, delete it, assert parent dir still exists."""
        token_path = tmp_path / "drm" / "token.json"
        monkeypatch.setattr("drm.core.paths.get_token_path", lambda: token_path)

        data = TokenData(
            token="tok-parent-test",
            server="https://airflow.example.com",
            expires_at="2026-01-01T00:00:00Z",
        )
        save_token(data)

        parent = token_path.parent
        assert parent.exists()

        delete_token()

        assert not token_path.exists()
        assert parent.exists()

    def test_delete_token_no_network_calls(self, monkeypatch, tmp_path):
        """Monkeypatch httpx.Client, call delete_token, assert no HTTP calls."""
        token_path = tmp_path / "drm" / "token.json"
        monkeypatch.setattr("drm.core.paths.get_token_path", lambda: token_path)

        data = TokenData(
            token="tok-network-test", server="https://a.com", expires_at=None
        )
        save_token(data)

        client_mock = MagicMock(side_effect=AssertionError("httpx.Client instantiated"))
        monkeypatch.setattr("httpx.Client", client_mock)

        result = delete_token()

        assert result is TokenDeleteResult.DELETED
        client_mock.assert_not_called()


# Feature: logout-command, Property 1: Save-then-delete round trip
@settings(
    max_examples=100,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(
    token=st.text(min_size=1, max_size=200),
    server=st.text(min_size=1, max_size=200),
    expires_at=st.none() | st.text(min_size=1, max_size=50),
)
def test_save_then_delete_removes_file(
    token, server, expires_at, monkeypatch, tmp_path
):
    """Validates: Requirements 1.1"""
    token_path = tmp_path / "drm" / "token.json"
    monkeypatch.setattr("drm.core.paths.get_token_path", lambda: token_path)

    data = TokenData(token=token, server=server, expires_at=expires_at)
    save_token(data)
    assert token_path.exists()

    delete_token()
    assert not token_path.exists()


# ---------------------------------------------------------------------------
# Feature: logout-command, Property 3: Token secrecy in all outputs
# ---------------------------------------------------------------------------

_runner = CliRunner()


@settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    token=st.text(
        alphabet=st.characters(blacklist_categories=["Cs"]),
        min_size=4,
        max_size=100,
    ),
)
def test_token_never_in_output(token, tmp_path, monkeypatch):
    """Token string must never appear in stdout or stderr, success or failure.

    Validates: Requirements 3.1, 3.3
    """
    # Use a unique subdirectory per hypothesis example to avoid cross-contamination
    unique_dir = Path(tempfile.mkdtemp(dir=tmp_path))
    token_path = unique_dir / "drm" / "token.json"
    monkeypatch.setattr("drm.core.paths.get_token_path", lambda: token_path)

    # Save a token so logout will find and delete it
    data = TokenData(token=token, server="https://airflow.example.com", expires_at=None)
    save_token(data)

    # --- Success path ---
    result = _runner.invoke(app, ["logout"])
    all_output = result.output + (result.stderr or "")
    assert token not in all_output

    # --- Failure path: PermissionError during unlink ---
    # Re-save because the first logout deleted the file
    save_token(data)
    monkeypatch.setattr(
        "pathlib.Path.unlink",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            PermissionError("Access is denied")
        ),
    )

    result = _runner.invoke(app, ["logout"])
    all_output_err = result.output + (result.stderr or "")
    assert token not in all_output_err


# Feature: logout-command, Property 2: Parent directory preservation
@settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    token=st.text(min_size=1, max_size=200),
    server=st.text(min_size=1, max_size=200),
    expires_at=st.none() | st.text(min_size=1, max_size=50),
)
def test_delete_preserves_parent_directory(
    token, server, expires_at, monkeypatch, tmp_path
):
    """After deletion the parent directory must still exist.

    Validates: Requirements 2.2, 2.3
    """
    token_path = tmp_path / "drm" / "token.json"
    monkeypatch.setattr("drm.core.paths.get_token_path", lambda: token_path)

    data = TokenData(token=token, server=server, expires_at=expires_at)
    save_token(data)

    parent = token_path.parent
    assert parent.exists()

    result = delete_token()

    assert result is TokenDeleteResult.DELETED
    assert not token_path.exists()
    assert parent.exists()


# Windows reserved device names that cannot be used as directory names
_WINDOWS_RESERVED = frozenset(
    [
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "COM1",
        "COM2",
        "COM3",
        "COM4",
        "COM5",
        "COM6",
        "COM7",
        "COM8",
        "COM9",
        "LPT1",
        "LPT2",
        "LPT3",
        "LPT4",
        "LPT5",
        "LPT6",
        "LPT7",
        "LPT8",
        "LPT9",
    ]
)


# Feature: logout-command, Property 4: Path consistency with get_token_path
# Validates: Requirements 2.1
@settings(max_examples=100, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    subdir=st.text(
        alphabet=st.characters(
            whitelist_categories=("L", "N"),
            whitelist_characters="_-",
        ),
        min_size=1,
        max_size=20,
    ).filter(lambda s: s.upper() not in _WINDOWS_RESERVED),
)
def test_delete_uses_get_token_path(subdir, tmp_path):
    """delete_token() always operates on the path returned by get_token_path().

    Generate random subdirectory names, monkeypatch get_token_path to return
    a path under tmp_path with that subdir, create a token file there, call
    delete_token(), and verify the file at that exact path is removed.
    """
    token_path = tmp_path / subdir / "drm" / "token.json"
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text('{"token":"x","server":"https://a.com","expires_at":null}')

    with patch("drm.core.paths.get_token_path", return_value=token_path):
        result = delete_token()

    assert result is TokenDeleteResult.DELETED
    assert not token_path.exists()
