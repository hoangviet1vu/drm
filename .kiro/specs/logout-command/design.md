# Design Document — logout-command

## Overview

The `drm logout` command provides an explicit way for users to clear their persisted authentication token. It deletes the `token.json` file from the platform-specific location resolved by `core/paths.py`, without reading the file contents or making any network requests.

This feature is especially important on Windows, where the token file persists in `%LOCALAPPDATA%\drm\token.json` until expiry—there is no OS-level cleanup at session end like Linux's tmpfs-backed `$XDG_RUNTIME_DIR`. The command gives all users a single, discoverable action to end their session.

### Design Decisions

1. **Delete without reading**: The token file is removed via `Path.unlink()` without opening or parsing it. This avoids loading credentials into memory unnecessarily and satisfies the security requirement (3.4).

2. **Core logic in `core/auth.py` equivalent**: Following the architecture rule that `commands/` modules delegate to `core/`, the actual deletion logic lives in a new `delete_token()` function in `core/paths.py` (where `save_token` and `load_token` already live). The command module simply calls it and formats the output.

3. **No network access**: Logout is a purely local filesystem operation. No HTTP calls, no token revocation against Airflow. Airflow JWTs are stateless—server-side revocation is not supported.

4. **Graceful when no file exists**: If there is no active session, the command prints a clear message and exits 0. This is not an error condition—the user's intent (no active session) is already satisfied.

## Architecture

```mermaid
graph LR
    A[drm logout] --> B[commands/logout.py]
    B --> C[core/paths.py::delete_token]
    C --> D{token.json exists?}
    D -- Yes --> E[Path.unlink]
    D -- No --> F[Return TokenNotFound]
    E --> G[Return success]
    B --> H[typer.echo confirmation or no-session message]
```

The flow follows the established pattern:

1. **CLI layer** (`commands/logout.py`) — Typer command function, no arguments, delegates to core.
2. **Core layer** (`core/paths.py::delete_token`) — resolves the path via `get_token_path()`, attempts deletion, returns a result enum/bool, raises `DrmError` subclass on filesystem failure.
3. **Error handling** — `cli.py`'s existing `DrmError` catch handles filesystem errors with a non-zero exit code.

### Module Placement

| New file | Purpose |
|---|---|
| `src/drm/commands/logout.py` | Typer command: calls `delete_token()`, prints output |
| `tests/commands/test_logout.py` | CliRunner tests for exit codes and output messages |
| `tests/core/test_paths_logout.py` | Unit tests for `delete_token()` logic |

The `delete_token()` function is added to the existing `core/paths.py` module rather than a new file, because it operates on the same token path and shares `get_token_path()`. This keeps token lifecycle (save/load/delete) co-located.

## Components and Interfaces

### `core/paths.py` — new function

```python
class TokenDeleteResult(Enum):
    """Outcome of a token deletion attempt."""
    DELETED = "deleted"
    NOT_FOUND = "not_found"


def delete_token() -> TokenDeleteResult:
    """Delete the persisted token file without reading its contents.

    Returns TokenDeleteResult.DELETED on success, TokenDeleteResult.NOT_FOUND
    if no token file exists. Raises LogoutError on filesystem failure.
    """
```

**Contract:**
- Resolves path via `get_token_path()` (same as `save_token` / `load_token`).
- Calls `Path.unlink()` — does NOT open or read the file.
- Returns an enum indicating what happened.
- Raises `LogoutError(DrmError)` if `unlink()` raises `OSError` (permission denied, etc.), including the file path and OS error description but never the file contents.

### `core/errors.py` — new error class

```python
class LogoutError(DrmError):
    """Token file could not be deleted due to a filesystem error."""

    def __init__(self, path: Path, reason: str) -> None:
        self.path = path
        self.reason = reason
        super().__init__(f"Could not remove token file {path}: {reason}")
```

### `commands/logout.py`

```python
def logout() -> None:
    """Remove the stored authentication token."""
    result = delete_token()
    if result is TokenDeleteResult.DELETED:
        typer.echo("Logged out — token removed.")
    else:
        typer.echo("No active session.")
```

No arguments, no options. Registered as `app.command()(logout.logout)` in `cli.py`.

### `cli.py` — registration

One line added alongside the existing login/measure registrations:

```python
from drm.commands import login, logout, measure

app.command()(login.login)
app.command()(logout.logout)
app.command()(measure.measure)
```

## Data Models

No new data models are introduced. The feature operates on the existing `token.json` file structure and uses a simple enum (`TokenDeleteResult`) for the return value.

### Existing models referenced

- `TokenData` (dataclass in `core/paths.py`) — not read during logout, but defines the file being deleted.
- `DrmError` hierarchy — extended with `LogoutError`.

### New types

| Type | Location | Purpose |
|---|---|---|
| `TokenDeleteResult` | `core/paths.py` | Enum: `DELETED` or `NOT_FOUND` |
| `LogoutError` | `core/errors.py` | Exception: filesystem error during deletion |


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Save-then-delete round trip

