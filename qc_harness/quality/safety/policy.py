"""Parser, validator, and loader for PAM QA Safety Policy configuration."""
import hashlib
import json
import math
from pathlib import Path
import re
from types import MappingProxyType
from typing import Dict, Any, Optional
from qc_harness.paths import HOME

ROOT = HOME
DEFAULT_POLICY_PATH = ROOT / "config" / "qa-safety-policy.yaml"


class PolicyConfigurationError(RuntimeError):
    """Raised when safety policy is missing, corrupted, or violates core invariants."""


def _deep_freeze(obj: Any) -> Any:
    """Recursively freeze dicts into MappingProxyType and lists into tuples."""
    if isinstance(obj, dict):
        return MappingProxyType({k: _deep_freeze(v) for k, v in obj.items()})
    elif isinstance(obj, (list, tuple)):
        return tuple(_deep_freeze(x) for x in obj)
    return obj


def _strip_yaml_comment(line: str) -> str:
    """Strip YAML comments that are outside quotes, preserving quoted hashes."""
    in_single = False
    in_double = False
    escape = False
    for i, ch in enumerate(line):
        if escape:
            escape = False
            continue
        if ch == "\\" and in_double:
            escape = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[:i].rstrip()
    return line.rstrip()


def parse_simple_yaml(text: str) -> Dict[str, Any]:
    """Parse flat/nested YAML subset supporting dicts, lists, booleans, ints, and strings."""
    lines = text.splitlines()
    root: Dict[str, Any] = {}
    stack: list = [(-1, root)]

    for line_num, raw_line in enumerate(lines, 1):
        # Strip trailing comments outside quotes
        line = _strip_yaml_comment(raw_line)
        if not line.strip():
            continue

        indent = len(line) - len(line.lstrip())
        content = line.strip()

        # Pop stack until finding parent with strictly smaller indent
        while len(stack) > 1 and stack[-1][0] >= indent:
            stack.pop()

        parent_indent, parent_container = stack[-1]

        if content.startswith("- "):
            # List item
            item_val = content[2:].strip()
            parsed_val = _parse_scalar(item_val)
            if not isinstance(parent_container, list):
                raise PolicyConfigurationError(f"Line {line_num}: list item without list container")
            parent_container.append(parsed_val)
        elif ":" in content:
            key, sep, val = content.partition(":")
            key = key.strip()
            val = val.strip()

            if not isinstance(parent_container, dict):
                raise PolicyConfigurationError(f"Line {line_num}: key-value in non-dict container")

            if key in parent_container:
                raise PolicyConfigurationError(
                    f"Line {line_num}: Duplicate key '{key}' detected in policy configuration."
                )

            if not val:
                # Determine if following non-empty line starts a list or dict
                next_is_list = False
                for forward in lines[line_num:]:
                    f_content = _strip_yaml_comment(forward).strip()
                    if f_content:
                        if f_content.startswith("- "):
                            next_is_list = True
                        break
                new_container = [] if next_is_list else {}
                parent_container[key] = new_container
                stack.append((indent, new_container))
            else:
                parent_container[key] = _parse_scalar(val)
        else:
            raise PolicyConfigurationError(f"Line {line_num}: invalid syntax '{content}'")

    return root


def _parse_scalar(val: str) -> Any:
    """Parse scalar tokens into native Python types, unescaping string escapes."""
    if val.startswith('"') and val.endswith('"'):
        inner = val[1:-1]
        inner = inner.replace(r'\"', '"').replace(r'\n', '\n').replace(r'\t', '\t').replace(r'\\', '\\')
        return inner
    if val.startswith("'") and val.endswith("'"):
        return val[1:-1]
    if val.lower() == "true":
        return True
    if val.lower() == "false":
        return False
    if val.lower() in ("null", "none"):
        return None
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        pass
    return val


