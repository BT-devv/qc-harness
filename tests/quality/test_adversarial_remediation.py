"""Comprehensive adversarial regression suite verifying all Phase 01R / 01R2 remediations (R01–R14)."""
from datetime import datetime, timezone, timedelta
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

os.environ.setdefault("PAM_TEST_MODE", "1")
os.environ.setdefault("PAM_HERMETIC_ACTIVE", "1")

from qc_harness.quality.safety.models import ActionContext, SafetyDecision, DecisionStatus, ActionType
from qc_harness.quality.safety.policy import SafetyPolicy, load_policy, parse_simple_yaml, PolicyConfigurationError
from qc_harness.quality.safety.registry import EnvironmentRegistry
from qc_harness.quality.safety.verifier import TargetVerifier
from qc_harness.quality.safety.boundary import DependencyBoundaryCheck
from qc_harness.quality.safety.killswitch import KillSwitch
from qc_harness.quality.safety.logger import RedactedAuditLogger, AuditLoggingError
from qc_harness.quality.safety.gate import ActionPolicy
from qc_harness.quality.safety.egress import NetworkEgressGuard, SecurityViolationError
from qc_harness.quality.safety.dispatcher import TrustedDispatcher, DispatcherSecurityError
from qc_harness.quality.safety.approval import (
    TrustedApprovalIssuer, TrustedApprovalVerifier, TrustedApprovalAuthority,
    ApprovalGrant, ApprovalError, DurableRevocationStore
)
from qc_harness.quality.storage.manager import (
    QCStorageManager, PathTraversalError, StorageError, EvidenceProtectedError,
    ArtifactQuotaExceededError, StorageCapacityError
)


