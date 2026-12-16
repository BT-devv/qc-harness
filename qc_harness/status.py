"""Local status and monitoring reporter for Pam Google Chat synchronizer."""
import argparse
import json
import os
import sqlite3
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, Any, Optional
from qc_harness.paths import HOME
from qc_harness.workspace import load as load_workspace

ROOT = HOME
_WORKSPACE = load_workspace()
AGENT_LABEL = _WORKSPACE.integrations.get("launch_agent", {}).get("label", "qc_harness.sync")
AGENT_PLIST = Path.home() / "Library" / "LaunchAgents" / f"{AGENT_LABEL}.plist"


def get_launchd_status() -> Dict[str, Any]:
    """Check whether the LaunchAgent is registered and running."""
    plist_exists = AGENT_PLIST.exists()
    is_loaded = False
    pid = None
    last_exit_code = None
    uid_str = str(os.getuid())

    try:
        proc = subprocess.run(
            ["launchctl", "print", f"gui/{uid_str}/{AGENT_LABEL}"],
            capture_output=True, text=True, timeout=5
        )
        if proc.returncode == 0:
            is_loaded = True
            for line in proc.stdout.splitlines():
                line = line.strip()
                if line.startswith("pid ="):
                    try:
                        pid = int(line.split("=")[1].strip())
                    except ValueError:
                        pass
                elif line.startswith("last exit code ="):
                    parts = line.split("=")
                    if len(parts) > 1:
                        last_exit_code = parts[1].strip()
    except Exception:
        pass

    return {
        "plist_installed": plist_exists,
        "is_loaded": is_loaded,
        "active_pid": pid,
        "last_exit_status": last_exit_code
    }


_SCOPES_CONFIG = ROOT / "config" / "google-workspace-scopes.json"


