"""Destination-aware security gate on top of the shared scanner.

Destinations: git, drive, knowledge, dataset. Policy lives in
config/security-policy.json; reviewed false positives live in
config/security-exceptions.json and only suppress a finding when the entry is
APPROVED, names an approver and reason, and matches the file's current sha256
(so an exception expires as soon as the file changes). Decisions are appended
to .pam/security_audit.log with path, kinds and status only — never values.
"""
import fnmatch
import hashlib
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import List, Optional

from .scanner import CREDENTIAL, PII, ScanResult, scan_bytes, scan_file
from qc_harness.paths import HOME

ROOT = HOME
POLICY = ROOT / "config" / "security-policy.json"
EXCEPTIONS = ROOT / "config" / "security-exceptions.json"
AUDIT_LOG = ROOT / ".pam" / "security_audit.log"

CLEAN = "CLEAN"
ALLOWED_PII_IN_SCOPE = "ALLOWED_PII_IN_SCOPE"
BLOCKED_CREDENTIAL = "BLOCKED_CREDENTIAL"
BLOCKED_PII = "BLOCKED_PII"
BLOCKED_UNSCANNABLE = "BLOCKED_UNSCANNABLE"
SKIPPED_UNSCANNABLE = "SKIPPED_UNSCANNABLE"
ALLOWED = {CLEAN, ALLOWED_PII_IN_SCOPE}

DEFAULT_POLICY = {
    "destinations": {
        "git": {"pii": "block", "unscannable": "block"},
        "drive": {"pii": "allow_in_project_scope", "unscannable": "block"},
        "knowledge": {"pii": "allow_in_project_scope", "unscannable": "skip"},
        "dataset": {"pii": "block", "unscannable": "block"},
    }
}


class SecurityGateError(RuntimeError):
    """Raised by enforce(); message carries path/kinds/status only."""

    def __init__(self, decision: "Decision"):
        super().__init__(f"{decision.status}: {decision.path} {sorted({f['kind'] for f in decision.findings})}")
        self.decision = decision


@dataclass
class Decision:
    path: str
    destination: str
    status: str
    findings: List[dict] = field(default_factory=list)
    excepted: List[dict] = field(default_factory=list)
    reason: str = ""

    @property
    def allowed(self) -> bool:
        return self.status in ALLOWED

    def as_dict(self):
        return {"path": self.path, "destination": self.destination, "status": self.status,
                "findings": self.findings, "excepted": self.excepted, "reason": self.reason}