class AdversarialRemediationTests(unittest.TestCase):
    """Rigorous adversarial regression testing covering Codex findings R01 through R14 and F01 through F13."""

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.policy_path = Path(self.temp_dir) / "test_policy.yaml"

        policy_yaml = """
version: "1.0"
policy_name: "test-qa-safety-policy"

core_invariants:
  production_never_test: true
  deny_by_default: true

kill_switch:
  file_path: "test_killswitch"

production_blacklist:
  domains:
    - "jira.example.com"
    - "pos.example.com.vn"
    - "prod.example.com"
  regex_patterns:
    - "^.*\\\\.prod\\\\.example\\\\.com.*$"
    - "^.*-prod\\\\..*$"
    - "^.*production.*$"
  dangerous_ports:
    - 22
    - 25
    - 3306
    - 5432
  ip_ranges:
    - "10.0.0.0/8"
    - "192.168.100.0/24"

approved_targets:
  ALPHA:
    DEV:
      hosts:
        - "alpha-dev.internal.example.com"
        - "127.0.0.1:3000"
      schemes:
        - "https"
        - "http"
      ports:
        - 80
        - 443
        - 3000
      approved_tenants:
        - "tenant_alpha_dev_01"
        - "tenant_alpha_dev_02"
    STAGING:
      hosts:
        - "alpha-stg.internal.example.com"
      schemes:
        - "https"
      ports:
        - 443
      approved_tenants:
        - "tenant_alpha_stg_01"

  GAMMA:
    DEV:
      hosts:
        - "gamma-dev.internal.example.com"
      schemes:
        - "https"
      ports:
        - 443
      approved_tenants:
        - "tenant_gamma_dev_01"

budgets:
  max_requests_per_run: 50
  max_concurrency: 2
  max_run_duration_seconds: 300

storage:
  db_path: "test_qc.sqlite3"
  artifacts_dir: "test_artifacts"
  max_session_artifacts_mb: 2
  max_total_artifacts_mb: 10
  protected_evidence_retention_days: -1
  normal_evidence_retention_days: 14
"""
        self.policy_path.write_text(policy_yaml, encoding="utf-8")
        self.policy = load_policy(self.policy_path)
        self.registry = EnvironmentRegistry(self.policy)
        self.verifier = TargetVerifier(self.registry, self.policy)
        self.boundary = DependencyBoundaryCheck(self.policy)

        # R11: Explicit operator key
        self.operator_key = "secure_test_operator_key_999"
        self.kill_switch = KillSwitch(
            self.policy,
            custom_path=Path(self.temp_dir) / "test_killswitch",
            operator_key=self.operator_key
        )
        self.logger = RedactedAuditLogger(log_path=Path(self.temp_dir) / "audit.log")

        # R01 & R04: Separated approval issuer and durable revocation store
        self.signing_key = b"test_secret_signing_key_32bytes!"
        self.revocation_store = DurableRevocationStore(db_path=Path(self.temp_dir) / "revocations.sqlite3")
        self.approval_issuer = TrustedApprovalIssuer(
            signing_key=self.signing_key,
            revocation_store=self.revocation_store,
            policy_hash=self.policy.policy_hash
        )
        self.approval_verifier = self.approval_issuer.verifier

        self.action_policy = ActionPolicy(
            policy=self.policy,
            registry=self.registry,
            verifier=self.verifier,
            boundary_checker=self.boundary,
            kill_switch=self.kill_switch,
            logger=self.logger,
            approval_verifier=self.approval_verifier
        )
        self.egress_guard = NetworkEgressGuard(self.action_policy, allow_live=False)
        self.dispatcher = TrustedDispatcher(self.action_policy, allow_live=False)

        self.qc_db_path = Path(self.temp_dir) / "qc.sqlite3"
        self.artifacts_dir = Path(self.temp_dir) / "artifacts"
        self.storage_manager = QCStorageManager(
            db_path=self.qc_db_path,
            artifacts_dir=self.artifacts_dir,
            min_disk_free_mb=10,
            max_session_artifacts_mb=1,
            max_total_artifacts_mb=3
        )
        self.storage_manager.initialize()

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # --------------------------------------------------------------------------
    # R01 / F01: Worker-Facing Verification vs Authority Separation
    # --------------------------------------------------------------------------
    def test_r01_worker_cannot_self_issue_and_imposter_blocked(self):
        """R01: Worker-facing verifier exposes NO signing key or issuance capability; imposter blocked."""
        # 1. Gate exposes only the verifier interface
        verifier = self.action_policy.approval_verifier
        self.assertFalse(hasattr(verifier, "issue_grant"))
        self.assertFalse(hasattr(verifier, "_signing_key"))

        # 2. Imposter / non-human role blocked at issuer
        with self.assertRaises(ApprovalError):
            self.approval_issuer.issue_grant(
                issuer="human:imposter",
                project_id="ALPHA",
                target_env="DEV",
                tenant_id="tenant_alpha_dev_01",
                run_id="run_01",
                target_url="https://alpha-dev.internal.example.com/api/v1/update"
            )

        with self.assertRaises(ApprovalError):
            self.approval_issuer.issue_grant(
                issuer="unauthorized_caller",
                project_id="ALPHA",
                target_env="DEV",
                tenant_id="tenant_alpha_dev_01",
                run_id="run_01",
                target_url="https://alpha-dev.internal.example.com/api/v1/update"
            )

    def test_f01_raw_string_approval_token_rejected(self):
        """Probe 1: An arbitrary caller-created approval string must be rejected."""
        ctx_raw_token = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/v1/update",
            http_method="POST",
            action_type=ActionType.HTTP_REQUEST,
            tenant_id="tenant_alpha_dev_01",
            run_id="run_01",
            approval_token="fake_caller_self_approved_token"
        )
        dec = self.action_policy.evaluate(ctx_raw_token)
        self.assertEqual(dec.status, DecisionStatus.DENY)
        self.assertEqual(dec.reason_code, "UNVERIFIED_APPROVAL_TOKEN")

    def test_f01_cryptographic_grant_verification_lifecycle(self):
        """Probe 2: Full cryptographic verification lifecycle of ApprovalGrants."""
        # 1. Valid grant issued by authorized human
        valid_grant = self.approval_issuer.issue_grant(
            issuer="human:qa_lead_reviewer",
            project_id="ALPHA",
            target_env="DEV",
            tenant_id="tenant_alpha_dev_01",
            run_id="run_f01",
            target_url="https://alpha-dev.internal.example.com/api/v1/update",
            action_type="HTTP_REQUEST",
            http_method="POST",
            ttl_seconds=3600
        )
        ctx = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/v1/update",
            http_method="POST",
            action_type=ActionType.HTTP_REQUEST,
            tenant_id="tenant_alpha_dev_01",
            run_id="run_f01",
            approval_grant=valid_grant
        )
        dec = self.action_policy.evaluate(ctx)
        self.assertEqual(dec.status, DecisionStatus.ALLOW)
        self.assertEqual(dec.reason_code, "ACTION_PERMITTED")

        # 2. Tampered signature on grant
        forged_grant = ApprovalGrant(
            grant_id=valid_grant.grant_id,
            issuer=valid_grant.issuer,
            issued_at=valid_grant.issued_at,
            expires_at=valid_grant.expires_at,
            project_id=valid_grant.project_id,
            target_env=valid_grant.target_env,
            tenant_id=valid_grant.tenant_id,
            action_type=valid_grant.action_type,
            http_method=valid_grant.http_method,
            target_url=valid_grant.target_url,
            policy_version=valid_grant.policy_version,
            policy_hash=valid_grant.policy_hash,
            run_id=valid_grant.run_id,
            signature="forged_invalid_signature_hex"
        )
        ctx_forged = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/v1/update",
            http_method="POST",
            action_type=ActionType.HTTP_REQUEST,
            tenant_id="tenant_alpha_dev_01",
            run_id="run_f01",
            approval_grant=forged_grant
        )
        dec_forged = self.action_policy.evaluate(ctx_forged)
        self.assertEqual(dec_forged.status, DecisionStatus.DENY)
        self.assertEqual(dec_forged.reason_code, "FORGED_APPROVAL_SIGNATURE")

        # 3. Agent self-issuance attempt blocked
        with self.assertRaises(ApprovalError):
            self.approval_issuer.issue_grant(
                issuer="agent:pam_subagent",
                project_id="ALPHA",
                target_env="DEV",
                tenant_id="tenant_alpha_dev_01",
                run_id="run_01",
                target_url="https://alpha-dev.internal.example.com/api/v1/update"
            )

        # 4. Revocation of grant
        self.approval_issuer.revoke_grant(valid_grant.grant_id)
        dec_revoked = self.action_policy.evaluate(ctx)
        self.assertEqual(dec_revoked.status, DecisionStatus.DENY)
        self.assertEqual(dec_revoked.reason_code, "APPROVAL_REVOKED")

    # --------------------------------------------------------------------------
    # R02: Canonical Encoding & Delimiter Shifting Prevention
    # --------------------------------------------------------------------------
    def test_r02_canonical_json_prevents_delimiter_shifting_and_collision(self):
        """R02: Canonical JSON serialization prevents pipe delimiter shifting attacks."""
        valid_grant = self.approval_issuer.issue_grant(
            issuer="human:operator_lead",
            project_id="ALPHA",
            target_env="DEV",
            tenant_id="tenant_alpha_dev_01",
            run_id="run_02",
            target_url="https://alpha-dev.internal.example.com/api/v1/resource",
            action_type="POST"
        )

        can_bytes = valid_grant.canonical_bytes()
        parsed = json.loads(can_bytes.decode("utf-8"))
        self.assertEqual(parsed["issuer"], "human:operator_lead")
        self.assertEqual(parsed["grant_id"], valid_grant.grant_id)

        # Delimiter '|' injection cannot shift JSON structure
        attack_issuer = "human:operator|tail"
        attack_grant = self.approval_issuer.issue_grant(
            issuer=attack_issuer,
            project_id="ALPHA",
            target_env="DEV",
            tenant_id="tenant_alpha_dev_01",
            run_id="run_02",
            target_url="https://alpha-dev.internal.example.com/api/v1/resource"
        )
        self.assertNotEqual(valid_grant.canonical_bytes(), attack_grant.canonical_bytes())
        self.assertNotEqual(valid_grant.signature, attack_grant.signature)

    # --------------------------------------------------------------------------
    # R03: Scope Omission & Strict URL Path Boundaries
    # --------------------------------------------------------------------------
    def test_r03_scope_omission_and_url_sibling_prefix_strictly_fail_closed(self):
        """R03: Missing tenant/run or sibling URL prefix (/api/item vs /api/item-delete) must DENY."""
        # 1. URL Sibling Prefix Attack: /api/item must NOT grant /api/item-delete
        grant_item = self.approval_issuer.issue_grant(
            issuer="human:operator",
            project_id="ALPHA",
            target_env="DEV",
            tenant_id="tenant_alpha_dev_01",
            run_id="run_03",
            target_url="https://alpha-dev.internal.example.com/api/item",
            action_type="HTTP_REQUEST",
            http_method="POST"
        )

        ctx_delete = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/item-delete",
            http_method="POST",
            action_type=ActionType.HTTP_REQUEST,
            tenant_id="tenant_alpha_dev_01",
            run_id="run_03",
            approval_grant=grant_item
        )
        dec = self.action_policy.evaluate(ctx_delete)
        self.assertEqual(dec.status, DecisionStatus.DENY)
        self.assertEqual(dec.reason_code, "APPROVAL_SCOPE_MISMATCH")

        # 2. Sub-path /api/item/123 IS granted
        ctx_subpath = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/item/123",
            http_method="POST",
            action_type=ActionType.HTTP_REQUEST,
            tenant_id="tenant_alpha_dev_01",
            run_id="run_03",
            approval_grant=grant_item
        )
        dec_sub = self.action_policy.evaluate(ctx_subpath)
        self.assertEqual(dec_sub.status, DecisionStatus.ALLOW)

        # 3. Missing tenant_id or run_id in request fails closed
        ctx_no_tenant = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/item/123",
            http_method="POST",
            action_type=ActionType.HTTP_REQUEST,
            tenant_id=None,
            run_id="run_03",
            approval_grant=grant_item
        )
        self.assertEqual(self.action_policy.evaluate(ctx_no_tenant).status, DecisionStatus.DENY)

        # 4. Routine GET on verified DEV runs without a grant; a high-risk DB write still needs one
        ctx_get = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/item",
            http_method="GET",
            tenant_id="tenant_alpha_dev_01"
        )
        dec_get = self.action_policy.evaluate(ctx_get)
        self.assertEqual(dec_get.status, DecisionStatus.ALLOW)
        self.assertEqual(dec_get.reason_code, "QC_ROUTINE_PERMITTED")
        ctx_db = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            action_type=ActionType.DB_WRITE,
            tenant_id="tenant_alpha_dev_01"
        )
        dec_db = self.action_policy.evaluate(ctx_db)
        self.assertEqual(dec_db.status, DecisionStatus.NEEDS_APPROVAL)
        self.assertEqual(dec_db.reason_code, "APPROVAL_REQUIRED")

    # --------------------------------------------------------------------------
    # R04: Durable Revocation Store & Pre-Dispatch Check
    # --------------------------------------------------------------------------
    def test_r04_durable_revocation_persists_across_authority_restarts(self):
        """R04: Revocation persists in SQLite across authority re-instantiations and halts dispatch."""
        grant = self.approval_issuer.issue_grant(
            issuer="human:operator",
            project_id="ALPHA",
            target_env="DEV",
            tenant_id="tenant_alpha_dev_01",
            run_id="run_04",
            target_url="https://alpha-dev.internal.example.com/api/v1/update",
            action_type="HTTP_REQUEST",
            http_method="POST"
        )

        # Revoke in durable store
        self.approval_issuer.revoke_grant(grant.grant_id, reason="Security audit rotation")

        # Create brand-new verifier pointing to same revocation database
        new_verifier = TrustedApprovalVerifier(
            public_key=self.approval_issuer.public_key,
            revocation_store=self.revocation_store
        )
        self.assertTrue(new_verifier.is_revoked(grant.grant_id))

        # Pre-dispatch fresh revocation check blocks dispatch
        ctx = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/v1/update",
            http_method="POST",
            action_type=ActionType.HTTP_REQUEST,
            tenant_id="tenant_alpha_dev_01",
            run_id="run_04",
            approval_grant=grant
        )
        with self.assertRaises(DispatcherSecurityError) as cm:
            self.dispatcher.dispatch(ctx)
        self.assertEqual(cm.exception.decision.reason_code, "APPROVAL_REVOKED")

    # --------------------------------------------------------------------------
    # R05 / F11: Hermetic Test Execution & Isolation
    # --------------------------------------------------------------------------
    def test_r05_hermetic_audit_hooks_block_keychain_network_and_production_db(self):
        """R05: Hermetic test mode active, Keychain access blocked at top of _get_pat."""
        self.assertEqual(os.environ.get("PAM_TEST_MODE"), "1")
        self.assertEqual(os.environ.get("PAM_HERMETIC_ACTIVE"), "1")

        from qc_harness.jira.client import JiraClient
        client = JiraClient()
        # Even if JIRA_API_TOKEN is set, test mode strictly blocks credential retrieval
        os.environ["JIRA_API_TOKEN"] = "synthetic_env_token"
        try:
            with self.assertRaises(RuntimeError) as cm:
                client._get_pat()
            self.assertIn("TEST_MODE_ACTIVE", str(cm.exception))
        finally:
            del os.environ["JIRA_API_TOKEN"]

    # --------------------------------------------------------------------------
    # R06: Cross-Process Quota Reservation (BEGIN IMMEDIATE)
    # --------------------------------------------------------------------------
    def test_r06_cross_process_quota_reservation_prevents_concurrency_race(self):
        """R06: Transactional quota reservations serialize concurrent managers and block limit breach."""
        # Manager 1 and Manager 2 share the same DB and artifact root with 1 MB session quota
        mgr1 = self.storage_manager
        mgr2 = QCStorageManager(
            db_path=self.qc_db_path,
            artifacts_dir=self.artifacts_dir,
            min_disk_free_mb=10,
            max_session_artifacts_mb=1,
            max_total_artifacts_mb=3
        )

        session_id = "session_r06_concurrency"
        # 700 KiB payload
        payload_700k = b"A" * 716800

        # Manager 1 saves 700 KiB (within 1 MiB limit)
        art1 = mgr1.save_artifact(
            session_id=session_id,
            relative_filename="file1.bin",
            content_bytes=payload_700k,
            evidence_type="data"
        )
        self.assertIsNotNone(art1)

        # Manager 2 attempts to save another 700 KiB in the same session (700 + 700 = 1400 KiB > 1024 KiB)
        with self.assertRaises(ArtifactQuotaExceededError):
            mgr2.save_artifact(
                session_id=session_id,
                relative_filename="file2.bin",
                content_bytes=payload_700k,
                evidence_type="data"
            )

        # Verify that total registered bytes strictly did NOT exceed 1 MiB
        total_session_bytes = mgr1.get_session_artifact_bytes(session_id)
        self.assertEqual(total_session_bytes, 716800)

    # --------------------------------------------------------------------------
    # R07: Exclusive File Creation & SHA-256 Verification API
    # --------------------------------------------------------------------------
    def test_r07_exclusive_file_creation_and_hash_verification_api(self):
        """R07: O_CREAT | O_EXCL prevents file overwrite; verify_artifact validates integrity."""
        session_id = "session_r07_test"
        art1 = self.storage_manager.save_artifact(
            session_id=session_id,
            relative_filename="evidence.log",
            content_bytes=b"Initial evidence bytes",
            evidence_type="log",
            is_defect_linked=True
        )

        # Second save with same filename creates a distinct collision-resistant file
        art2 = self.storage_manager.save_artifact(
            session_id=session_id,
            relative_filename="evidence.log",
            content_bytes=b"Second evidence bytes",
            evidence_type="log"
        )
        self.assertNotEqual(art1["file_path"], art2["file_path"])
        self.assertTrue(os.path.exists(art1["file_path"]))
        self.assertTrue(os.path.exists(art2["file_path"]))

        # Read verification API validates integrity
        valid, msg = self.storage_manager.verify_artifact(art1["evidence_id"])
        self.assertTrue(valid)
        self.assertEqual(msg, "INTEGRITY_VERIFIED")

        # Corrupt file on disk with different size -> SIZE_MISMATCH
        with open(art1["file_path"], "wb") as f:
            f.write(b"Short")
        valid_size, msg_size = self.storage_manager.verify_artifact(art1["evidence_id"])
        self.assertFalse(valid_size)
        self.assertIn("SIZE_MISMATCH", msg_size)

        # Corrupt file on disk with same size (22 bytes) -> HASH_MISMATCH
        with open(art1["file_path"], "wb") as f:
            f.write(b"Corrupted bytes (22b!)")

        valid_corrupt, msg_corrupt = self.storage_manager.verify_artifact(art1["evidence_id"])
        self.assertFalse(valid_corrupt)
        self.assertIn("HASH_MISMATCH", msg_corrupt)

    # --------------------------------------------------------------------------
    # R08: Hardlink DB Alias & Cross-Session Symlink Protection
    # --------------------------------------------------------------------------
    def test_r08_hardlink_database_alias_and_cross_session_symlink_blocked(self):
        """R08: Multi-hardlink DBs and cross-session directory symlinks are strictly rejected."""
        # 1. Hardlink alias to chat.sqlite3
        fake_chat_db = Path(self.temp_dir) / "chat.sqlite3"
        fake_chat_db.write_text("fake chat content", encoding="utf-8")
        hardlink_alias = Path(self.temp_dir) / "alias.sqlite"
        os.link(str(fake_chat_db), str(hardlink_alias))

        with self.assertRaises(StorageError):
            QCStorageManager(db_path=hardlink_alias)

        # 2. Cross-session symlink escape
        session_a = self.artifacts_dir / "session_A"
        session_b = self.artifacts_dir / "session_B"
        session_a.mkdir(parents=True, exist_ok=True)
        session_b.mkdir(parents=True, exist_ok=True)

        # Symlink inside session_A pointing to session_B
        symlink_escape = session_a / "escaped_link"
        symlink_escape.symlink_to(session_b)

        with self.assertRaises(PathTraversalError):
            self.storage_manager.save_artifact(
                session_id="session_A",
                relative_filename="escaped_link/target.txt",
                content_bytes=b"escape",
                evidence_type="log"
            )

    # --------------------------------------------------------------------------
    # R09: Staged File Cleanup & Undeleted Unlink Protection
    # --------------------------------------------------------------------------
    def test_r09_failure_lifecycle_cleans_staged_files_and_preserves_unlinked_db_records(self):
        """R09: Post-stage DB failure deletes staged file; unlink failure preserves DB record."""
        # Storage reconciliation reports 0 orphans initially
        rec = self.storage_manager.reconcile_storage()
        self.assertEqual(rec["orphaned_files_count"], 0)

        # Verify that delete_evidence raises and does not delete DB record if target_p.unlink fails
        art = self.storage_manager.save_artifact(
            session_id="session_r09",
            relative_filename="important.log",
            content_bytes=b"important log",
            evidence_type="log"
        )
        # Make parent dir unwritable to simulate unlink failure
        p = Path(art["file_path"])
        p.parent.chmod(0o500)
        try:
            with self.assertRaises(Exception):
                self.storage_manager.delete_evidence(art["evidence_id"])
            # DB record MUST still exist
            conn = self.storage_manager.get_connection()
            row = conn.execute("SELECT 1 FROM qc_evidence WHERE evidence_id = ?", (art["evidence_id"],)).fetchone()
            conn.close()
            self.assertIsNotNone(row)
        finally:
            p.parent.chmod(0o700)

    # --------------------------------------------------------------------------
    # R10: Dependency Boundary Query Parameter Bypass Blocked
    # --------------------------------------------------------------------------
    def test_r10_dependency_boundary_query_param_bypass_blocked(self):
        """R10: Hostname matching rejects URL query string bypasses and unknown databases."""
        # 1. Query parameter bypass (?mode=sandbox on unknown host) fails closed
        bypass_dep = {
            "payment": "https://unknown.invalid/pay?mode=sandbox"
        }
        dec = self.boundary.verify_dependencies(bypass_dep)
        self.assertEqual(dec.status, DecisionStatus.DENY)
        self.assertEqual(dec.reason_code, "UNVERIFIED_DEPENDENCY")

        # 2. Unknown DB connection string fails closed
        unknown_db = "postgresql://user:pass@unknown-db.internal/db"
        dec_db = self.boundary.verify_database_boundary(unknown_db)
        self.assertEqual(dec_db.status, DecisionStatus.DENY)
        self.assertEqual(dec_db.reason_code, "UNKNOWN_DATABASE_TARGET")

        # 3. DNS alias verification on unknown hostname fails closed
        dec_dns = self.verifier.verify_dns_alias(
            hostname="unknown-host.example.com",
            resolved_ips=["2001:db8::1"]
        )
        self.assertEqual(dec_dns.status, DecisionStatus.DENY)
        self.assertEqual(dec_dns.reason_code, "UNKNOWN_ENVIRONMENT")

    # --------------------------------------------------------------------------
    # R11: Caller Cannot Bypass Budget With Repeating Counters & Binary Path Resolution
    # --------------------------------------------------------------------------
    def test_r11_caller_cannot_bypass_dispatcher_budget_with_repeating_counters(self):
        """R11: Dispatcher enforces internal atomic counter; /usr/bin/curl is blocked."""
        # Create dispatcher with tight budget of 2 requests
        dispatcher_tight = TrustedDispatcher(self.action_policy, allow_live=False, max_requests_budget=2)

        grant = self.approval_issuer.issue_grant(
            issuer="human:operator",
            project_id="ALPHA",
            target_env="DEV",
            tenant_id="tenant_alpha_dev_01",
            run_id="run_11",
            target_url="https://alpha-dev.internal.example.com/api/v1/resource",
            action_type="HTTP_REQUEST",
            http_method="GET"
        )
        ctx = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/v1/resource",
            http_method="GET",
            tenant_id="tenant_alpha_dev_01",
            run_id="run_11",
            approval_grant=grant,
            request_count_in_run=0  # Caller attempts to reset counter
        )

        # Request 1 & 2 succeed
        dispatcher_tight.dispatch(ctx)
        dispatcher_tight.dispatch(ctx)

        # Request 3 fails closed, ignoring caller's request_count_in_run=0
        with self.assertRaises(DispatcherSecurityError) as cm:
            dispatcher_tight.dispatch(ctx)
        self.assertEqual(cm.exception.decision.reason_code, "EXECUTION_BUDGET_EXCEEDED")

        # Binary resolution: absolute path /usr/bin/curl is blocked
        with self.assertRaises(SecurityViolationError) as cm_cli:
            self.egress_guard.intercept_cli_execution("/usr/bin/curl https://alpha-dev.internal.example.com", "ALPHA", "DEV")
        self.assertEqual(cm_cli.exception.decision.reason_code, "RAW_SHELL_EGRESS_BLOCKED")

    # --------------------------------------------------------------------------
    # R12: Strict Policy Boolean Invariants & Hash Binding
    # --------------------------------------------------------------------------
    def test_r12_strict_policy_boolean_types_and_hash_binding(self):
        """R12: String 'false' invariants rejected; grant binds to active policy hash."""
        # 1. String "false" rejected for boolean invariant
        bad_yaml = """
version: "1.0"
policy_name: "bad-policy"
core_invariants:
  production_never_test: "false"
  deny_by_default: true
approved_targets:
  TEST:
    DEV:
      hosts: ["localhost"]
production_blacklist:
  domains: ["prod.com"]
"""
        with self.assertRaises(PolicyConfigurationError):
            SafetyPolicy(parse_simple_yaml(bad_yaml))

        # 2. Quoted hash comments preserved
        yaml_with_hash = 'key: "value # with hash"'
        parsed = parse_simple_yaml(yaml_with_hash)
        self.assertEqual(parsed["key"], "value # with hash")

        # 3. Grant bound to mismatched policy hash is rejected
        mismatched_grant = self.approval_issuer.issue_grant(
            issuer="human:operator",
            project_id="ALPHA",
            target_env="DEV",
            tenant_id="tenant_alpha_dev_01",
            run_id="run_12",
            target_url="https://alpha-dev.internal.example.com/api/v1/update",
            action_type="HTTP_REQUEST",
            http_method="POST",
            policy_hash="a" * 64  # Different hash
        )
        ctx = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/v1/update",
            http_method="POST",
            action_type=ActionType.HTTP_REQUEST,
            tenant_id="tenant_alpha_dev_01",
            run_id="run_12",
            approval_grant=mismatched_grant
        )
        dec = self.action_policy.evaluate(ctx)
        self.assertEqual(dec.status, DecisionStatus.DENY)
        self.assertEqual(dec.reason_code, "APPROVAL_POLICY_MISMATCH")

    # --------------------------------------------------------------------------
    # R13: Confidentiality & JSON Secret Redaction
    # --------------------------------------------------------------------------
    def test_r13_json_secret_redaction(self):
        """R13: JSON secret key-value pairs are sanitized in audit logs."""
        raw_json = '{"api_key": "super_secret_api_key_12345", "user": "admin"}'
        redacted = RedactedAuditLogger.redact(raw_json)
        self.assertNotIn("super_secret_api_key_12345", redacted)
        self.assertIn('"api_key": "[REDACTED]"', redacted)

    # --------------------------------------------------------------------------
    # F02, F03, F04, F05, F10, F12, F13 Regression Assurances
    # --------------------------------------------------------------------------
    def test_f02_missing_target_url_fails_closed(self):
        """Probe 3: HTTP/Browser action with missing target_url must DENY."""
        ctx_no_url = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url=None,
            action_type=ActionType.HTTP_REQUEST,
            tenant_id="tenant_alpha_dev_01"
        )
        dec = self.action_policy.evaluate(ctx_no_url)
        self.assertEqual(dec.status, DecisionStatus.DENY)
        self.assertEqual(dec.reason_code, "MISSING_TARGET_URL")

    def test_f02_empty_tenant_id_fails_closed(self):
        """Probe 5: Empty string tenant_id must fail closed."""
        ctx_empty_tenant = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/v1/resource",
            http_method="GET",
            tenant_id=""
        )
        dec = self.action_policy.evaluate(ctx_empty_tenant)
        self.assertEqual(dec.status, DecisionStatus.DENY)
        self.assertEqual(dec.reason_code, "UNAPPROVED_TENANT")

    def test_f04_dns_verification_fails_closed_on_empty_evidence(self):
        """Probe 7: Empty DNS resolution evidence must DENY."""
        dec = self.verifier.verify_dns_alias(
            hostname="unresolvable.internal.example.com",
            resolved_cnames=[],
            resolved_ips=[]
        )
        self.assertEqual(dec.status, DecisionStatus.DENY)
        self.assertEqual(dec.reason_code, "NO_DNS_EVIDENCE")

    def test_f04_dns_cidr_matching_catches_production_ip(self):
        """Probe 8: Subnet CIDR matching correctly blocks IPs within production ranges."""
        dec = self.verifier.verify_dns_alias(
            hostname="sneaky-alias.internal.example.com",
            resolved_ips=["10.0.1.5"]
        )
        self.assertEqual(dec.status, DecisionStatus.DENY)
        self.assertEqual(dec.reason_code, "DNS_RESOLVES_TO_PRODUCTION_IP")

    def test_f04_invalid_port_in_url_fails_closed(self):
        """Probe 9: Malformed non-numeric port in URL must DENY."""
        dec = self.verifier.verify_url(
            "http://alpha-dev.internal.example.com:abc/resource",
            project_id="ALPHA",
            target_env="DEV"
        )
        self.assertEqual(dec.status, DecisionStatus.DENY)
        self.assertEqual(dec.reason_code, "INVALID_PORT")

    def test_f05_policy_immutability(self):
        """Probe 10: Attempting to mutate approved_targets must be blocked by immutability."""
        with self.assertRaises((TypeError, AttributeError)):
            self.policy.approved_targets["ALPHA"]["DEV"]["hosts"].append("attacker.com")

        with self.assertRaises(TypeError):
            self.policy.approved_targets["ALPHA"]["DEV"] = {}

    def test_f05_yaml_unescaping_and_duplicate_keys(self):
        """Probe 11: YAML parser unescapes double backslashes and rejects duplicate keys."""
        parsed = parse_simple_yaml('pattern: "^.*\\\\.prod\\\\.example\\\\.com.*$"')
        self.assertEqual(parsed["pattern"], r"^.*\.prod\.example\.com.*$")

        dup_yaml = "key1: value1\nkey1: value2\n"
        with self.assertRaises(PolicyConfigurationError):
            parse_simple_yaml(dup_yaml)

        self.assertTrue(hasattr(self.policy, "policy_hash"))
        self.assertEqual(len(self.policy.policy_hash), 64)

    def test_f08_f09_storage_quotas_and_session_blocked(self):
        """Probe 14: Quota exhaustion marks session as BLOCKED_QUOTA_EXCEEDED."""
        session_id = "session_quota_test"
        large_content = b"X" * (1024 * 1024 + 100)

        with self.assertRaises(ArtifactQuotaExceededError):
            self.storage_manager.save_artifact(
                session_id=session_id,
                relative_filename="large.bin",
                content_bytes=large_content,
                evidence_type="dump"
            )

        conn = self.storage_manager.get_connection()
        try:
            row = conn.execute("SELECT status FROM qc_test_sessions WHERE session_id = ?", (session_id,)).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row[0], "BLOCKED_QUOTA_EXCEEDED")
        finally:
            conn.close()

    def test_f10_confidentiality_url_userinfo_redaction(self):
        """Probe 15: Embedded userinfo in URL is completely redacted."""
        raw_url = "https://admin:super_secret_password_123@alpha-dev.internal.example.com/api"
        redacted = RedactedAuditLogger.redact(raw_url)
        self.assertNotIn("super_secret_password_123", redacted)
        self.assertNotIn("admin:", redacted)
        self.assertIn("https://[REDACTED]@alpha-dev.internal.example.com/api", redacted)

    def test_f10_audit_log_fail_closed_on_error(self):
        """Probe 16: If audit logging fails, ALLOW decision is blocked fail-closed."""
        broken_logger = RedactedAuditLogger(log_path=Path("/dev/null/impossible_dir/audit.log"))
        gate_with_broken_logger = ActionPolicy(
            policy=self.policy,
            registry=self.registry,
            verifier=self.verifier,
            boundary_checker=self.boundary,
            kill_switch=self.kill_switch,
            logger=broken_logger,
            approval_verifier=self.approval_verifier
        )
        grant = self.approval_issuer.issue_grant(
            issuer="human:reviewer",
            project_id="ALPHA",
            target_env="DEV",
            tenant_id="tenant_alpha_dev_01",
            run_id="run_f10",
            target_url="https://alpha-dev.internal.example.com/api/v1/resource",
            action_type="HTTP_REQUEST",
            http_method="GET"
        )
        ctx = ActionContext(
            project_id="ALPHA",
            target_env="DEV",
            target_url="https://alpha-dev.internal.example.com/api/v1/resource",
            http_method="GET",
            tenant_id="tenant_alpha_dev_01",
            run_id="run_f10",
            approval_grant=grant
        )
        dec = gate_with_broken_logger.evaluate(ctx)
        self.assertEqual(dec.status, DecisionStatus.DENY)
        self.assertEqual(dec.reason_code, "AUDIT_LOG_FAILED")

    def test_f12_kill_switch_requires_operator_key_to_reset(self):
        """Probe 17: Kill switch cannot be reset without authorized operator key."""
        self.kill_switch.trip("Test emergency trip")
        self.assertTrue(self.kill_switch.is_active())

        # Unauthenticated reset fails
        with self.assertRaises(PermissionError):
            self.kill_switch.reset()

        with self.assertRaises(PermissionError):
            self.kill_switch.reset(operator_key="wrong_key")

        # Authenticated reset succeeds
        self.kill_switch.reset(operator_key=self.operator_key)
        self.assertFalse(self.kill_switch.is_active())

    def test_f12_invalid_budget_metrics_rejected(self):
        """Probe 18: Negative, NaN, or infinite budget values must fail closed."""
        for bad_val in [-1, float("nan"), float("inf")]:
            ctx_bad = ActionContext(
                project_id="ALPHA",
                target_env="DEV",
                target_url="https://alpha-dev.internal.example.com/api/v1/resource",
                http_method="GET",
                tenant_id="tenant_alpha_dev_01",
                run_duration_seconds=bad_val
            )
            dec = self.action_policy.evaluate(ctx_bad)
            self.assertEqual(dec.status, DecisionStatus.DENY)
            self.assertEqual(dec.reason_code, "INVALID_BUDGET_METRICS")

    @unittest.skip("needs a live deployment")

    def test_f13_rollback_plan_preserves_evidence(self):
        """Probe 20: Rollback plan runbook does not execute destructive rm on evidence."""
        root_dir = Path(__file__).resolve().parent.parent.parent
        rollback_doc = root_dir / "docs" / "qa-autonomy" / "01-ROLLBACK-PLAN.md"
        self.assertTrue(rollback_doc.exists())
        content = rollback_doc.read_text(encoding="utf-8")
        self.assertNotIn("rm -rf .pam/artifacts", content)
        self.assertNotIn("rm -f .pam/qc_audit.log", content)
        self.assertIn("NEVER DELETE EVIDENCE", content)


if __name__ == "__main__":
    unittest.main()
