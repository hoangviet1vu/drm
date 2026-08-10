# Implementation Plan: logout-command

## Overview

Implement the `drm logout` CLI command that removes the persisted token file. The implementation follows the established architecture: core logic in `core/paths.py` (where token lifecycle functions already live), a thin command module in `commands/logout.py`, and registration in `cli.py`. A `LogoutError` subclass is added to the error hierarchy for filesystem failures.

## Tasks

- [x] 1. Add LogoutError and TokenDeleteResult to core modules
  - [x] 1.1 Add `LogoutError` to `src/drm/core/errors.py`
    - Add a `LogoutError(DrmError)` class with `path: Path` and `reason: str` attributes
    - Constructor message format: `"Could not remove token file {path}: {reason}"`
    - The message must never include token contents
    - _Requirements: 1.4, 3.3_

  - [x] 1.2 Add `TokenDeleteResult` enum and `delete_token()` function to `src/drm/core/paths.py`
    - Add `TokenDeleteResult` enum with values `DELETED` and `NOT_FOUND`
    - Implement `delete_token() -> TokenDeleteResult` that:
      - Resolves the token path via `get_token_path()`
      - Checks existence with `Path.exists()`; returns `NOT_FOUND` if absent
      - Calls `Path.unlink()` without reading the file
      - Returns `DELETED` on success
      - Catches `OSError` and raises `LogoutError` with the path and OS error description
    - Import `LogoutError` from `core.errors`
    - _Requirements: 1.1, 1.2, 1.4, 2.1, 2.2, 2.3, 3.2, 3.4_

- [x] 2. Implement the logout command module and register it
  - [x] 2.1 Create `src/drm/commands/logout.py`
    - Define `def logout() -> None` with docstring "Remove the stored authentication token."
    - Call `delete_token()` from `core.paths`
    - If result is `DELETED`: `typer.echo("Logged out — token removed.")`
    - If result is `NOT_FOUND`: `typer.echo("No active session.")`
    - No arguments, no options
    - _Requirements: 1.1, 1.2, 1.3, 3.1, 4.3_

  - [x] 2.2 Register the logout command in `src/drm/cli.py`
    - Add `from drm.commands import logout` to existing import line
    - Add `app.command()(logout.logout)` alongside login and measure registrations
    - _Requirements: 4.1_

- [x] 3. Checkpoint - Ensure core implementation works
  - Ensure all tests pass, ask the user if questions arise.

- [x] 4. Write unit tests for the core delete_token logic
  - [x] 4.1 Create `tests/core/test_paths_logout.py` with unit tests
    - `test_delete_token_success` — save a token via `save_token()`, call `delete_token()`, assert returns `DELETED` and file no longer exists
    - `test_delete_token_when_no_file_exists` — call `delete_token()` with no token file, assert returns `NOT_FOUND`
    - `test_delete_token_raises_on_permission_error` — monkeypatch `Path.unlink` to raise `PermissionError`, assert `LogoutError` raised with path and reason
    - `test_delete_token_does_not_read_file` — monkeypatch `Path.read_text`, `Path.read_bytes`, `Path.open`, call `delete_token()`, assert none were called
    - `test_delete_token_preserves_parent_directory` — save a token, delete it, assert parent dir still exists
    - `test_delete_token_no_network_calls` — monkeypatch `httpx.Client`, call `delete_token()`, assert no HTTP calls made
    - Use `tmp_path` and `monkeypatch` for all tests; never touch real user dirs
    - _Requirements: 1.1, 1.2, 1.4, 2.2, 2.3, 3.2, 3.4_

  - [x] 4.2 Write property test: save-then-delete round trip
    - **Property 1: Save-then-delete round trip**
    - Use Hypothesis to generate random `TokenData` (arbitrary non-empty token, non-empty server URL, optional ISO 8601 expiry)
    - Save via `save_token()`, call `delete_token()`, assert file no longer exists
    - `@settings(max_examples=100)`
    - `# Feature: logout-command, Property 1: Save-then-delete round trip`
    - **Validates: Requirements 1.1**

  - [x] 4.3 Write property test: parent directory preservation
    - **Property 2: Parent directory preservation**
    - Use Hypothesis to generate random `TokenData`, save, delete, assert parent dir exists
    - `@settings(max_examples=100)`
    - `# Feature: logout-command, Property 2: Parent directory preservation`
    - **Validates: Requirements 2.2, 2.3**

  - [x] 4.4 Write property test: token secrecy in all outputs
    - **Property 3: Token secrecy in all outputs**
    - Use Hypothesis to generate random token strings, invoke logout via CliRunner, capture stdout/stderr, assert token string not present in any output
    - `@settings(max_examples=100)`
    - `# Feature: logout-command, Property 3: Token secrecy in all outputs`
    - **Validates: Requirements 3.1, 3.3**

  - [x] 4.5 Write property test: path consistency with get_token_path
    - **Property 4: Path consistency with get_token_path**
    - Use Hypothesis to generate random env var dicts (varying `XDG_RUNTIME_DIR`, `XDG_STATE_HOME`, `TMPDIR`, `LOCALAPPDATA`), monkeypatch them, verify path used by `delete_token()` equals `get_token_path()`
    - `@settings(max_examples=100)`
    - `# Feature: logout-command, Property 4: Path consistency with get_token_path`
    - **Validates: Requirements 2.1**

- [x] 5. Write CLI-level tests for the logout command
  - [x] 5.1 Create `tests/commands/test_logout.py` with CliRunner tests
    - `test_logout_success_message_and_exit_code` — mock `delete_token` to return `DELETED`, assert exit 0 and "Logged out" in output
    - `test_logout_no_session_message_and_exit_code` — mock `delete_token` to return `NOT_FOUND`, assert exit 0 and "No active session" in output
    - `test_logout_filesystem_error_exit_code` — mock `delete_token` to raise `LogoutError`, assert exit 1
    - `test_logout_appears_in_help` — invoke `--help`, assert "logout" in output
    - `test_logout_help_shows_description` — invoke `logout --help`, assert description mentions removing/clearing token
    - `test_logout_no_required_args` — invoke `logout` with no args (mocked core), assert exit 0
    - `test_logout_unrecognized_arg_fails` — invoke `logout --bogus`, assert non-zero exit
    - Use `typer.testing.CliRunner`, keep tests thin (exit codes + output shape)
    - _Requirements: 1.2, 1.3, 1.4, 4.1, 4.2, 4.3, 4.4_

- [x] 6. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 7. Update README with logout documentation
  - [x] 7.1 Add `drm logout` subsection and command summary table to `README.md`
    - Add a `drm logout` subsection under the Commands heading, placed immediately after `drm login`
    - Include: synopsis (`drm logout`), statement that no arguments/options are accepted, description of success and no-session output messages
    - State that `drm logout` is the recommended way to clear a token on Windows
    - Document that invoking when no active session exists prints a message and exits successfully
    - Add/update command summary table listing `login`, `logout`, and `measure` with one-line purpose each
    - _Requirements: 5.1, 5.2, 5.3, 5.4_

- [x] 8. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties from the design document
- Unit tests validate specific examples and edge cases
- The implementation language is Python (as used throughout the existing codebase and design document)
- All tests use `tmp_path` and `monkeypatch` — never touch real user directories
- `core/` modules must not import `typer`

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["2.1", "2.2"] },
    { "id": 3, "tasks": ["4.1", "5.1"] },
    { "id": 4, "tasks": ["4.2", "4.3", "4.4", "4.5"] },
    { "id": 5, "tasks": ["7.1"] }
  ]
}
```
