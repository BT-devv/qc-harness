"""
QC Storage Manager: Local filesystem and SQLite artifact storage for autonomous test evidence.
Implements transactional quota reservations, exclusive immutable file creation, and hardlink protections.
"""
from datetime import datetime, timezone, timedelta
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import threading
from typing import Optional, Dict, Any, List, Tuple
import uuid

from qc_harness.quality.storage.schema import QC_SCHEMA_SQL

DEFAULT_MIN_DISK_FREE_MB = 500
DEFAULT_MAX_SESSION_MB = 100
DEFAULT_MAX_TOTAL_MB = 5000
DEFAULT_RETENTION_DAYS = 14


class StorageError(RuntimeError):
    """Base exception for all QC storage and artifact operations."""


class StorageCapacityError(StorageError):
    """Raised when available disk space drops below the mandatory safety threshold."""


class ArtifactQuotaExceededError(StorageError):
    """Raised when an individual test session or global artifact storage quota is exceeded."""


class PathTraversalError(StorageError):
    """Raised when an artifact filename or path attempts to traverse outside authorized directories."""


class EvidenceProtectedError(StorageError):
    """Raised when attempting to delete or overwrite evidence linked to an active defect."""


class StorageUnavailableError(StorageError):
    """Raised when the SQLite database is unavailable, locked, or inaccessible."""


