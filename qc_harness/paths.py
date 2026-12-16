"""Where a Pam deployment keeps its configuration and runtime state.

QC_HARNESS_HOME selects the deployment. Without it, a source checkout carrying config/context.json is its own
home, and an installed package falls back to ~/.pam. Code never derives data paths from its own location.
"""
import os
from pathlib import Path

_SOURCE_ROOT = Path(__file__).resolve().parent.parent


def home() -> Path:
    explicit = os.environ.get("QC_HARNESS_HOME")
    if explicit:
        return Path(explicit).expanduser().resolve()
    if (_SOURCE_ROOT / "config" / "context.json").is_file():
        return _SOURCE_ROOT
    return Path.home() / ".pam"


HOME = home()


def config_dir() -> Path:
    return home() / "config"


def state_dir() -> Path:
    return home() / ".pam"