*For any* valid `TokenData` (arbitrary non-empty token string, non-empty server URL, optional ISO 8601 expiry), saving the token via `save_token()` and then calling `delete_token()` SHALL result in the token file no longer existing on disk.

**Validates: Requirements 1.1**

### Property 2: Parent directory preservation

*For any* token file that exists on disk, calling `delete_token()` SHALL remove the `token.json` file while the parent directory continues to exist.

**Validates: Requirements 2.2, 2.3**

### Property 3: Token secrecy in all outputs

*For any* token string stored in the token file, no output produced by the logout operation (stdout, stderr, or exception messages) SHALL contain the token string, regardless of whether deletion succeeds or fails.

**Validates: Requirements 3.1, 3.3**

### Property 4: Path consistency with get_token_path

*For any* platform environment variable configuration (varying `XDG_RUNTIME_DIR`, `XDG_STATE_HOME`, `TMPDIR`, `LOCALAPPDATA`), the path used by `delete_token()` SHALL equal the path returned by `get_token_path()`.

**Validates: Requirements 2.1**

## Error Handling

| Scenario | Behaviour | Exit code |
|---|---|---|
| Token file exists and is deleted | Print "Logged out — token removed." | 0 |
| Token file does not exist | Print "No active session." | 0 |
| `Path.unlink()` raises `PermissionError` | Raise `LogoutError` with path + OS description | 1 |
| `Path.unlink()` raises other `OSError` | Raise `LogoutError` with path + OS description | 1 |
| `get_token_path()` returns a path in a non-existent directory | Same as "does not exist" — `Path.exists()` returns `False` | 0 |

### Error message format

```
Could not remove token file /home/user/.local/state/drm/token.json: [Errno 13] Permission denied
```

The message always includes:
1. The resolved file path (so the user can investigate).
2. The OS error string (so the user knows why).

The message **never** includes:
- The token value.
- The file contents.
- Stack traces (unless an unexpected non-`DrmError` escapes, which is a bug).

### Error class hierarchy

```
DrmError
└── LogoutError   # filesystem error during token deletion
```

`LogoutError` is caught by the existing `cli.py` handler, which prints it in red to stderr and exits 1.

## Testing Strategy

### Property-based tests (Hypothesis)

This feature is well-suited for property-based testing because:
- The core logic (`delete_token`) is a pure filesystem operation with clear pre/post conditions.
- Input varies meaningfully: token strings, server URLs, expiry values, and environment variable configurations form a large input space.
- Properties are universal: they should hold for ALL valid token data, not just a few examples.

**Library:** [Hypothesis](https://hypothesis.readthedocs.io/) (already available in the project via `.hypothesis/` directory).

**Configuration:**
- Minimum 100 iterations per property test (`@settings(max_examples=100)`).
- Each property test references its design property via comment tag.
- Tag format: `# Feature: logout-command, Property {N}: {title}`

**Property tests (in `tests/core/test_paths_logout.py`):**

| Test | Property | Strategy |
|---|---|---|
| `test_save_then_delete_removes_file` | Property 1 | Generate random `TokenData`, save to `tmp_path`, delete, assert not exists |
| `test_delete_preserves_parent_directory` | Property 2 | Generate random `TokenData`, save, delete, assert parent dir exists |
| `test_token_never_in_output` | Property 3 | Generate random token strings, capture stdout/stderr during logout, assert token not in output |
| `test_delete_uses_get_token_path` | Property 4 | Generate random env var dicts, monkeypatch, verify path consistency |

### Unit tests (example-based)

**In `tests/core/test_paths_logout.py`:**

| Test | Covers |
|---|---|
| `test_delete_token_when_no_file_exists` | Req 1.2 — returns `NOT_FOUND` |
| `test_delete_token_raises_on_permission_error` | Req 1.4 — `LogoutError` with path and reason |
| `test_delete_token_does_not_read_file` | Req 3.4 — mock read methods, verify not called |
| `test_delete_token_no_network_calls` | Req 3.2 — mock httpx, verify no calls |
| `test_delete_token_env_fallback` | Req 2.4 — unset env vars, verify no error |

**In `tests/commands/test_logout.py` (CliRunner, thin):**

| Test | Covers |
|---|---|
| `test_logout_success_message_and_exit_code` | Req 1.3 — output and exit 0 |
| `test_logout_no_session_message_and_exit_code` | Req 1.2 — output and exit 0 |
| `test_logout_filesystem_error_exit_code` | Req 1.4 — exit 1 |
| `test_logout_appears_in_help` | Req 4.1 — "logout" in `--help` output |
| `test_logout_help_shows_description` | Req 4.2 — help text content |
| `test_logout_no_required_args` | Req 4.3 — succeeds with no args |
| `test_logout_unrecognized_arg_fails` | Req 4.4 — non-zero exit on `--bogus` |

### Test file placement

Following the mirroring rule:
- `tests/core/test_paths_logout.py` — tests `delete_token()` logic (both property and unit)
- `tests/commands/test_logout.py` — CliRunner tests for the command module

### What is NOT tested automatically

- README content (Requirements 5.x) — verified by manual review during PR.
