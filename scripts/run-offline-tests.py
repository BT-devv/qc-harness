#!/usr/bin/env python3
"""
Dedicated Hermetic Test Launcher for Pam Autonomous QC Test Suite.
Enforces process, network, Keychain, and storage isolation BEFORE any tests or modules are imported.
"""
import os
from pathlib import Path
import sys
import unittest

# 1. Enforce strict offline test environment variables before ANY module import
os.environ["PAM_TEST_MODE"] = "1"
os.environ["PAM_HERMETIC_ACTIVE"] = "1"

# Strip sensitive or live environment tokens that could leak to tests
for key in ["JIRA_API_TOKEN", "PAM_QC_OPERATOR_KEY", "GOOGLE_APPLICATION_CREDENTIALS"]:
    if key in os.environ:
        del os.environ[key]

# 2. Configure paths dynamically derived from script location
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
_LIVE_PAM_DIR = (WORKSPACE_ROOT / ".pam").resolve()
_PROTECTED_DB_NAMES = {"chat.sqlite3", "knowledge.sqlite3", "memory.sqlite3"}

# 3. Violation accounting independent of test exception handling (S03)
HERMETIC_VIOLATIONS = getattr(sys, "_pam_hermetic_violations", None)
if HERMETIC_VIOLATIONS is None:
    HERMETIC_VIOLATIONS = []
    sys._pam_hermetic_violations = HERMETIC_VIOLATIONS


# 4. Install hermetic Python audit hook BEFORE any package is imported
def _hermetic_audit_hook(event: str, args: tuple) -> None:
    # Disallow all subprocess execution in offline test mode
    if event == "subprocess.Popen":
        executable = str(args[0]) if len(args) > 0 and args[0] is not None else ""
        cmd_args = args[1] if len(args) > 1 and args[1] is not None else []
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

    # Disallow outbound network connections during offline tests (IP, loopback, unix domain socket)
    if event == "socket.connect":
        address = args[1] if len(args) > 1 else None
        HERMETIC_VIOLATIONS.append((event, args))
        raise RuntimeError(f"HERMETIC_TEST_VIOLATION: Socket connect to {address} is blocked in offline test mode.")

    # Disallow DNS lookups during offline tests (S03)
    if event == "socket.getaddrinfo":
        host = args[0] if len(args) > 0 else None
        HERMETIC_VIOLATIONS.append((event, args))
        raise RuntimeError(f"HERMETIC_TEST_VIOLATION: DNS lookup for '{host}' is blocked in offline test mode.")

    # Disallow UDP or raw packet transmissions (S03)
    if event == "socket.sendto":
        address = args[2] if len(args) > 2 else None
        HERMETIC_VIOLATIONS.append((event, args))
        raise RuntimeError(f"HERMETIC_TEST_VIOLATION: Socket sendto to {address} is blocked in offline test mode.")

    # Disallow socket binding during offline tests (S03)
    if event == "socket.bind":
        address = args[1] if len(args) > 1 else None
        HERMETIC_VIOLATIONS.append((event, args))
        raise RuntimeError(f"HERMETIC_TEST_VIOLATION: Socket bind to {address} is blocked in offline test mode.")


try:
    sys.addaudithook(_hermetic_audit_hook)
except Exception:
    pass


def main() -> int:
    print("=" * 70)
    print("PAM HERMETIC TEST RUNNER: Activating offline safety boundary")
    print(f"PAM_TEST_MODE: {os.environ.get('PAM_TEST_MODE')}")
    print(f"PAM_HERMETIC_ACTIVE: {os.environ.get('PAM_HERMETIC_ACTIVE')}")
    print(f"Workspace root: {WORKSPACE_ROOT}")
    print(f"Protected directory: {_LIVE_PAM_DIR}")
    print("=" * 70)

    # Now discover and run tests
    start_dir = str(WORKSPACE_ROOT / "tests")
    loader = unittest.TestLoader()
    suite = loader.discover(start_dir=start_dir, pattern="test_*.py", top_level_dir=str(WORKSPACE_ROOT))
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # Independent violation accounting: failure forced if any violation occurred (S03)
    if HERMETIC_VIOLATIONS:
        print("\n" + "!" * 70, file=sys.stderr)
        print(f"HERMETIC FAILURE: Detected {len(HERMETIC_VIOLATIONS)} unauthorized I/O or process attempt(s):", file=sys.stderr)
        for ev, arg in HERMETIC_VIOLATIONS:
            print(f"  - [{ev}] {arg}", file=sys.stderr)
        print("!" * 70, file=sys.stderr)
        return 2

    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
