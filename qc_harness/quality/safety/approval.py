"""Cryptographic human authorization authority, durable revocation, and asymmetric verification."""
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import posixpath
import re
import sqlite3
import threading
from typing import Optional, Dict, Any, Tuple, Set
import urllib.parse
import uuid

from qc_harness.quality.safety.ed25519 import (
    generate_keypair,
    public_key_from_seed,
    ed25519_sign,
    ed25519_verify
)

DEFAULT_MAX_GRANT_TTL_SECONDS = 14400  # 4 hours
DEFAULT_REVOCATION_DB_PATH = None  # resolved at use: <state_dir>/revocations.sqlite3, never the cwd


def _default_revocation_db() -> Path:
    from qc_harness import paths
    return paths.state_dir() / "revocations.sqlite3"
CLOCK_SKEW_TOLERANCE_SECONDS = 5


class ApprovalError(RuntimeError):
    """Raised when an approval grant is invalid, forged, expired, malformed, or revoked."""


@dataclass(frozen=True)
class ApprovalGrant:
    """
    Immutable, cryptographically signed authorization grant issued by human governance.
    All scope fields are mandatory. Signed with Ed25519 asymmetric signatures (R01).
    """
    grant_id: str
    issuer: str
    issued_at: str
    expires_at: str
    project_id: str
    target_env: str
    tenant_id: str
    action_type: str
    target_url: str
    policy_hash: str
    run_id: str
    signature: str
    http_method: str = "ALL"
    policy_version: str = "1.0"
    not_before: Optional[str] = None
    action_id: Optional[str] = None

    def canonical_bytes(self) -> bytes:
        """
        Produce deterministic, collision-resistant typed JSON bytes for signing and verification.
        Eliminates delimiter injection and field boundary shifting attacks (R02).
        """
        payload = {
            "action_id": str(self.action_id or "").strip(),
            "action_type": str(self.action_type).strip().upper(),
            "expires_at": str(self.expires_at).strip(),
            "grant_id": str(self.grant_id).strip(),
            "http_method": str(self.http_method).strip().upper(),
            "issued_at": str(self.issued_at).strip(),
            "issuer": str(self.issuer).strip(),
            "not_before": str(self.not_before or self.issued_at).strip(),
            "policy_hash": str(self.policy_hash).strip().lower(),
            "policy_version": str(self.policy_version).strip(),
            "project_id": str(self.project_id).strip().upper(),
            "run_id": str(self.run_id).strip(),
            "target_env": str(self.target_env).strip().upper(),
            "target_url": str(self.target_url).strip(),
            "tenant_id": str(self.tenant_id).strip()
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def canonical_string(self) -> str:
        return self.canonical_bytes().decode("utf-8")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "grant_id": self.grant_id,
            "issuer": self.issuer,
            "issued_at": self.issued_at,
            "not_before": self.not_before,
            "expires_at": self.expires_at,
            "project_id": self.project_id,
            "target_env": self.target_env,
            "tenant_id": self.tenant_id,
            "action_type": self.action_type,
            "http_method": self.http_method,
            "target_url": self.target_url,
            "policy_version": self.policy_version,
            "policy_hash": self.policy_hash,
            "run_id": self.run_id,
            "action_id": self.action_id,
            "signature": self.signature
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ApprovalGrant":
        if not isinstance(data, dict):
            raise ApprovalError("MALFORMED_GRANT: Data must be a dictionary.")
        required_keys = (
            "grant_id", "issuer", "issued_at", "expires_at", "project_id",
            "target_env", "tenant_id", "action_type", "target_url",
            "policy_hash", "run_id", "signature"
        )
        for k in required_keys:
            if k not in data or data[k] is None or not str(data[k]).strip():
                raise ApprovalError(f"MALFORMED_GRANT: Missing required scope key '{k}'.")

        return cls(
            grant_id=str(data["grant_id"]).strip(),
            issuer=str(data["issuer"]).strip(),
            issued_at=str(data["issued_at"]).strip(),
            not_before=str(data.get("not_before", "")).strip() or None,
            expires_at=str(data["expires_at"]).strip(),
            project_id=str(data["project_id"]).strip().upper(),
            target_env=str(data["target_env"]).strip().upper(),
            tenant_id=str(data["tenant_id"]).strip(),
            action_type=str(data["action_type"]).strip().upper(),
            http_method=str(data.get("http_method", "ALL")).strip().upper(),
            target_url=str(data["target_url"]).strip(),
            policy_version=str(data.get("policy_version", "1.0")).strip(),
            policy_hash=str(data["policy_hash"]).strip().lower(),
            run_id=str(data["run_id"]).strip(),
            action_id=str(data.get("action_id", "")).strip() or None,
            signature=str(data["signature"]).strip()
        )


class DurableRevocationStore:
    """
    Persistent store for revoked grant IDs and consumed action tokens.
    Defaults to durable SQLite storage (<deployment>/.pam/revocations.sqlite3) across restarts (R04, S11).
    """

    def __init__(self, db_path: Optional[Path] = None):
        self._db_path = db_path if db_path is not None else (DEFAULT_REVOCATION_DB_PATH or _default_revocation_db())
        self._lock = threading.Lock()
        self._memory_set: Set[str] = set()

        if self._db_path:
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
            with self._get_connection() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS qc_revoked_grants (
                        grant_id TEXT PRIMARY KEY,
                        revoked_at TEXT NOT NULL,
                        reason TEXT
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS qc_consumed_grants (
                        grant_id TEXT NOT NULL,
                        action_id TEXT NOT NULL,
                        consumed_at TEXT NOT NULL,
                        PRIMARY KEY (grant_id, action_id)
                    )
                    """
                )
                conn.commit()
                rows = conn.execute("SELECT grant_id FROM qc_revoked_grants").fetchall()
                self._memory_set = {r[0] for r in rows}

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), timeout=5.0)
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def revoke(self, grant_id: str, reason: str = "") -> None:
        clean_id = str(grant_id).strip()
        with self._lock:
            self._memory_set.add(clean_id)
            if self._db_path:
                now = datetime.now(timezone.utc).isoformat()
                with self._get_connection() as conn:
                    conn.execute(
                        "INSERT OR REPLACE INTO qc_revoked_grants (grant_id, revoked_at, reason) VALUES (?, ?, ?)",
                        (clean_id, now, reason)
                    )
                    conn.commit()

    def is_revoked(self, grant_id: str) -> bool:
        clean_id = str(grant_id).strip()
        with self._lock:
            if clean_id in self._memory_set:
                return True
            if self._db_path:
                with self._get_connection() as conn:
                    row = conn.execute(
                        "SELECT 1 FROM qc_revoked_grants WHERE grant_id = ?",
                        (clean_id,)
                    ).fetchone()
                    if row:
                        self._memory_set.add(clean_id)
                        return True
            return False

    def consume(self, grant_id: str, action_id: str) -> bool:
        """Atomically record grant consumption. Returns True if first consumption, False if replayed."""
        clean_gid = str(grant_id).strip()
        clean_aid = str(action_id).strip()
        if not clean_aid:
            return True
        with self._lock:
            if self._db_path:
                now = datetime.now(timezone.utc).isoformat()
                try:
                    with self._get_connection() as conn:
                        conn.execute(
                            "INSERT INTO qc_consumed_grants (grant_id, action_id, consumed_at) VALUES (?, ?, ?)",
                            (clean_gid, clean_aid, now)
                        )
                        conn.commit()
                        return True
                except sqlite3.IntegrityError:
                    return False
            return True


class TrustedApprovalVerifier:
    """
    Worker-facing, read-only approval verification interface (R01).
    Possesses ONLY the 32-byte Ed25519 public key.
    Possesses NO signing key or seed, denying any issuance or self-forgery capability.
    """

    UNAUTHORIZED_ISSUER_PATTERNS = [
        re.compile(r"(?:^|:)(agent|caller|qc_runner|runner|ai|subagent|pam|self|automated|imposter)", re.IGNORECASE)
    ]
    AUTHORIZED_ISSUER_PREFIXES = ("human:", "operator:")

    def __init__(
        self,
        public_key: Optional[bytes] = None,
        verification_key: Optional[bytes] = None,
        max_ttl_seconds: int = DEFAULT_MAX_GRANT_TTL_SECONDS,
        revocation_store: Optional[DurableRevocationStore] = None,
        policy_hash: Optional[str] = None,
        authorized_issuers: Optional[Dict[str, bytes]] = None
    ):
        eff_key = public_key if public_key is not None else verification_key
        if not isinstance(eff_key, bytes) or len(eff_key) != 32:
            raise ValueError("TrustedApprovalVerifier requires a 32-byte Ed25519 public key.")
        self._public_key = eff_key
        self._max_ttl_seconds = max_ttl_seconds
        self._revocation_store = revocation_store if revocation_store is not None else DurableRevocationStore()
        self._policy_hash = policy_hash
        self._authorized_issuers = authorized_issuers or {}

    @property
    def public_key(self) -> bytes:
        """Expose only the 32-byte public key."""
        return self._public_key

    def is_revoked(self, grant_id: str) -> bool:
        return self._revocation_store.is_revoked(grant_id)

    def _verify_signature(self, canonical_bytes: bytes, signature_hex: str, issuer: str) -> bool:
        try:
            sig_bytes = bytes.fromhex(signature_hex.strip())
            if len(sig_bytes) != 64:
                return False
        except ValueError:
            return False

        pk = self._authorized_issuers.get(issuer, self._public_key)
        return ed25519_verify(pk, canonical_bytes, sig_bytes)

    def verify_grant(
        self,
        grant: Optional[ApprovalGrant],
        project_id: str,
        target_env: str,
        action_type: str,
        target_url: str,
        tenant_id: str,
        run_id: str,
        http_method: str = "GET",
        policy_version: str = "1.0",
        policy_hash: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Verify grant authenticity, Ed25519 signature, expiry, revocation, and scope binding.
        Fails closed on missing fields, forged signatures, or scope mismatches.
        """
        if not grant or not isinstance(grant, ApprovalGrant):
            return False, "MISSING_OR_INVALID_GRANT: Action requires a valid cryptographic ApprovalGrant."

        # 1. Check Revocation (R04)
        if self.is_revoked(grant.grant_id):
            return False, f"GRANT_REVOKED: Approval grant '{grant.grant_id}' has been revoked."

        # 2. Check Issuer legitimacy (R01)
        issuer_clean = grant.issuer.strip()
        if not any(issuer_clean.lower().startswith(prefix) for prefix in self.AUTHORIZED_ISSUER_PREFIXES):
            return False, f"UNTRUSTED_ISSUER: Issuer '{grant.issuer}' does not match authorized prefix."

        for pattern in self.UNAUTHORIZED_ISSUER_PATTERNS:
            if pattern.search(issuer_clean):
                return False, f"UNTRUSTED_ISSUER: Grant issuer '{grant.issuer}' is untrusted."

        # 3. Check Signature Authenticity with Ed25519 (R01, R02)
        try:
            can_bytes = grant.canonical_bytes()
        except Exception as e:
            return False, f"MALFORMED_GRANT: Unable to compute canonical representation: {e}"

        if not self._verify_signature(can_bytes, grant.signature, issuer_clean):
            return False, "FORGED_GRANT_SIGNATURE: Cryptographic Ed25519 signature verification failed."

        # 4. Check Expiration & Time Boundaries (S02)
        try:
            issued_dt = datetime.fromisoformat(grant.issued_at.replace("Z", "+00:00"))
            expires_dt = datetime.fromisoformat(grant.expires_at.replace("Z", "+00:00"))
            if issued_dt.tzinfo is None:
                issued_dt = issued_dt.replace(tzinfo=timezone.utc)
            if expires_dt.tzinfo is None:
                expires_dt = expires_dt.replace(tzinfo=timezone.utc)

            not_before_str = getattr(grant, "not_before", None) or grant.issued_at
            nb_dt = datetime.fromisoformat(not_before_str.replace("Z", "+00:00"))
            if nb_dt.tzinfo is None:
                nb_dt = nb_dt.replace(tzinfo=timezone.utc)
        except Exception as e:
            return False, f"MALFORMED_GRANT_TIMESTAMP: Unable to parse grant timestamps: {e}"

        now = datetime.now(timezone.utc)
        skew = timedelta(seconds=CLOCK_SKEW_TOLERANCE_SECONDS)

        # Future-issued grant check (S02)
        if issued_dt > now + skew:
            return False, f"FUTURE_ISSUED_GRANT: Grant issued_at '{grant.issued_at}' is in the future."

        # Not-before check
        if nb_dt > now + skew:
            return False, f"GRANT_NOT_ACTIVE: Grant not_before '{not_before_str}' is in the future."

        if expires_dt <= issued_dt:
            return False, "INVALID_GRANT_LIFESPAN: Grant expiration is before or equal to issue time."

        if (expires_dt - issued_dt).total_seconds() > self._max_ttl_seconds:
            return False, f"GRANT_TTL_EXCEEDED: Grant lifespan exceeds maximum permitted {self._max_ttl_seconds}s."

        if now >= expires_dt:
            return False, f"GRANT_EXPIRED: Approval grant expired at {grant.expires_at}."

        # 5. Scope Binding: Project ID (R03)
        if grant.project_id != project_id.strip().upper():
            return False, f"GRANT_SCOPE_MISMATCH: Grant project '{grant.project_id}' != '{project_id}'."

        # 6. Scope Binding: Target Environment (R03)
        if grant.target_env != target_env.strip().upper():
            return False, f"GRANT_SCOPE_MISMATCH: Grant environment '{grant.target_env}' != '{target_env}'."

        # 7. Scope Binding: Tenant ID (Mandatory scope, R03)
        clean_tenant = tenant_id.strip() if tenant_id else ""
        if not clean_tenant or grant.tenant_id != clean_tenant:
            return False, f"GRANT_TENANT_MISMATCH: Grant tenant '{grant.tenant_id}' != '{tenant_id}'."

        # 8. Scope Binding: Run ID (Mandatory scope, R03)
        clean_run = run_id.strip() if run_id else ""
        if not clean_run or grant.run_id != clean_run:
            return False, f"GRANT_RUN_MISMATCH: Grant run_id '{grant.run_id}' != '{run_id}'."

        # 9. Scope Binding: Action Type & HTTP Method (R03)
        req_action = action_type.strip().upper()
        if grant.action_type != "ALL" and grant.action_type != req_action:
            return False, f"GRANT_ACTION_MISMATCH: Grant action '{grant.action_type}' != '{action_type}'."

        req_method = http_method.strip().upper()
        if grant.http_method != "ALL" and grant.http_method != req_method:
            return False, f"GRANT_METHOD_MISMATCH: Grant method '{grant.http_method}' != '{http_method}'."

        # 10. Scope Binding: Policy Hash & Version (R12)
        effective_expected_hash = policy_hash or self._policy_hash
        if effective_expected_hash:
            if grant.policy_hash.lower() != effective_expected_hash.strip().lower():
                return False, f"GRANT_POLICY_HASH_MISMATCH: Grant bound to policy hash '{grant.policy_hash[:8]}...' != active policy."

        if grant.policy_version != policy_version.strip():
            return False, f"GRANT_POLICY_MISMATCH: Grant policy version '{grant.policy_version}' != '{policy_version}'."

        # 11. Scope Binding: Exact Target URL, Dot Segments & Query Matching (R03, S02)
        g_parsed = urllib.parse.urlparse(grant.target_url)
        t_parsed = urllib.parse.urlparse(target_url)

        if g_parsed.scheme.lower() != t_parsed.scheme.lower():
            return False, f"GRANT_URL_MISMATCH: Scheme '{t_parsed.scheme}' != grant scheme '{g_parsed.scheme}'."

        if g_parsed.netloc.lower() != t_parsed.netloc.lower():
            return False, f"GRANT_URL_MISMATCH: Host '{t_parsed.netloc}' != grant host '{g_parsed.netloc}'."

        # Dot-segment and path traversal rejection (S02)
        t_raw_path = t_parsed.path
        if "/../" in t_raw_path or t_raw_path.endswith("/..") or "/./" in t_raw_path or t_raw_path.endswith("/.") or "%2e%2e" in t_raw_path.lower():
            return False, f"UNSAFE_TARGET_PATH: Dot segments or encoded traversal forbidden in target path '{t_raw_path}'."

        g_norm_path = posixpath.normpath(g_parsed.path).rstrip("/")
        t_norm_path = posixpath.normpath(t_parsed.path).rstrip("/")

        if t_norm_path != g_norm_path and not t_norm_path.startswith(g_norm_path + "/"):
            return False, f"GRANT_URL_MISMATCH: Target path '{t_norm_path}' not within grant path '{g_norm_path}'."

        # Query parameter matching (S02): Changed query parameters are not permitted
        g_query = urllib.parse.parse_qsl(g_parsed.query, keep_blank_values=True)
        t_query = urllib.parse.parse_qsl(t_parsed.query, keep_blank_values=True)
        if sorted(g_query) != sorted(t_query):
            return False, f"GRANT_QUERY_MISMATCH: Request query '{t_parsed.query}' does not match grant query '{g_parsed.query}'."

        return True, "GRANT_VERIFIED"


class TrustedApprovalIssuer:
    """
    Privileged Human Authorization Authority (R01).
    Used exclusively by human operators and governance workflows to mint and revoke Approval Grants.
    Holds the 32-byte Ed25519 private key seed. Autonomous agents and test runners DO NOT receive this authority.
    """

    AUTHORIZED_ISSUER_PREFIXES = ("human:", "operator:")
    UNAUTHORIZED_ISSUER_PATTERNS = [
        re.compile(r"(?:^|:)(agent|caller|qc_runner|runner|ai|subagent|pam|self|automated|imposter)", re.IGNORECASE)
    ]

    def __init__(
        self,
        signing_key: Optional[bytes] = None,
        max_ttl_seconds: int = DEFAULT_MAX_GRANT_TTL_SECONDS,
        revocation_store: Optional[DurableRevocationStore] = None,
        policy_hash: Optional[str] = None
    ):
        # 32-byte private key seed for Ed25519
        self._private_seed = signing_key or os.urandom(32)
        if len(self._private_seed) != 32:
            raise ValueError("Signing key must be exactly 32 bytes.")
        self._public_key = public_key_from_seed(self._private_seed)
        self._max_ttl_seconds = max_ttl_seconds
        self._revocation_store = revocation_store if revocation_store is not None else DurableRevocationStore()
        self._policy_hash = policy_hash

    @property
    def public_key(self) -> bytes:
        """Expose the 32-byte public key."""
        return self._public_key

    @property
    def verifier(self) -> TrustedApprovalVerifier:
        """Create a worker-facing verification-only instance backed by this authority's public key."""
        return TrustedApprovalVerifier(
            public_key=self._public_key,
            max_ttl_seconds=self._max_ttl_seconds,
            revocation_store=self._revocation_store,
            policy_hash=self._policy_hash
        )

    def _sign(self, canonical_bytes: bytes) -> str:
        return ed25519_sign(self._private_seed, canonical_bytes).hex()

    def issue_grant(
        self,
        issuer: str,
        project_id: str,
        target_env: str,
        tenant_id: str,
        run_id: str,
        target_url: str,
        action_type: str = "HTTP_REQUEST",
        http_method: str = "ALL",
        ttl_seconds: Optional[int] = None,
        policy_version: str = "1.0",
        policy_hash: Optional[str] = None,
        not_before: Optional[str] = None,
        action_id: Optional[str] = None
    ) -> ApprovalGrant:
        """
        Issue an Ed25519-signed approval grant. Only authorized human / operator roles permitted (R01).
        All scope fields are required (R03).
        """
        clean_issuer = issuer.strip()
        if not any(clean_issuer.lower().startswith(prefix) for prefix in self.AUTHORIZED_ISSUER_PREFIXES):
            raise ApprovalError(
                f"FORBIDDEN_ISSUER: Role '{clean_issuer}' must start with 'human:' or 'operator:'."
            )

        for pattern in self.UNAUTHORIZED_ISSUER_PATTERNS:
            if pattern.search(clean_issuer):
                raise ApprovalError(
                    f"FORBIDDEN_ISSUER: Role '{clean_issuer}' cannot self-issue approval grants."
                )

        now = datetime.now(timezone.utc)
        effective_ttl = min(ttl_seconds or self._max_ttl_seconds, self._max_ttl_seconds)
        if effective_ttl <= 0:
            raise ApprovalError("INVALID_TTL: Approval TTL must be greater than zero.")

        exp = now + timedelta(seconds=effective_ttl)
        grant_id = f"grant_{uuid.uuid4().hex[:16]}"
        effective_hash = policy_hash or self._policy_hash or "0" * 64
        nb_str = not_before or now.isoformat()

        unsigned = ApprovalGrant(
            grant_id=grant_id,
            issuer=clean_issuer,
            issued_at=now.isoformat(),
            not_before=nb_str,
            expires_at=exp.isoformat(),
            project_id=project_id.strip().upper(),
            target_env=target_env.strip().upper(),
            tenant_id=tenant_id.strip(),
            action_type=action_type.strip().upper(),
            http_method=http_method.strip().upper(),
            target_url=target_url.strip(),
            policy_version=policy_version.strip(),
            policy_hash=effective_hash.strip().lower(),
            run_id=run_id.strip(),
            action_id=action_id.strip() if action_id else None,
            signature=""
        )

        signature = self._sign(unsigned.canonical_bytes())
        return ApprovalGrant(
            grant_id=unsigned.grant_id,
            issuer=unsigned.issuer,
            issued_at=unsigned.issued_at,
            not_before=unsigned.not_before,
            expires_at=unsigned.expires_at,
            project_id=unsigned.project_id,
            target_env=unsigned.target_env,
            tenant_id=unsigned.tenant_id,
            action_type=unsigned.action_type,
            http_method=unsigned.http_method,
            target_url=unsigned.target_url,
            policy_version=unsigned.policy_version,
            policy_hash=unsigned.policy_hash,
            run_id=unsigned.run_id,
            action_id=unsigned.action_id,
            signature=signature
        )

    def revoke_grant(self, grant_id: str, reason: str = "") -> None:
        """Revoke a previously issued grant in the durable store (R04)."""
        self._revocation_store.revoke(grant_id, reason)


# Backward-compatibility alias
TrustedApprovalAuthority = TrustedApprovalIssuer