class QCStorageManager:
    """
    Manages local SQLite metadata and artifact directory structure for autonomous QC runs.
    Enforces cross-process atomic quota reservations (R06), exclusive immutable creation (R07),
    hardlink alias detection (R08), lifecycle failure cleanups (R09), and path identity preservation (S10).
    """

    FORBIDDEN_DB_NAMES = {"chat.sqlite3", "knowledge.sqlite3"}
    SESSION_ID_PATTERN = re.compile(r"^[a-zA-Z0-9_\-]{3,64}$")
    FILENAME_PATTERN = re.compile(r"^[a-zA-Z0-9_\-\.\/]+$")

    def __init__(
        self,
        db_path: Path,
        artifacts_dir: Optional[Path] = None,
        min_disk_free_mb: int = DEFAULT_MIN_DISK_FREE_MB,
        max_session_artifacts_mb: float = DEFAULT_MAX_SESSION_MB,
        max_total_artifacts_mb: float = DEFAULT_MAX_TOTAL_MB,
        normal_retention_days: int = DEFAULT_RETENTION_DAYS,
        protected_retention_days: int = -1  # Indefinite
    ):
        self._db_path = Path(db_path).resolve()
        self._artifacts_dir = Path(artifacts_dir or self._db_path.parent / "artifacts").resolve()
        self._min_disk_free_mb = min_disk_free_mb
        self._max_session_artifacts_mb = max_session_artifacts_mb
        self._max_total_artifacts_mb = max_total_artifacts_mb
        self._normal_retention_days = normal_retention_days
        self._protected_retention_days = protected_retention_days

        self._lock = threading.Lock()
        self._initialized = False

        self._validate_db_identity()

    def _validate_db_identity(self) -> None:
        """Validate database file identity, checking for symlinks, hardlink aliases, and foreign schemas (R08, S06)."""
        if self._db_path.name in self.FORBIDDEN_DB_NAMES:
            raise StorageError(
                f"FORBIDDEN_DB_PATH: QC Storage Manager cannot bind to '{self._db_path.name}'. "
                f"Existing Pam production databases are strictly protected."
            )

        if self._db_path.is_symlink():
            raise StorageError("FORBIDDEN_DB_PATH: QC database path cannot be a symlink.")

        # Hardlink alias detection (R08): Prevent mutating protected databases via alias inodes
        if self._db_path.is_file():
            st = self._db_path.stat()
            if st.st_nlink > 1:
                # Check against all known protected DBs in the parent directory and root
                for forbidden in self.FORBIDDEN_DB_NAMES:
                    for parent_cand in (self._db_path.parent, self._db_path.parent.parent):
                        forbidden_p = parent_cand / forbidden
                        if forbidden_p.exists():
                            f_st = forbidden_p.stat()
                            if (st.st_dev, st.st_ino) == (f_st.st_dev, f_st.st_ino):
                                raise StorageError(
                                    f"FORBIDDEN_DB_PATH: QC database path is a hardlink alias to '{forbidden}'."
                                )
                raise StorageError(
                    "HARDLINK_ALIAS_DETECTED: QC database path has multiple hardlinks (st_nlink > 1). Binding forbidden."
                )

    @property
    def db_path(self) -> Path:
        return self._db_path

    @property
    def artifacts_dir(self) -> Path:
        return self._artifacts_dir

    def validate_session_id(self, session_id: str) -> str:
        """Validate session_id syntax BEFORE any filesystem operations (F07)."""
        if not session_id or not isinstance(session_id, str):
            raise PathTraversalError("INVALID_SESSION_ID: Session ID cannot be empty.")
        clean_id = session_id.strip()
        if ".." in clean_id or "/" in clean_id or "\\" in clean_id:
            raise PathTraversalError(
                f"PATH_TRAVERSAL_DETECTED: Path separator sequence detected in session_id '{session_id}'."
            )
        if not self.SESSION_ID_PATTERN.match(clean_id):
            raise PathTraversalError(
                f"PATH_TRAVERSAL_DETECTED: Session ID '{clean_id}' contains invalid characters. "
                f"Must match ^[a-zA-Z0-9_\\-]{{3,64}}$."
            )
        return clean_id

    def validate_filename(self, filename: str) -> str:
        """Validate artifact relative filename syntax (F07)."""
        if not filename or not isinstance(filename, str):
            raise PathTraversalError("INVALID_FILENAME: Artifact filename cannot be empty.")
        clean_name = filename.strip()
        if clean_name.startswith("/") or clean_name.startswith("\\") or ".." in clean_name:
            raise PathTraversalError(
                f"PATH_TRAVERSAL_DETECTED: Absolute or traversal filename '{clean_name}' forbidden."
            )
        if not self.FILENAME_PATTERN.match(clean_name):
            raise PathTraversalError(
                f"PATH_TRAVERSAL_DETECTED: Filename '{clean_name}' contains forbidden characters."
            )
        return clean_name

    def initialize(self) -> None:
        """Create database tables and artifact directories with restricted permissions (0700)."""
        with self._lock:
            self._artifacts_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            self._db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)

            conn = self.get_connection()
            try:
                conn.executescript(QC_SCHEMA_SQL)
                conn.commit()
                self._initialized = True
            finally:
                conn.close()

    def get_connection(self, timeout: float = 10.0) -> sqlite3.Connection:
        """Acquire a managed SQLite connection with WAL mode, hardlink check, and schema integrity validation (S06)."""
        self._validate_db_identity()
        try:
            self._db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self._db_path), timeout=timeout)
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
            conn.execute("PRAGMA foreign_keys = ON")

            # Enforce 0600 on DB and auxiliary journal files (F10)
            for suffix in ("", "-wal", "-shm"):
                aux_path = Path(f"{self._db_path}{suffix}")
                if aux_path.exists():
                    try:
                        aux_path.chmod(0o600)
                    except Exception:
                        pass

            # S06: Schema sentinel check (rejects foreign databases substituted into path)
            foreign_tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT IN "
                "('qc_evidence', 'qc_test_sessions', 'qc_test_steps', 'qc_retention_rules', "
                "'qc_storage_metrics', 'qc_quota_reservations', 'sqlite_sequence', "
                "'qc_revoked_grants', 'qc_consumed_grants')"
            ).fetchall()
            if foreign_tables:
                conn.close()
                raise StorageError(
                    f"UNEXPECTED_DATABASE_SCHEMA: Database contains unapproved foreign tables: {[t[0] for t in foreign_tables]}. Binding forbidden."
                )

            return conn
        except sqlite3.OperationalError as e:
            raise StorageUnavailableError(f"QC_DATABASE_LOCKED: {e}") from e

    def check_disk_capacity(self) -> None:
        """Verify that filesystem free space meets minimum safety threshold across DB and artifact roots (F09)."""
        checked_roots = set()
        for target_dir in (self._db_path.parent, self._artifacts_dir):
            root_path = target_dir
            while not root_path.exists() and root_path != root_path.parent:
                root_path = root_path.parent

            canon_root = str(root_path.resolve())
            if canon_root in checked_roots:
                continue
            checked_roots.add(canon_root)

            try:
                stat = os.statvfs(canon_root)
                free_mb = (stat.f_bavail * stat.f_frsize) / (1024 * 1024)
                if free_mb < self._min_disk_free_mb:
                    raise StorageCapacityError(
                        f"DISK_CAPACITY_EXHAUSTED: Available disk space on '{canon_root}' ({free_mb:.1f} MB) "
                        f"is below the mandatory minimum threshold of {self._min_disk_free_mb} MB."
                    )
            except OSError as e:
                raise StorageError(f"DISK_STAT_FAILED: Unable to statvfs on '{canon_root}': {e}") from e

    def validate_session_dir(self, session_id: str) -> Path:
        """
        Validate and resolve session directory sandbox.
        Rejects directory symlinks and path traversal attempts escaping artifacts_dir (R08).
        """
        clean_session_id = self.validate_session_id(session_id)
        session_dir = self._artifacts_dir / clean_session_id

        # Rejection of symlinks pointing session directory elsewhere (R08)
        if session_dir.is_symlink():
            raise PathTraversalError(
                f"PATH_TRAVERSAL_DETECTED: Session directory '{clean_session_id}' is a symlink. Cross-session alias forbidden."
            )

        resolved_sandbox = self._artifacts_dir.resolve()
        resolved_session = session_dir.resolve()

        try:
            resolved_session.relative_to(resolved_sandbox)
        except ValueError:
            raise PathTraversalError(
                f"PATH_TRAVERSAL_DETECTED: Session directory '{clean_session_id}' escapes artifact root '{resolved_sandbox}'."
            )

        return session_dir

    def validate_artifact_path(self, target_path: Path, session_id: Optional[str] = None) -> Path:
        """
        Validate that target_path strictly resolves within the session directory sandbox (F07, R08).
        """
        if session_id:
            sandbox_dir = self.validate_session_dir(session_id)
        else:
            sandbox_dir = self._artifacts_dir

        resolved_sandbox = sandbox_dir.resolve()
        resolved_target = Path(target_path).resolve()

        if str(resolved_target) == str(resolved_sandbox):
            return resolved_target

        try:
            resolved_target.relative_to(resolved_sandbox)
        except ValueError:
            raise PathTraversalError(
                f"PATH_TRAVERSAL_DETECTED: Target path '{target_path}' escapes artifact sandbox '{resolved_sandbox}'."
            )

        return resolved_target

    def get_session_artifact_bytes(self, session_id: str) -> int:
        """Calculate total artifact bytes registered for a given test session."""
        conn = self.get_connection()
        try:
            row = conn.execute(
                "SELECT COALESCE(SUM(file_size_bytes), 0) FROM qc_evidence WHERE session_id = ?",
                (session_id,)
            ).fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()

    def get_total_artifact_bytes(self) -> int:
        """Calculate global artifact bytes across all sessions (F09)."""
        conn = self.get_connection()
        try:
            row = conn.execute(
                "SELECT COALESCE(SUM(file_size_bytes), 0) FROM qc_evidence"
            ).fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()

    def _mark_session_blocked(self, session_id: str, status: str = "BLOCKED_QUOTA_EXCEEDED") -> None:
        """Transition session to blocked state when quotas are exceeded (F09, R13)."""
        now = datetime.now(timezone.utc).isoformat()
        try:
            conn = self.get_connection()
            try:
                conn.execute(
                    """
                    INSERT INTO qc_test_sessions (session_id, project_id, target_env, status, started_at)
                    VALUES (?, 'DEFAULT', 'DEV', ?, ?)
                    ON CONFLICT(session_id) DO UPDATE SET status = excluded.status
                    """,
                    (session_id, status, now)
                )
                conn.commit()
            finally:
                conn.close()
        except Exception:
            pass

    def _reserve_quota(self, session_id: str, file_len: int) -> str:
        """
        Execute BEGIN IMMEDIATE transaction to atomically reserve quota across all processes (R06, S04, S05).
        Accounts for committed bytes, actual disk bytes (including orphans), and all active reservations.
        """
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        expires = (now_dt + timedelta(minutes=5)).isoformat()
        res_id = f"res_{uuid.uuid4().hex}"

        # S05: Compute actual physical bytes on disk to account for staged/orphan files
        sess_dir = self._artifacts_dir / session_id
        disk_sess_bytes = 0
        if sess_dir.exists():
            disk_sess_bytes = sum(p.stat().st_size for p in sess_dir.rglob("*") if p.is_file())

        disk_glob_bytes = 0
        if self._artifacts_dir.exists():
            disk_glob_bytes = sum(p.stat().st_size for p in self._artifacts_dir.rglob("*") if p.is_file())

        conn = self.get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")

            # 1. Check Session Quota: max(committed, disk) + active reservations (S04: active reservations never dropped on clock alone)
            row_sess = conn.execute(
                """
                SELECT
                    (SELECT COALESCE(SUM(file_size_bytes), 0) FROM qc_evidence WHERE session_id = ?),
                    (SELECT COALESCE(SUM(reserved_bytes), 0) FROM qc_quota_reservations WHERE session_id = ? AND state = 'RESERVED')
                """,
                (session_id, session_id)
            ).fetchone()
            db_sess_committed = int(row_sess[0]) if row_sess else 0
            db_sess_reserved = int(row_sess[1]) if row_sess else 0
            current_sess_bytes = max(db_sess_committed, disk_sess_bytes) + db_sess_reserved

            max_sess_bytes = self._max_session_artifacts_mb * 1024 * 1024
            if (current_sess_bytes + file_len) > max_sess_bytes:
                conn.execute("ROLLBACK")
                self._mark_session_blocked(session_id, "BLOCKED_QUOTA_EXCEEDED")
                raise ArtifactQuotaExceededError(
                    f"ARTIFACT_QUOTA_EXCEEDED: Session '{session_id}' artifact usage "
                    f"({(current_sess_bytes + file_len) / (1024*1024):.2f} MB) exceeds quota ({self._max_session_artifacts_mb} MB)."
                )

            # 2. Check Global Quota: max(committed, disk) + active reservations
            row_glob = conn.execute(
                """
                SELECT
                    (SELECT COALESCE(SUM(file_size_bytes), 0) FROM qc_evidence),
                    (SELECT COALESCE(SUM(reserved_bytes), 0) FROM qc_quota_reservations WHERE state = 'RESERVED')
                """
            ).fetchone()
            db_glob_committed = int(row_glob[0]) if row_glob else 0
            db_glob_reserved = int(row_glob[1]) if row_glob else 0
            current_glob_bytes = max(db_glob_committed, disk_glob_bytes) + db_glob_reserved

            max_glob_bytes = self._max_total_artifacts_mb * 1024 * 1024
            if (current_glob_bytes + file_len) > max_glob_bytes:
                conn.execute("ROLLBACK")
                self._mark_session_blocked(session_id, "BLOCKED_GLOBAL_QUOTA_EXCEEDED")
                raise ArtifactQuotaExceededError(
                    f"GLOBAL_ARTIFACT_QUOTA_EXCEEDED: Total artifact storage "
                    f"({(current_glob_bytes + file_len) / (1024*1024):.2f} MB) exceeds global quota ({self._max_total_artifacts_mb} MB)."
                )

            # 3. Record atomic reservation
            conn.execute(
                """
                INSERT INTO qc_quota_reservations (
                    reservation_id, session_id, reserved_bytes, state, created_at, expires_at
                ) VALUES (?, ?, ?, 'RESERVED', ?, ?)
                """,
                (res_id, session_id, file_len, now, expires)
            )
            conn.commit()
            return res_id
        finally:
            conn.close()

    def _release_reservation(self, reservation_id: str, status: str = "FAILED") -> None:
        """Mark quota reservation as failed to release reserved bytes (R06, R09)."""
        try:
            conn = self.get_connection()
            try:
                conn.execute(
                    "UPDATE qc_quota_reservations SET state = ? WHERE reservation_id = ?",
                    (status, reservation_id)
                )
                conn.commit()
            finally:
                conn.close()
        except Exception:
            pass

    def _is_path_ever_committed(self, cand_path: Path) -> bool:
        """Check if cand_path has ever been recorded in qc_evidence (S10: prevents pathname identity reuse)."""
        if not self._db_path.exists():
            return False
        try:
            conn = self.get_connection()
            try:
                row = conn.execute(
                    "SELECT 1 FROM qc_evidence WHERE file_path = ?",
                    (str(cand_path),)
                ).fetchone()
                return bool(row)
            finally:
                conn.close()
        except Exception:
            return False

    def save_artifact(
        self,
        session_id: str,
        relative_filename: str,
        content_bytes: bytes,
        evidence_type: str = "general",
        is_defect_linked: bool = False,
        jira_key: Optional[str] = None,
        step_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Save artifact bytes with transactional quota reservation, exclusive file creation (O_CREAT | O_EXCL),
        and rollback on DB/write failure (R06, R07, R09, S04, S05, S09, S10).
        """
        clean_session_id = self.validate_session_id(session_id)
        clean_filename = self.validate_filename(relative_filename)
        session_dir = self.validate_session_dir(clean_session_id)

        file_len = len(content_bytes)
        digest = hashlib.sha256(content_bytes).hexdigest()

        # 1. Enforce minimum disk free space
        self.check_disk_capacity()

        # 2. Acquire atomic quota reservation
        reservation_id = self._reserve_quota(clean_session_id, file_len)

        # 3. Create file exclusively (O_CREAT | O_EXCL) with nonce collision retry loop
        with self._lock:
            final_path = None
            fd = None

            p_rel = Path(clean_filename)
            stem = p_rel.stem
            suffix = p_rel.suffix
            rel_parent = p_rel.parent

            for attempt in range(20):
                if attempt == 0:
                    cand_name = p_rel.name
                else:
                    cand_name = f"{stem}_{uuid.uuid4().hex[:8]}_{attempt}{suffix}"

                cand_path = session_dir / rel_parent / cand_name

                # S10: Never reuse a path that was ever committed in qc_evidence
                if self._is_path_ever_committed(cand_path):
                    continue

                try:
                    cand_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    self.validate_artifact_path(cand_path, session_id=clean_session_id)
                    fd = os.open(str(cand_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                    final_path = cand_path
                    break
                except FileExistsError:
                    continue

            if fd is None or final_path is None:
                self._release_reservation(reservation_id, status="FAILED")
                raise StorageError("FILE_CREATION_FAILED: Unable to create unique non-colliding artifact file.")

            # 4. Write content bytes securely (S09: proper descriptor ownership without EBADF)
            f = os.fdopen(fd, "wb")
            fd = None  # f now owns the file descriptor!
            try:
                f.write(content_bytes)
                f.flush()
                f.close()
                final_path.chmod(0o600)
            except Exception:
                try:
                    f.close()
                except Exception:
                    pass
                if final_path and final_path.exists():
                    try:
                        final_path.unlink()
                    except Exception:
                        pass
                self._release_reservation(reservation_id, status="FAILED")
                self._mark_session_blocked(clean_session_id, "BLOCKED_WRITE_FAILED")
                raise

            # 5. Database record with defect link monotonicity and commit capacity verification (S04, R07, R09)
            evidence_id = f"ev_{clean_session_id}_{uuid.uuid4().hex[:8]}_{digest[:16]}"
            now = datetime.now(timezone.utc).isoformat()

            try:
                conn = self.get_connection()
                try:
                    conn.execute("BEGIN IMMEDIATE")

                    # S04: Verify reservation is still in active RESERVED state
                    res_row = conn.execute(
                        "SELECT state FROM qc_quota_reservations WHERE reservation_id = ?",
                        (reservation_id,)
                    ).fetchone()
                    if not res_row or res_row[0] != "RESERVED":
                        conn.execute("ROLLBACK")
                        if final_path and final_path.exists():
                            try:
                                final_path.unlink()
                            except Exception:
                                pass
                        raise ArtifactQuotaExceededError("RESERVATION_LOST: Quota reservation was expired, fenced, or reclaimed.")

                    # S04: Commit-time capacity re-check
                    row_committed = conn.execute(
                        "SELECT COALESCE(SUM(file_size_bytes), 0) FROM qc_evidence WHERE session_id = ?",
                        (clean_session_id,)
                    ).fetchone()
                    committed_now = int(row_committed[0]) if row_committed else 0
                    if (committed_now + file_len) > (self._max_session_artifacts_mb * 1024 * 1024):
                        conn.execute("ROLLBACK")
                        if final_path and final_path.exists():
                            try:
                                final_path.unlink()
                            except Exception:
                                pass
                        self._release_reservation(reservation_id, status="FAILED")
                        self._mark_session_blocked(clean_session_id, "BLOCKED_QUOTA_EXCEEDED")
                        raise ArtifactQuotaExceededError("ARTIFACT_QUOTA_EXCEEDED: Session quota exceeded at commit boundary.")

                    # Monotonic defect link check
                    existing = conn.execute(
                        "SELECT is_defect_linked FROM qc_evidence WHERE file_path = ?",
                        (str(final_path),)
                    ).fetchone()
                    effective_defect = 1 if (is_defect_linked or (existing and existing[0])) else 0

                    conn.execute(
                        """
                        INSERT OR IGNORE INTO qc_test_sessions (
                            session_id, project_id, target_env, status, started_at
                        ) VALUES (?, 'DEFAULT', 'DEV', 'RUNNING', ?)
                        """,
                        (clean_session_id, now)
                    )
                    conn.execute(
                        """
                        INSERT INTO qc_evidence (
                            evidence_id, session_id, step_id, evidence_type, file_path,
                            file_size_bytes, sha256_digest, is_defect_linked, jira_key, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            evidence_id, clean_session_id, step_id, evidence_type,
                            str(final_path), file_len, digest,
                            effective_defect, jira_key, now
                        )
                    )
                    # Transition reservation to COMMITTED
                    conn.execute(
                        "UPDATE qc_quota_reservations SET state = 'COMMITTED' WHERE reservation_id = ?",
                        (reservation_id,)
                    )
                    conn.commit()
                finally:
                    conn.close()
            except Exception:
                # Rollback staged file from disk if database commit or connection fails (R09)
                if final_path and final_path.exists():
                    try:
                        final_path.unlink()
                    except Exception:
                        pass
                self._release_reservation(reservation_id, status="FAILED")
                raise

            return {
                "evidence_id": evidence_id,
                "session_id": clean_session_id,
                "file_path": str(final_path),
                "file_size_bytes": file_len,
                "sha256_digest": digest,
                "is_defect_linked": bool(effective_defect)
            }

    def verify_artifact(self, evidence_id: str) -> Tuple[bool, str]:
        """
        Verify the cryptographic SHA-256 integrity of stored artifact bytes (R07).
        Returns (is_valid, reason).
        """
        conn = self.get_connection()
        try:
            row = conn.execute(
                "SELECT file_path, sha256_digest, file_size_bytes FROM qc_evidence WHERE evidence_id = ?",
                (evidence_id,)
            ).fetchone()
            if not row:
                return False, f"EVIDENCE_NOT_FOUND: Record '{evidence_id}' does not exist."
            file_path, expected_digest, expected_size = row
            p = Path(file_path)
            if not p.exists():
                return False, f"FILE_MISSING: Artifact file '{file_path}' does not exist on disk."
            content = p.read_bytes()
            if len(content) != expected_size:
                return False, f"SIZE_MISMATCH: Stored size {len(content)} != expected {expected_size}."
            actual_digest = hashlib.sha256(content).hexdigest()
            if actual_digest.lower() != expected_digest.lower():
                return False, f"HASH_MISMATCH: Computed {actual_digest[:16]} != expected {expected_digest[:16]}"
            return True, "INTEGRITY_VERIFIED"
        finally:
            conn.close()

    def get_artifact_content(self, evidence_id: str) -> bytes:
        """
        Retrieve artifact bytes with mandatory cryptographic SHA-256 verification (R07, S10).
        Raises StorageError if file is corrupted, tampered, or missing.
        """
        valid, msg = self.verify_artifact(evidence_id)
        if not valid:
            raise StorageError(f"ARTIFACT_INTEGRITY_COMPROMISED: {msg}")
        conn = self.get_connection()
        try:
            row = conn.execute("SELECT file_path FROM qc_evidence WHERE evidence_id = ?", (evidence_id,)).fetchone()
            if not row or not row[0]:
                raise StorageError(f"EVIDENCE_NOT_FOUND: Record '{evidence_id}' missing.")
            return Path(row[0]).read_bytes()
        finally:
            conn.close()

    def delete_evidence(self, evidence_id: str, force: bool = False) -> None:
        """
        Delete an evidence item and its registered metadata.
        Unconditionally REFUSES to delete if is_defect_linked is True (F06).
        Does NOT delete DB record if filesystem unlink fails (R09).
        """
        with self._lock:
            conn = self.get_connection()
            try:
                row = conn.execute(
                    "SELECT file_path, is_defect_linked FROM qc_evidence WHERE evidence_id = ?",
                    (evidence_id,)
                ).fetchone()

                if not row:
                    return

                file_path, is_defect_linked = row
                if is_defect_linked:
                    raise EvidenceProtectedError(
                        f"PROTECTED_EVIDENCE: Cannot delete evidence '{evidence_id}' linked to active defect. Retention is mandatory."
                    )

                # Attempt filesystem unlink first; if it fails, DO NOT delete DB record (R09)
                if file_path and os.path.exists(file_path):
                    p = Path(file_path)
                    self.validate_artifact_path(p)
                    try:
                        p.unlink()
                    except Exception as e:
                        raise StorageError(f"UNLINK_FAILED: Unable to delete file '{file_path}' from filesystem: {e}") from e

                # Remove DB record only after unlink succeeded
                conn.execute("DELETE FROM qc_evidence WHERE evidence_id = ?", (evidence_id,))
                conn.commit()
            finally:
                conn.close()

    def reconcile_storage(self) -> Dict[str, Any]:
        """
        Reconcile storage state: clean unlinked orphan files, fail stale reservations,
        and ensure filesystem accounting matches database state (R13, S05).
        """
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            conn = self.get_connection()
            try:
                # Expire stale reservations
                res = conn.execute(
                    "UPDATE qc_quota_reservations SET state = 'FAILED' WHERE state = 'RESERVED' AND expires_at <= ?",
                    (now,)
                )
                expired_count = res.rowcount
                conn.commit()

                # Gather registered files
                rows = conn.execute("SELECT file_path FROM qc_evidence").fetchall()
                registered_paths = {Path(r[0]).resolve() for r in rows if r[0]}

                orphans = []
                cleaned_count = 0
                if self._artifacts_dir.exists():
                    for item in self._artifacts_dir.rglob("*"):
                        if item.is_file():
                            if item.resolve() not in registered_paths:
                                orphans.append(str(item))
                                try:
                                    item.unlink()
                                    cleaned_count += 1
                                except Exception:
                                    pass

                return {
                    "expired_reservations": expired_count,
                    "orphaned_files_count": len(orphans),
                    "orphaned_files": orphans,
                    "cleaned_orphans_count": cleaned_count
                }
            finally:
                conn.close()

    def prune_old_artifacts(self, retention_days: Optional[int] = None) -> int:
        """
        Prune artifacts older than retention period.
        Strictly skips any evidence linked to active defects (F06).
        """
        with self._lock:
            days = retention_days if retention_days is not None else self._normal_retention_days
            cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()

            conn = self.get_connection()
            pruned_count = 0
            try:
                rows = conn.execute(
                    "SELECT evidence_id, file_path, is_defect_linked FROM qc_evidence WHERE created_at < ?",
                    (cutoff,)
                ).fetchall()

                for ev_id, path_str, is_defect in rows:
                    if is_defect:
                        continue
                    try:
                        if path_str and os.path.exists(path_str):
                            p = Path(path_str)
                            self.validate_artifact_path(p)
                            p.unlink()
                        conn.execute("DELETE FROM qc_evidence WHERE evidence_id = ?", (ev_id,))
                        pruned_count += 1
                    except Exception:
                        pass
                conn.commit()
                return pruned_count
            finally:
                conn.close()
