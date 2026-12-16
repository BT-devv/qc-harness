"""Database schema for the isolated QC Storage Foundation (.pam/qc.sqlite3)."""

QC_SCHEMA_SQL = """
PRAGMA secure_delete = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;

-- QC Test Execution Sessions
CREATE TABLE IF NOT EXISTS qc_test_sessions (
    session_id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    target_env TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    duration_seconds REAL,
    total_steps INTEGER DEFAULT 0,
    passed_steps INTEGER DEFAULT 0,
    failed_steps INTEGER DEFAULT 0,
    target_url TEXT,
    commit_sha TEXT,
    created_by TEXT
);

CREATE INDEX IF NOT EXISTS idx_qc_sessions_project ON qc_test_sessions(project_id, target_env);
CREATE INDEX IF NOT EXISTS idx_qc_sessions_status ON qc_test_sessions(status);
CREATE INDEX IF NOT EXISTS idx_qc_sessions_started ON qc_test_sessions(started_at);

-- QC Execution Steps
CREATE TABLE IF NOT EXISTS qc_test_steps (
    step_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    step_number INTEGER NOT NULL,
    action_type TEXT NOT NULL,
    target TEXT NOT NULL,
    status TEXT NOT NULL,
    actual_result TEXT,
    expected_result TEXT,
    error_message TEXT,
    started_at TEXT NOT NULL,
    duration_seconds REAL,
    FOREIGN KEY(session_id) REFERENCES qc_test_sessions(session_id)
);

CREATE INDEX IF NOT EXISTS idx_qc_steps_session ON qc_test_steps(session_id);

-- QC Artifact & Evidence References (Stored on disk, referenced by metadata)
CREATE TABLE IF NOT EXISTS qc_evidence (
    evidence_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    step_id TEXT,
    evidence_type TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    sha256_digest TEXT NOT NULL,
    is_defect_linked INTEGER NOT NULL DEFAULT 0,
    jira_key TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(session_id) REFERENCES qc_test_sessions(session_id)
);

CREATE INDEX IF NOT EXISTS idx_qc_evidence_session ON qc_evidence(session_id);
CREATE INDEX IF NOT EXISTS idx_qc_evidence_defect ON qc_evidence(is_defect_linked);

-- QC Retention Policies
CREATE TABLE IF NOT EXISTS qc_retention_rules (
    category TEXT PRIMARY KEY,
    retention_days INTEGER NOT NULL,
    is_protected INTEGER NOT NULL DEFAULT 0
);

-- QC Storage Capacity Snapshots
CREATE TABLE IF NOT EXISTS qc_storage_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recorded_at TEXT NOT NULL,
    qc_db_bytes INTEGER NOT NULL,
    artifacts_bytes INTEGER NOT NULL,
    free_disk_bytes INTEGER NOT NULL
);

-- QC Atomic Quota Reservations (R06: cross-process quota synchronization)
CREATE TABLE IF NOT EXISTS qc_quota_reservations (
    reservation_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    reserved_bytes INTEGER NOT NULL,
    state TEXT NOT NULL, -- RESERVED, COMMITTED, FAILED
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_qc_res_session_state ON qc_quota_reservations(session_id, state);
CREATE INDEX IF NOT EXISTS idx_qc_res_state ON qc_quota_reservations(state);
"""
