"""Hermetic test environment initialization ensuring zero access to live databases or credentials."""
import os
from pathlib import Path
import sys

# 1. Enforce test mode across all modules
os.environ["PAM_TEST_MODE"] = "1"
os.environ["PAM_HERMETIC_ACTIVE"] = "1"
# Chat access for tests is fixed and independent of the live config/chat.json whitelist
os.environ["PAM_CHAT_CONFIG"] = str(Path(__file__).resolve().parent / "fixtures" / "chat_allow_all.json")

# Strip sensitive or live environment tokens that could leak to tests
for key in ["JIRA_API_TOKEN", "PAM_QC_OPERATOR_KEY", "GOOGLE_APPLICATION_CREDENTIALS"]:
    if key in os.environ:
        del os.environ[key]

# 2. Dynamic protected live paths (S03)
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
_LIVE_PAM_DIR = (WORKSPACE_ROOT / ".pam").resolve()
_PROTECTED_DB_NAMES = {"chat.sqlite3", "knowledge.sqlite3"}

# 3. Shared violation tracking
HERMETIC_VIOLATIONS = getattr(sys, "_pam_hermetic_violations", None)
if HERMETIC_VIOLATIONS is None:
    HERMETIC_VIOLATIONS = []
    sys._pam_hermetic_violations = HERMETIC_VIOLATIONS


def _hermetic_audit_hook(event: str, args: tuple) -> None:
    allow_loopback = os.environ.get("PAM_ALLOW_LOCAL_LOOPBACK_FIXTURE") == "1"

    # Disallow all subprocess execution in offline test mode unless local fixture is authorized
    if event == "subprocess.Popen":
        executable = str(args[0]) if len(args) > 0 and args[0] is not None else ""
        cmd_args = args[1] if len(args) > 1 and args[1] is not None else []
        if allow_loopback:
            return
        HERMETIC_VIOLATIONS.append((event, (executable, cmd_args)))
        raise RuntimeError(f"HERMETIC_TEST_VIOLATION: Subprocess execution is blocked in offline test mode: {executable or cmd_args}")

    # Disallow opening live production database for writing or reading during test runs
    if event == "sqlite3.connect":
        db_path_str = str(args[0]) if args else ""
        if db_path_str and db_path_str != ":memory:":
            try:
                resolved_p = Path(db_path_str).resolve()
                if resolved_p.is_relative_to(_LIVE_PAM_DIR) and resolved_p.name in _PROTECTED_DB_NAMES:
                    HERMETIC_VIOLATIONS.append((event, args))
                    raise RuntimeError(f"HERMETIC_TEST_VIOLATION: Access to live database '{resolved_p}' is blocked in test mode.")
            except (ValueError, RuntimeError):
                pass
            if any(name in db_path_str for name in _PROTECTED_DB_NAMES) and (".pam" in db_path_str or str(_LIVE_PAM_DIR) in db_path_str):
                HERMETIC_VIOLATIONS.append((event, args))
                raise RuntimeError(f"HERMETIC_TEST_VIOLATION: Access to live database '{db_path_str}' is blocked in test mode.")

    # Disallow raw file open targeting protected live databases (S03)
    if event == "open":
        raw_path = args[0] if len(args) > 0 else None
        if raw_path is not None and isinstance(raw_path, (str, bytes, os.PathLike)):
            path_str = os.fsdecode(raw_path)
            if any(name in path_str for name in _PROTECTED_DB_NAMES):
                try:
                    resolved_p = Path(path_str).resolve()
                    if resolved_p.is_relative_to(_LIVE_PAM_DIR) and resolved_p.name in _PROTECTED_DB_NAMES:
                        HERMETIC_VIOLATIONS.append((event, args))
                        raise RuntimeError(f"HERMETIC_TEST_VIOLATION: Raw open of protected database '{resolved_p}' is blocked in test mode.")
                except (ValueError, RuntimeError):
                    pass
                if any(name in path_str for name in _PROTECTED_DB_NAMES) and (".pam" in path_str or str(_LIVE_PAM_DIR) in path_str):
                    HERMETIC_VIOLATIONS.append((event, args))
                    raise RuntimeError(f"HERMETIC_TEST_VIOLATION: Raw open of protected database '{path_str}' is blocked in test mode.")

    # Disallow outbound network connections during offline tests (allow only 127.0.0.1 when fixture flag is active)
    if event == "socket.connect":
        address = args[1] if len(args) > 1 else None
        if allow_loopback and address:
            host = address[0] if isinstance(address, (tuple, list)) else address
            if host in ("127.0.0.1", "localhost", "::1"):
                return
        HERMETIC_VIOLATIONS.append((event, args))
        raise RuntimeError(f"HERMETIC_TEST_VIOLATION: Socket connect to {address} is blocked in offline test mode.")

    # Disallow DNS lookups during offline tests (allow localhost only if fixture flag is active)
    if event == "socket.getaddrinfo":
        host = args[0] if len(args) > 0 else None
        if allow_loopback and host in ("localhost", "127.0.0.1", "::1"):
            return
        HERMETIC_VIOLATIONS.append((event, args))
        raise RuntimeError(f"HERMETIC_TEST_VIOLATION: DNS lookup for '{host}' is blocked in offline test mode.")

    # Disallow UDP or raw packet transmissions
    if event == "socket.sendto":
        address = args[2] if len(args) > 2 else None
        if allow_loopback and address:
            host = address[0] if isinstance(address, (tuple, list)) else address
            if host in ("127.0.0.1", "localhost", "::1"):
                return
        HERMETIC_VIOLATIONS.append((event, args))
        raise RuntimeError(f"HERMETIC_TEST_VIOLATION: Socket sendto to {address} is blocked in offline test mode.")

    # Disallow socket binding during offline tests (allow 127.0.0.1 only if fixture flag is active)
    if event == "socket.bind":
        address = args[1] if len(args) > 1 else None
        if allow_loopback and address:
            host = address[0] if isinstance(address, (tuple, list)) else address
            if host in ("127.0.0.1", "localhost", "::1"):
                return
        HERMETIC_VIOLATIONS.append((event, args))
        raise RuntimeError(f"HERMETIC_TEST_VIOLATION: Socket bind to {address} is blocked in offline test mode.")


try:
    sys.addaudithook(_hermetic_audit_hook)
except Exception:
    pass
