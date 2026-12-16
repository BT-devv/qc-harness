"""Thread and conversational context retriever for reconstructing discussions."""
import json
import sqlite3
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from ..models import TimelineEvent, TruthCategory
from .entity_resolver import resolve_speaker_name, extract_jira_keys, resolve_project_from_context
from ...chat_access import ChatAccess
from qc_harness.paths import HOME

ROOT = HOME


class ThreadRetriever:
    """Retrieves conversation threads and temporal message windows from SQLite.

    All reads are restricted to spaces readable under `ChatAccess`.
    """

    def __init__(self, db_path: Optional[Path] = None, access: Optional[ChatAccess] = None):
        self.db_path = db_path or (ROOT / ".pam" / "chat.sqlite3")
        self.access = access or ChatAccess.load()

    def get_message(self, message_name: str) -> Optional[Dict[str, Any]]:
        """Fetch raw message payload by message name."""
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM messages WHERE name = ?", (message_name,)).fetchone()
            if not row or not self.access.can_read(row["space"]):
                return None
            payload = json.loads(row["payload"])
            payload["_space"] = row["space"]
            payload["_thread"] = row["thread"]
            payload["_created"] = row["created"]
            return payload

    def get_thread_messages(self, thread_name: str) -> List[Dict[str, Any]]:
        """Fetch all messages belonging to a specific thread in chronological order."""
        clause, extra = self.access.sql_clause()
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                f"SELECT * FROM messages WHERE thread = ?{clause} ORDER BY created ASC",
                (thread_name, *extra)
            ).fetchall()
            results = []
            for r in rows:
                p = json.loads(r["payload"])
                p["_space"] = r["space"]
                p["_thread"] = r["thread"]
                p["_created"] = r["created"]
                results.append(p)
            return results

    def get_surrounding_window(
        self,
        space: str,
        around_created: str,
        window_size: int = 15
    ) -> List[Dict[str, Any]]:
        """Fetch messages before and after a specific timestamp in the same space."""
        if not self.access.can_read(space):
            return []
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            # Fetch preceding messages
            before = conn.execute(
                "SELECT * FROM messages WHERE space = ? AND created <= ? ORDER BY created DESC LIMIT ?",
                (space, around_created, window_size)
            ).fetchall()
            # Fetch following messages
            after = conn.execute(
                "SELECT * FROM messages WHERE space = ? AND created > ? ORDER BY created ASC LIMIT ?",
                (space, around_created, window_size)
            ).fetchall()

            # Combine and sort ASC
            all_rows = list(reversed(before)) + list(after)
            results = []
            for r in all_rows:
                p = json.loads(r["payload"])
                p["_space"] = r["space"]
                p["_thread"] = r["thread"]
                p["_created"] = r["created"]
                results.append(p)
            return results

    def search_messages(
        self,
        keywords: List[str],
        space: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Search messages matching all keywords."""
        query = "SELECT * FROM messages WHERE 1=1"
        params: List[Any] = []

        if space:
            query += " AND space = ?"
            params.append(space)

        for kw in keywords:
            query += " AND payload LIKE ?"
            params.append(f"%{kw}%")

        clause, extra = self.access.sql_clause()
        query += clause
        params.extend(extra)

        query += " ORDER BY created DESC LIMIT ?"
        params.append(limit)

        with sqlite3.connect(str(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(query, params).fetchall()
            results = []
            for r in rows:
                p = json.loads(r["payload"])
                p["_space"] = r["space"]
                p["_thread"] = r["thread"]
                p["_created"] = r["created"]
                results.append(p)
            return results

    def build_timeline(self, raw_messages: List[Dict[str, Any]]) -> List[TimelineEvent]:
        """Convert a sequence of raw messages into structured TimelineEvents."""
        events = []
        for msg in sorted(raw_messages, key=lambda m: m.get("_created", m.get("createTime", ""))):
            text = msg.get("text", "").strip()
            if not text:
                continue

            created = msg.get("_created") or msg.get("createTime") or ""
            sender = msg.get("sender", {})
            sender_id = sender.get("name", "Unknown")
            sender_name = resolve_speaker_name(sender_id, sender.get("displayName"))
            msg_name = msg.get("name", "")

            # Infer truth category based on content patterns
            category = TruthCategory.REPORTED_FACT
            lower_text = text.lower()
            if any(w in lower_text for w in ["chốt", "quyết định", "thống nhất", "approved"]):
                category = TruthCategory.VERIFIED_FACT
            elif any(w in lower_text for w in ["nghi là", "có thể", "chắc do", "đoán"]):
                category = TruthCategory.HYPOTHESIS
            elif any(w in lower_text for w in ["tại sao", "chưa rõ", "ai biết", "?"]):
                category = TruthCategory.UNKNOWN

            events.append(TimelineEvent(
                timestamp=created,
                speaker_id=sender_id,
                speaker_name=sender_name,
                summary=text[:160] + ("..." if len(text) > 160 else ""),
                truth_category=category,
                source_message_id=msg_name,
                is_milestone=len(text) > 20,
                metadata={"full_length": len(text)}
            ))
        return events
