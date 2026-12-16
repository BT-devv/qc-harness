"""Owner secret store outside the workspace: <secret_dir>/<name>.env (dir 700, file 600), location from workspace.json.

Values are returned to the caller only; this module never prints or logs them.
Agents must not call it to inspect values — only launchers/clients that need them at runtime.
"""
import os
import stat
from pathlib import Path
from typing import Optional

from qc_harness.workspace import load as load_workspace

SECRET_DIR = load_workspace().secret_path()


class SecretStoreError(RuntimeError):
    """Message names the file and problem, never the value."""


def read_env_secret(filename: str, key: str, directory: Optional[Path] = None) -> str:
    directory = Path(directory or SECRET_DIR)
    path = directory / filename
    try:
        dir_mode = stat.S_IMODE(directory.stat().st_mode)
        st = path.stat()
    except OSError:
        raise SecretStoreError(f"SECRET_MISSING: {path}") from None
    if dir_mode != 0o700 or stat.S_IMODE(st.st_mode) != 0o600 or st.st_uid != os.getuid():
        raise SecretStoreError(f"SECRET_INSECURE_PERMISSIONS: {directory} must be 700 and {path} 600, owned by you")
    for line in path.read_text(encoding="utf-8").splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip() == key and value.strip():
            return value.strip()
    raise SecretStoreError(f"SECRET_KEY_MISSING: {key} in {path}")
