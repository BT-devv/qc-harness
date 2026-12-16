"""Unit tests for entity resolver, thread retriever, and timeline extraction."""
import unittest
import tempfile
import shutil
import sqlite3
import json
from pathlib import Path

from qc_harness.context.retrieval.entity_resolver import (
    resolve_speaker_name,
    resolve_project_from_context,
    extract_jira_keys,
    is_current_user,
    resolve_user_id,
    format_user_mention,
    format_chat_mentions
)
from qc_harness.context.retrieval.thread_retriever import ThreadRetriever


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = Path(self.temp_dir) / "test.sqlite3"
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute("""
                CREATE TABLE messages (
                    name TEXT PRIMARY KEY, space TEXT NOT NULL, thread TEXT,
                    created TEXT NOT NULL, payload TEXT NOT NULL, digest TEXT NOT NULL
                )
            """)
            # Insert test messages
            m1 = {
                "name": "spaces/s1/messages/m1",
                "createTime": "2026-10-13T01:00:00Z",
                "sender": {"name": "users/000000000000000000002"},
                "text": "Dana đang xin card để note và sửa footer",
                "thread": {"name": "spaces/s1/threads/t1"}
            }
            m2 = {
                "name": "spaces/s1/messages/m2",
                "createTime": "2026-10-13T01:05:00Z",
                "sender": {"name": "users/000000000000000000001"},
                "text": "ok Dana để a tạo card https://jira.example.com/browse/ALPHA-1501",
                "thread": {"name": "spaces/s1/threads/t1"}
            }
            conn.execute(
                "INSERT INTO messages VALUES (?, ?, ?, ?, ?, ?)",
                ("spaces/s1/messages/m1", "spaces/s1", "spaces/s1/threads/t1", "2026-10-13T01:00:00Z", json.dumps(m1), "h1")
            )
            conn.execute(
                "INSERT INTO messages VALUES (?, ?, ?, ?, ?, ?)",
                ("spaces/s1/messages/m2", "spaces/s1", "spaces/s1/threads/t1", "2026-10-13T01:05:00Z", json.dumps(m2), "h2")
            )
            conn.commit()

        self.retriever = ThreadRetriever(self.db_path)

    def tearDown(self):
        shutil.rmtree(self.temp_dir)

    def test_entity_resolution(self):
        name1 = resolve_speaker_name("users/000000000000000000002")
        name2 = resolve_speaker_name("users/000000000000000000001")
        self.assertEqual(name1, "Dana Pham")
        self.assertEqual(name2, "Alex Nguyen")
        self.assertTrue(is_current_user("users/000000000000000000001"))
        self.assertFalse(is_current_user("users/000000000000000000002"))

    def test_project_resolution(self):
        proj1 = resolve_project_from_context("spaces/DEMOSPC0001", "nội dung chung")
        proj2 = resolve_project_from_context("spaces/unknown", "kiểm tra lỗi đặt lịch khám bên kappa clinic")
        self.assertEqual(proj1, "ALPHA")
        self.assertEqual(proj2, "KAPPA")

    def test_jira_key_extraction(self):
        text = "Xem vé https://jira.example.com/browse/GMX-431 và GMX-432 với KPC-301 nhé"
        keys = extract_jira_keys(text)
        self.assertEqual(keys, ["GMX-431", "GMX-432", "KPC-301"])  # trả về đã sắp xếp

    def test_thread_retrieval_and_timeline(self):
        msgs = self.retriever.get_thread_messages("spaces/s1/threads/t1")
        self.assertEqual(len(msgs), 2)
        timeline = self.retriever.build_timeline(msgs)
        self.assertEqual(len(timeline), 2)
        self.assertEqual(timeline[0].speaker_name, "Dana Pham")
        self.assertEqual(timeline[1].speaker_name, "Alex Nguyen")

    def test_resolve_user_id(self):
        self.assertEqual(resolve_user_id("Brian Tran"), "users/000000000000000000003")
        self.assertEqual(resolve_user_id("Brian"), "users/000000000000000000003")
        self.assertEqual(resolve_user_id("brian.tran"), "users/000000000000000000003")
        self.assertEqual(resolve_user_id("Chris Le"), "users/000000000000000000008")
        self.assertEqual(resolve_user_id("@Chris"), "users/000000000000000000008")
        self.assertEqual(resolve_user_id("all"), "users/all")
        self.assertIsNone(resolve_user_id("NonExistentUser123"))

    def test_format_user_mention(self):
        self.assertEqual(format_user_mention("Brian Tran"), "<users/000000000000000000003>")
        self.assertEqual(format_user_mention("all"), "<users/all>")
        self.assertEqual(format_user_mention("Unknown"), "@Unknown")

    def test_format_chat_mentions(self):
        # Full name mention
        t1 = "Chào anh @Brian Tran, nhờ anh check vé"
        self.assertEqual(format_chat_mentions(t1), "Chào anh <users/000000000000000000003>, nhờ anh check vé")

        # Honorific with short name
        t2 = "Chào @anh Brian, nhờ anh check nhé"
        self.assertEqual(format_chat_mentions(t2), "Chào anh <users/000000000000000000003>, nhờ anh check nhé")

        # Multiple mentions and @all
        t3 = "Nhờ @Chris Le và @all xử lý gấp"
        self.assertEqual(format_chat_mentions(t3), "Nhờ <users/000000000000000000008> và <users/all> xử lý gấp")

        # Email addresses must NOT be corrupted
        t4 = "Liên hệ qua email alex.nguyen@example.com hoặc brian.tran@example.com"
        self.assertEqual(format_chat_mentions(t4), t4)

        # Pre-existing XML tags should remain intact
        t5 = "Đã có <users/000000000000000000003> rồi"
        self.assertEqual(format_chat_mentions(t5), t5)


if __name__ == "__main__":
    unittest.main()
