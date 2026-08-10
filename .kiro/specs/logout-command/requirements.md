# Requirements Document

## Introduction

Add a `drm logout` command that removes the persisted token file, giving users an explicit way to clear their authentication session. This is especially important on Windows, where the token file persists until expiry with no OS-level cleanup at logout. The feature also includes updating the README.md with usage guidance for the new command.

## Glossary

- **CLI**: The `drm` command-line interface built with Typer.
- **Token_File**: The `token.json` file stored in the per-platform location resolved by `core/paths.py`.
- **Logout_Command**: The `drm logout` subcommand that deletes the Token_File.
- **README**: The project's `README.md` file providing user-facing documentation.

## Requirements

### Requirement 1: Remove token file on logout

**User Story:** As a drm user, I want to run `drm logout` to remove my cached token, so that my credentials are cleared immediately without needing to locate the token file manually.

#### Acceptance Criteria

1. WHEN the user invokes `drm logout`, THE Logout_Command SHALL delete the Token_File from the platform-specific location resolved by `core/paths.py`.
2. IF the Token_File does not exist at invocation time, THEN THE Logout_Command SHALL print a message indicating no active session exists and exit with code 0.
3. WHEN the Token_File is successfully deleted, THE Logout_Command SHALL print a confirmation message indicating the user has been logged out and exit with code 0.
4. IF the Token_File cannot be deleted due to a filesystem error, THEN THE Logout_Command SHALL raise a `DrmError` subclass containing a descriptive error message and exit with a non-zero exit code.

### Requirement 2: Token file path resolution for logout

**User Story:** As a drm user, I want `drm logout` to find and remove the token regardless of which platform I am on, so that the command works consistently across Linux, macOS, and Windows.

#### Acceptance Criteria

1. THE Logout_Command SHALL resolve the Token_File path using the same `get_token_path()` function in `core/paths.py` used by `drm login` and `drm measure`.
2. WHEN the Token_File is deleted on a POSIX system, THE Logout_Command SHALL remove only the `token.json` file and leave the parent directory intact.
3. WHEN the Token_File is deleted on Windows, THE Logout_Command SHALL remove only the `token.json` file and leave the parent directory intact.
4. IF the Token_File path cannot be resolved due to missing environment variables, THEN THE Logout_Command SHALL fall back to the same default paths as `get_token_path()` without raising an error.

### Requirement 3: Security during logout

**User Story:** As a drm user, I want `drm logout` to handle the token file securely, so that no token content is exposed during the deletion process.

#### Acceptance Criteria

1. THE Logout_Command SHALL NOT print, log, or include the token value in any output to stdout, stderr, log entries, exception messages, or report files during the logout process.
2. THE Logout_Command SHALL NOT require network access to perform the logout operation.
3. IF the Token_File deletion fails due to a filesystem error, THEN THE Logout_Command SHALL include only the file path and the OS error description in the error message, and SHALL NOT read or expose the Token_File contents.
4. THE Logout_Command SHALL delete the Token_File without reading its contents into memory.

### Requirement 4: CLI registration and help text

**User Story:** As a drm user, I want `drm logout` to appear in the CLI help output, so that I can discover the command alongside `login` and `measure`.

#### Acceptance Criteria

1. THE CLI SHALL register `logout` as a top-level subcommand listed in the same commands section as `login` and `measure` in `drm --help` output.
2. WHEN the user invokes `drm logout --help`, THE Logout_Command SHALL display a usage line showing no required arguments and a one-line description that mentions removing or clearing the stored authentication token, and SHALL exit with code 0.
3. THE Logout_Command SHALL accept no required arguments or options.
4. IF the user passes an unrecognized argument to `drm logout`, THEN THE CLI SHALL exit with a non-zero exit code and display an error message indicating the unrecognized argument.

### Requirement 5: README documentation for logout

**User Story:** As a drm user, I want to find guidance on `drm logout` in the README, so that I understand when and why to use the command.

#### Acceptance Criteria

1. THE README SHALL include a `drm logout` subsection under the Commands heading, placed immediately after the `drm login` subsection, containing: a synopsis line showing the command invocation (`drm logout`), a statement that the command accepts no arguments or options, and a description of the success and no-session output messages.
2. THE README SHALL state in the `drm logout` subsection that `drm logout` is the recommended way to clear a token on Windows, where no OS-level cleanup occurs at session end.
3. THE README SHALL document in the `drm logout` subsection that invoking `drm logout` when no active session exists prints a message indicating no active session and exits successfully.
4. THE README SHALL include a command summary table under the Commands heading listing `login`, `logout`, and `measure` with a one-line purpose for each.