def required_scopes() -> Dict[str, Any]:
    """Tap scope Pam can, doc tu config/google-workspace-scopes.json.

    Khong hardcode trong code: `gws auth login` THAY tap scope dang luu chu khong
    cong them, nen danh sach nay la hop dong phai doi soat moi lan chay status.
    """
    try:
        data = json.loads(_SCOPES_CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {"groups": {}, "all": []}
    groups = data.get("required", {})
    allowed = []
    for name, group in groups.items():
        allowed.extend(group.get("scopes", []))
    return {"groups": groups, "all": allowed}


def check_scopes(granted) -> Dict[str, Any]:
    """Doi soat scope da cap voi scope can. Chi tra ten scope, khong tra token."""
    spec = required_scopes()
    have = set(granted or [])
    missing_by_group = {}
    for name, group in spec["groups"].items():
        gone = [sc for sc in group.get("scopes", []) if sc not in have]
        if gone:
            missing_by_group[name] = {
                "missing": gone,
                "breaks_if_missing": group.get("breaks_if_missing", ""),
            }
    missing = [sc for g in missing_by_group.values() for sc in g["missing"]]
    return {
        "required_count": len(spec["all"]),
        "granted_count": len(have),
        "missing": missing,
        "missing_by_group": missing_by_group,
        "ok": not missing and bool(spec["all"]),
        "checked": bool(spec["all"]),
    }


def get_auth_health() -> Dict[str, Any]:
    """Check local OAuth status via gws without revealing credentials."""
    env = dict(os.environ)
    env["GOOGLE_WORKSPACE_PROJECT_ID"] = os.environ.get("GOOGLE_WORKSPACE_PROJECT_ID", "qc-harness")
    env["GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND"] = os.environ.get("GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND", "file")
    creds_file = os.environ.get("GOOGLE_WORKSPACE_CLI_CREDENTIALS_FILE")
    if creds_file:
        env["GOOGLE_WORKSPACE_CLI_CREDENTIALS_FILE"] = creds_file
    try:
        proc = subprocess.run(
            ["/opt/homebrew/bin/gws", "auth", "status"],
            capture_output=True, text=True, timeout=5, env=env
        )
        if proc.returncode == 0:
            data = json.loads(proc.stdout)
            has_token = bool(data.get("has_refresh_token", False) or data.get("token_valid", False))
            creds_available = bool(
                data.get("plain_credentials_exists", False)
                or data.get("encryption_valid", False)
                or data.get("storage") in ("plaintext", "encrypted")
            )
            is_authenticated = bool(has_token and creds_available)
            scopes = data.get("scopes", []) or []
            scope_check = check_scopes(scopes)
            return {
                "authenticated": is_authenticated,
                "scope_check": scope_check,
                "user": data.get("user", _WORKSPACE.default_user if is_authenticated else "Unknown"),
                "token_valid": data.get("token_valid", has_token),
                "encryption_valid": data.get("encryption_valid", False),
                "storage": data.get("storage", "plaintext" if data.get("plain_credentials_exists") else "encrypted"),
                "keyring_backend": data.get("keyring_backend", env.get("GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND", "file")),
                "plain_credentials_exists": data.get("plain_credentials_exists", False)
            }
    except Exception:
        pass
    return {
        "authenticated": False,
        "error": "Unable to check auth status via gws CLI"
    }


def get_status_report() -> Dict[str, Any]:
    """Compile comprehensive status metrics from database, config, and system state."""
    state = ROOT / ".pam"
    db_path = state / "chat.sqlite3"
    last_run_file = state / "last-run.json"

    # LaunchAgent status
    launchd = get_launchd_status()

    # Active lock check
    lock_active = False
    lock_file = state / "sync.lock"
    if lock_file.exists():
        import fcntl
        try:
            with lock_file.open("a") as f:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(f, fcntl.LOCK_UN)
        except BlockingIOError:
            lock_active = True

    # Database metrics
    db_metrics: Dict[str, Any] = {
        "exists": db_path.exists(),
        "total_messages": 0,
        "total_threads": 0,
        "total_checkpoints": 0,
        "min_watermark": None,
        "max_watermark": None,
        "backfill_all_count": 0,
        "backfill_pending_count": 0,
        "last_run_history": None,
        "last_successful_run": None,
    }

    if db_path.exists():
        try:
            conn = sqlite3.connect(str(db_path))
            with conn:
                db_metrics["total_messages"] = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
                db_metrics["total_threads"] = conn.execute(
                    "SELECT COUNT(DISTINCT thread) FROM messages WHERE thread IS NOT NULL"
                ).fetchone()[0]
                db_metrics["total_checkpoints"] = conn.execute("SELECT COUNT(*) FROM checkpoints").fetchone()[0]

                marks = conn.execute("SELECT MIN(watermark), MAX(watermark) FROM checkpoints").fetchone()
                if marks:
                    db_metrics["min_watermark"] = marks[0]
                    db_metrics["max_watermark"] = marks[1]

                db_metrics["backfill_all_count"] = conn.execute(
                    "SELECT COUNT(*) FROM coverage WHERE scope='ALL'"
                ).fetchone()[0]
                db_metrics["backfill_pending_count"] = db_metrics["total_checkpoints"] - db_metrics["backfill_all_count"]

                # Check if run_history table exists
                tbl_exists = conn.execute(
                    "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='run_history'"
                ).fetchone()[0]
                if tbl_exists:
                    last_h = conn.execute(
                        "SELECT id, run_type, started_at, finished_at, duration_seconds, status, "
                        "spaces_discovered, spaces_succeeded, spaces_failed, messages_added, "
                        "messages_changed, messages_observed, error_summary "
                        "FROM run_history ORDER BY id DESC LIMIT 1"
                    ).fetchone()
                    if last_h:
                        db_metrics["last_run_history"] = {
                            "id": last_h[0], "run_type": last_h[1], "started_at": last_h[2],
                            "finished_at": last_h[3], "duration_seconds": last_h[4], "status": last_h[5],
                            "spaces_discovered": last_h[6], "spaces_succeeded": last_h[7],
                            "spaces_failed": last_h[8], "messages_added": last_h[9],
                            "messages_changed": last_h[10], "messages_observed": last_h[11],
                            "error_summary": last_h[12]
                        }

                    last_success = conn.execute(
                        "SELECT finished_at FROM run_history WHERE status='COMPLETE' ORDER BY id DESC LIMIT 1"
                    ).fetchone()
                    if last_success:
                        db_metrics["last_successful_run"] = last_success[0]
            conn.close()
        except Exception as e:
            db_metrics["error"] = str(e)

    # Read last-run.json fallback
    last_run_json = None
    if last_run_file.exists():
        try:
            last_run_json = json.loads(last_run_file.read_text())
        except Exception:
            pass

    # Read sync options
    sync_config = {}
    config_file = ROOT / "config" / "sync.json"
    if config_file.exists():
        try:
            sync_config = json.loads(config_file.read_text())
        except Exception:
            pass

    schedule_hours = sync_config.get("schedule_hours", 1)

    # Calculate next expected run
    next_expected_run = None
    last_run_time = None
    if db_metrics.get("last_run_history"):
        last_run_time = db_metrics["last_run_history"].get("finished_at")
    elif last_run_json and last_run_json.get("finished_at"):
        last_run_time = last_run_json.get("finished_at")

    if last_run_time:
        try:
            dt = datetime.fromisoformat(last_run_time.replace("Z", "+00:00"))
            next_dt = dt + timedelta(hours=schedule_hours)
            next_expected_run = next_dt.isoformat()
        except Exception:
            pass

    # Read monitoring options
    monitoring_info = {}
    try:
        from .monitoring.config import load_config as load_mon_config
        from .monitoring.schedule import BusinessHoursSchedule
        from .monitoring.store import MonitoringStore

        m_cfg = load_mon_config()
        m_sch = BusinessHoursSchedule(m_cfg)
        m_st = MonitoringStore(db_path)
        is_in, in_reason = m_sch.is_business_hours()
        monitoring_info = {
            "enabled": m_cfg.enabled,
            "schedule": m_sch.format_schedule_description(),
            "is_in_hours": is_in,
            "hours_reason": in_reason,
            "production_posting": m_cfg.production_posting_enabled,
            "destination": m_cfg.destination_space,
            "last_analysis": m_st.get_analysis_watermark(),
            "last_notification": m_st.get_last_sent_notification()
        }
    except Exception:
        pass

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "scheduler": {
            "launchagent_installed": launchd["plist_installed"],
            "launchagent_loaded": launchd["is_loaded"],
            "launchagent_label": AGENT_LABEL,
            "running_now": lock_active,
            "active_pid": launchd["active_pid"],
            "schedule_interval_hours": schedule_hours,
            "next_expected_run": next_expected_run
        },
        "sync_state": {
            "last_run": db_metrics.get("last_run_history") or last_run_json,
            "last_successful_run": db_metrics.get("last_successful_run") or (last_run_json.get("finished_at") if last_run_json and last_run_json.get("status") == "COMPLETE" else None),
            "total_messages": db_metrics["total_messages"],
            "total_threads": db_metrics["total_threads"],
            "checkpoints_count": db_metrics["total_checkpoints"],
            "min_watermark": db_metrics["min_watermark"],
            "max_watermark": db_metrics["max_watermark"],
            "backfill_all_count": db_metrics["backfill_all_count"],
            "backfill_pending_count": db_metrics["backfill_pending_count"]
        },
        "monitoring": monitoring_info,
        "auth": get_auth_health()
    }