def _load(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


class SecurityGate:
    def __init__(self, policy_path: Optional[Path] = None, exceptions_path: Optional[Path] = None,
                 audit_log: Optional[Path] = None, base: Optional[Path] = None):
        self.policy = _load(policy_path or POLICY, DEFAULT_POLICY)
        self.exceptions_path = Path(exceptions_path or EXCEPTIONS)
        self.audit_log = Path(audit_log) if audit_log else AUDIT_LOG
        self.base = Path(base or ROOT.parent)

    # --- exceptions -------------------------------------------------------
    def _approved_exceptions(self):
        data = _load(self.exceptions_path, {"exceptions": []})
        return [e for e in data.get("exceptions", [])
                if e.get("status") == "APPROVED" and e.get("approved_by") and e.get("reason")
                and e.get("path") and e.get("kind") and e.get("sha256")]

    def _rel(self, path: Path) -> str:
        try:
            return Path(path).resolve().relative_to(self.base.resolve()).as_posix()
        except ValueError:
            return Path(path).as_posix()

    # --- evaluation -------------------------------------------------------
    def evaluate(self, path: Path, destination: str, project_root: Optional[Path] = None,
                 data: Optional[bytes] = None, display_path: Optional[str] = None,
                 trusted_scope: bool = False) -> Decision:
        """trusted_scope: caller's own config already authorises project_root (e.g. knowledge index)."""
        rules = self.policy.get("destinations", {}).get(destination)
        if rules is None:
            raise ValueError(f"unknown destination {destination}")
        path = Path(path)
        shown = display_path or self._rel(path)
        if data is not None:
            result = scan_bytes(data, path.suffix)
            digest = hashlib.sha256(data).hexdigest()
        else:
            result = scan_file(path)
            try:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError:
                digest = ""
        decision = self._decide(result, shown, destination, rules, digest, path, project_root, trusted_scope)
        self._audit(decision)
        return decision

    def _decide(self, result: ScanResult, shown, destination, rules, digest, path, project_root, trusted_scope=False) -> Decision:
        if not result.scannable:
            excepted = self._match(shown, "UNSCANNABLE", digest)
            if excepted:
                return Decision(shown, destination, CLEAN, excepted=[excepted], reason=result.reason)
            status = SKIPPED_UNSCANNABLE if rules.get("unscannable") == "skip" else BLOCKED_UNSCANNABLE
            return Decision(shown, destination, status, reason=result.reason)
        open_findings, excepted = [], []
        for f in result.findings:
            hit = self._match(shown, f.kind, digest)
            (excepted if hit else open_findings).append(f.as_dict() if not hit else dict(f.as_dict(), exception=hit["id"]))
        creds = [f for f in open_findings if f["category"] == CREDENTIAL]
        pii = [f for f in open_findings if f["category"] == PII]
        if creds:
            return Decision(shown, destination, BLOCKED_CREDENTIAL, creds + pii, excepted)
        if pii:
            mode = rules.get("pii", "block")
            if mode == "allow_in_project_scope" and self._in_scope(path, project_root, trusted_scope):
                return Decision(shown, destination, ALLOWED_PII_IN_SCOPE, pii, excepted)
            reason = "PII outside approved project scope" if mode == "allow_in_project_scope" else "PII not allowed for destination"
            return Decision(shown, destination, BLOCKED_PII, pii, excepted, reason)
        return Decision(shown, destination, CLEAN, [], excepted)

    def _match(self, shown, kind, digest):
        for e in self._approved_exceptions():
            if e["sha256"] == digest and e["kind"] in (kind, "*") and fnmatch.fnmatch(shown, e["path"]):
                return {"id": e.get("id", ""), "kind": kind}
        return None

    def _in_scope(self, path: Path, project_root: Optional[Path], trusted_scope: bool = False) -> bool:
        if project_root is None:
            return False
        # approved_roots co the la duong dan nhieu doan (vd "<group>/<root>") sau khi
        # workspace duoc tai cau truc; so theo basename de giu dung hanh vi truoc do.
        approved = {PurePosixPath(r).name for r in _load(ROOT / "config" / "context.json", {}).get("approved_roots", [])}
        root = Path(project_root).resolve()
        if not trusted_scope and root.name not in approved:
            return False
        try:
            Path(path).resolve().relative_to(root)
            return True
        except ValueError:
            return False

    def project_root_for(self, path: Path) -> Optional[Path]:
        """Approved project root (config/context.json) containing path, if any."""
        approved = _load(ROOT / "config" / "context.json", {}).get("approved_roots", [])
        workspace = Path(_load(ROOT / "config" / "context.json", {}).get("workspace") or ROOT.parent)
        for name in approved:
            root = (workspace / name).resolve()
            try:
                Path(path).resolve().relative_to(root)
                return root
            except ValueError:
                continue
        return None

    def enforce_upload(self, path: Path) -> Decision:
        """Gate for any Drive upload: credentials block; PII only inside an approved project root."""
        return self.enforce(path, "drive", project_root=self.project_root_for(path))

    def enforce(self, path: Path, destination: str, **kw) -> Decision:
        decision = self.evaluate(path, destination, **kw)
        if not decision.allowed:
            raise SecurityGateError(decision)
        return decision

    def _audit(self, decision: Decision):
        if decision.status == CLEAN and not decision.excepted:
            return
        if os.environ.get("PAM_TEST_MODE") == "1" and self.audit_log == AUDIT_LOG:
            return  # tests never write to the live audit log
        try:
            self.audit_log.parent.mkdir(parents=True, exist_ok=True)
            rec = {"at": datetime.now(timezone.utc).isoformat(), "destination": decision.destination,
                   "path": decision.path, "status": decision.status,
                   "kinds": sorted({f["kind"] for f in decision.findings}),
                   "excepted": [e.get("exception") or e.get("id") for e in decision.excepted]}
            with self.audit_log.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except OSError:
            pass
