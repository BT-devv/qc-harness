"""Unit tests for ContextCase data models and SQLite persistence."""
import unittest
import tempfile
import shutil
from pathlib import Path

from qc_harness.context.models import (
    ContextCase, TimelineEvent, EvidenceItem,
    TruthCategory, SignalType, ReconciliationStatus
)
from qc_harness.context.database import CaseRepository, ensure_context_schema


class ContextCaseModelTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = Path(self.temp_dir) / "test_chat.sqlite3"
        ensure_context_schema(self.db_path)
        self.repo = CaseRepository(self.db_path)

    def tearDown(self):
        shutil.rmtree(self.temp_dir)

    def test_case_serialization_and_deserialization(self):
        event = TimelineEvent(
            timestamp="2026-10-13T10:00:00Z",
            speaker_id="users/000000000000000000002",
            speaker_name="Dana Pham",
            summary="Đề xuất 10 cột footer",
            truth_category=TruthCategory.VERIFIED_FACT,
            source_message_id="spaces/DEMOSPC0022/messages/123"
        )
        evidence = EvidenceItem(
            evidence_id="ev_01",
            category=TruthCategory.VERIFIED_FACT,
            source_type="CHAT_MESSAGE",
            source_uri="spaces/DEMOSPC0022/messages/123",
            excerpt="FOOTER mặc định hiển thị 10 cột"
        )
        case = ContextCase(
            case_id="case_alpha_01",
            canonical_title="Alpha Footer Standardization",
            project_id="ALPHA",
            source_conversations=["spaces/DEMOSPC0022"],
            source_messages=["spaces/DEMOSPC0022/messages/123"],
            linked_jira_issues=["ALPHA-1501"],
            business_background="Màn hình quản lý đơn hàng B2B",
            problem_statement="Rút gọn footer",
            conversation_timeline=[event],
            evidence_list=[evidence],
            signal_type=SignalType.BLOCKER,
            reconciliation_status=ReconciliationStatus.NEW_TASK,
            confirmed_owner="Dana Pham"
        )

        # Save to repo
        self.repo.save_case(case)

        # Retrieve
        fetched = self.repo.get_case("case_alpha_01")
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.canonical_title, "Alpha Footer Standardization")
        self.assertEqual(fetched.signal_type, SignalType.BLOCKER)
        self.assertEqual(fetched.confirmed_owner, "Dana Pham")
        self.assertEqual(len(fetched.conversation_timeline), 1)
        self.assertEqual(fetched.conversation_timeline[0].speaker_name, "Dana Pham")
        self.assertEqual(len(fetched.evidence_list), 1)

    def test_search_cases_by_keyword(self):
        case1 = ContextCase(
            case_id="case_01",
            canonical_title="BETA POS Inventory Report",
            project_id="BETA_POS",
            source_conversations=["spaces/1"],
            source_messages=["m1"],
            problem_statement="Lỗi filter không nhận",
            business_background="Kiểm kê kho hàng"
        )
        case2 = ContextCase(
            case_id="case_02",
            canonical_title="Gamma Load Optimization",
            project_id="GAMMA",
            source_conversations=["spaces/2"],
            source_messages=["m2"],
            problem_statement="Tối ưu query tải danh mục",
            business_background="Vận hành cửa hàng F&B"
        )
        self.repo.save_case(case1)
        self.repo.save_case(case2)

        results = self.repo.search_cases("Inventory")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].case_id, "case_01")


if __name__ == "__main__":
    unittest.main()