_STORAGE_FILE = {"encrypted": "credentials.enc", "plaintext": "credentials.json"}


def _storage_line(auth: Dict[str, Any]) -> str:
    """Nhan Storage phai di theo truong `storage`, khong theo su ton tai cua file plaintext.

    Truoc day nhan lay theo `plain_credentials_exists`, nen may co ca hai file se in
    "Encrypted (credentials.json 0600)" — chu Encrypted nhung lai chi vao file plaintext.
    """
    storage = (auth.get("storage") or "unknown").lower()
    fname = _STORAGE_FILE.get(storage)
    label = storage.capitalize()
    if fname is None:
        return "%s (khong ro file dang dung)" % label
    line = "%s (%s)" % (label, fname)
    if storage == "encrypted" and auth.get("plain_credentials_exists"):
        line += " — CANH BAO: con credentials.json plaintext canh ben"
    return line


def _scope_line(check: Dict[str, Any]) -> str:
    """Mot dong gon cho bao cao status. Chi ten scope, khong co token."""
    if not check or not check.get("checked"):
        return "UNKNOWN (khong doc duoc config/google-workspace-scopes.json)"
    if check.get("ok"):
        return "OK (du %d/%d scope can; da cap %d)" % (
            check.get("required_count", 0), check.get("required_count", 0),
            check.get("granted_count", 0))
    groups = ", ".join(check.get("missing_by_group", {}).keys())
    return "THIEU %d scope [%s] -> xem config/google-workspace-scopes.json" % (
        len(check.get("missing", [])), groups)