class SafetyPolicy:
    """Immutable, administrator-approved policy defining environment boundaries and budgets."""

    def __init__(self, raw_config: Dict[str, Any]):
        self._validate_raw(raw_config)
        # Compute deterministic cryptographic hash of policy
        canonical_json = json.dumps(raw_config, sort_keys=True, separators=(",", ":"))
        self._policy_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()
        self._config = _deep_freeze(raw_config)

    def _validate_raw(self, config: Dict[str, Any]) -> None:
        """Enforce strict policy invariants. Fail-closed on missing keys, loose types, or weakened security."""
        core = config.get("core_invariants")
        if not isinstance(core, dict):
            raise PolicyConfigurationError("MISSING_CONFIG: core_invariants must be a dictionary")

        pnt = core.get("production_never_test")
        if not isinstance(pnt, bool) or pnt is not True:
            raise PolicyConfigurationError("INVARIANT_VIOLATION: production_never_test must be boolean true")

        dbd = core.get("deny_by_default")
        if not isinstance(dbd, bool) or dbd is not True:
            raise PolicyConfigurationError("INVARIANT_VIOLATION: deny_by_default must be boolean true")

        VALID_ENVIRONMENTS = {"DEV", "STAGING"}
        targets = config.get("approved_targets")
        if not isinstance(targets, dict) or not targets:
            raise PolicyConfigurationError("MISSING_CONFIG: approved_targets must be defined non-empty dictionary")
        for proj, envs in targets.items():
            if not isinstance(envs, dict) or not envs:
                raise PolicyConfigurationError(f"INVALID_CONFIG: project '{proj}' must define a non-empty dict of environments")
            for env_name in envs.keys():
                if env_name.upper() not in VALID_ENVIRONMENTS:
                    raise PolicyConfigurationError(f"INVALID_ENVIRONMENT: '{env_name}' is not in approved environments: {VALID_ENVIRONMENTS}")

        if not isinstance(config.get("production_blacklist"), dict) or not config["production_blacklist"]:
            raise PolicyConfigurationError("MISSING_CONFIG: production_blacklist must be defined non-empty dictionary")

        # Validate budget types and ranges strictly (S11)
        if "budgets" in config:
            budgets = config["budgets"]
            if not isinstance(budgets, dict):
                raise PolicyConfigurationError("INVALID_BUDGET: budgets must be a dictionary")
            for k in ("max_requests_per_run", "max_concurrency"):
                if k in budgets:
                    v = budgets[k]
                    if not isinstance(v, int) or v <= 0 or isinstance(v, bool):
                        raise PolicyConfigurationError(f"INVALID_BUDGET: {k} must be positive integer")
            # `_full` la ngan sach rieng cho run o muc impact FULL; thieu thi dung ngan sach chung.
            for key in ("max_run_duration_seconds", "max_run_duration_seconds_full"):
                if key in budgets:
                    d = budgets[key]
                    if not isinstance(d, (int, float)) or d <= 0 or isinstance(d, bool) or not math.isfinite(d):
                        raise PolicyConfigurationError(f"INVALID_BUDGET: {key} must be positive finite number")

    @property
    def policy_hash(self) -> str:
        """Cryptographic SHA-256 fingerprint of the policy configuration."""
        return self._policy_hash

    @property
    def version(self) -> str:
        """Declared policy version string."""
        return str(self._config.get("version", "1.0"))

    @property
    def raw(self) -> Any:
        return self._config

    @property
    def approved_targets(self) -> Any:
        return self._config.get("approved_targets", {})

    @property
    def production_blacklist(self) -> Any:
        return self._config.get("production_blacklist", {})

    @property
    def budgets(self) -> Any:
        return self._config.get("budgets", {})

    @property
    def kill_switch_path(self) -> Path:
        ks = self._config.get("kill_switch", {}).get("file_path", ".pam/qc_killswitch")
        return ROOT / ks

    @property
    def storage_config(self) -> Any:
        return self._config.get("storage", {})


def load_policy(path: Optional[Path] = None) -> SafetyPolicy:
    """Load and validate the safety policy from disk with fail-closed semantics."""
    target_path = path or DEFAULT_POLICY_PATH
    if not target_path.exists():
        raise PolicyConfigurationError(f"POLICY_FILE_MISSING: Cannot load policy at {target_path}")

    try:
        text = target_path.read_text(encoding="utf-8")
        if target_path.suffix in (".yaml", ".yml"):
            data = parse_simple_yaml(text)
        else:
            data = json.loads(text)
        return SafetyPolicy(data)
    except Exception as e:
        raise PolicyConfigurationError(f"POLICY_LOAD_FAILED: {e}") from e