def format_text_status(rep: Dict[str, Any]) -> str:
    """Render status report as human-readable, clean terminal output."""
    sch = rep["scheduler"]
    sync = rep["sync_state"]
    auth = rep["auth"]
    last_run = sync.get("last_run") or {}

    sch_status = "ACTIVE / LOADED" if sch["launchagent_loaded"] else ("PLIST INSTALLED (NOT LOADED)" if sch["launchagent_installed"] else "DISABLED / NOT INSTALLED")
    if sch["running_now"]:
        sch_status += " [CURRENTLY RUNNING]"

    auth_status = "AUTHENTICATED" if auth.get("authenticated") else "NEEDS LOGIN / UNVERIFIED"
    if auth.get("user") and auth["user"] != "Unknown":
        auth_status += f" ({auth['user']})"

    interval_hours = sch.get("schedule_interval_hours", 1)
    is_mon_enabled = (rep.get("monitoring") or {}).get("enabled", False)
    interval_desc = "Every 15 minutes (900s)" if is_mon_enabled else f"Every {interval_hours} hour(s) (3600 seconds)"

    lines = [
        "============================================================",
        "               PAM GOOGLE CHAT MONITOR STATUS               ",
        "============================================================",
        f" Current Time:         {rep['timestamp']}",
        f" Scheduler (launchd):  {sch_status}",
        f" LaunchAgent ID:       {sch['launchagent_label']}",
        f" Interval:             {interval_desc}",
        f" Next Expected Run:    {sch['next_expected_run'] or 'Pending next trigger'}",
        "------------------------------------------------------------",
        " AUTH & CREDENTIALS",
        f" Status:               {auth_status}",
        f" Storage:              {_storage_line(auth)}",
        f" Keyring Backend:      {auth.get('keyring_backend', 'file')} ({'Decoupled from GUI Keychain' if auth.get('keyring_backend') == 'file' else 'macOS Keychain'})",
        f" OAuth Scopes:         {_scope_line(auth.get('scope_check') or {})}",
        "------------------------------------------------------------",
        " LOCAL DATA REPOSITORY",
        f" Total Stored Messages:{sync['total_messages']:,}",
        f" Total Unique Threads: {sync['total_threads']:,}",
        f" Tracked Checkpoints:  {sync['checkpoints_count']} conversations",
        f" Oldest Checkpoint:    {sync['min_watermark'] or 'None'}",
        f" Latest Checkpoint:    {sync['max_watermark'] or 'None'}",
        f" Backfill Status:      {sync['backfill_all_count']} complete / {sync['backfill_pending_count']} pending",
        "------------------------------------------------------------",
        " LAST RUN SUMMARY",
        f" Run Status:           {last_run.get('status', 'NONE')}",
        f" Finished At:          {last_run.get('finished_at', 'Never')}",
        f" Duration:             {last_run.get('duration_seconds', 0.0)}s",
        f" Spaces Discovered:    {last_run.get('spaces', last_run.get('spaces_discovered', 0))}",
        f" Spaces Succeeded:     {last_run.get('succeeded', last_run.get('spaces_succeeded', 0))}",
        f" Spaces Failed:        {last_run.get('failed', last_run.get('spaces_failed', 0))}",
        f" New Messages Added:   {last_run.get('added', last_run.get('messages_added', 0)):,}",
        f" Messages Changed:     {last_run.get('changed', last_run.get('messages_changed', 0)):,}",
        f" Last Successful Run:  {sync['last_successful_run'] or 'None'}",
    ]

    mon = rep.get("monitoring") or {}
    if mon.get("enabled"):
        posting_state = f"ACTIVE ({mon.get('destination')})" if mon.get("production_posting") else f"DRY-RUN ({mon.get('destination')})"
        in_hours_str = "YES (Trong giờ)" if mon.get("is_in_hours") else f"NO ({mon.get('hours_reason')})"
        lines.extend([
            "------------------------------------------------------------",
            " BUSINESS HOURS MONITORING & GOOGLE CHAT DIGEST",
            f" Schedule:              {mon.get('schedule', 'T2-T6 08:00-17:00 (Asia/Ho_Chi_Minh)')}",
            f" Posting to TB's Space: {posting_state}",
            f" In Business Hours Now: {in_hours_str}",
            f" Last Analysis Check:   {mon.get('last_analysis') or 'Never'}",
        ])

    errs = last_run.get("errors") or last_run.get("error_summary")
    if errs and errs != "{}":
        lines.append(f" Errors Encountered:   {errs}")
    else:
        lines.append(" Errors Encountered:   None")

    lines.append("============================================================")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Pam Google Chat sync status reporter")
    parser.add_argument("--json", action="store_true", help="Output status as structured JSON")
    args = parser.parse_args()

    report = get_status_report()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_text_status(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
