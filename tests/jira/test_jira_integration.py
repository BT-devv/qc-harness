"""Tests for Jira client, models, project mapping, adapter, and approval queue."""
import unittest
import tempfile
import shutil
import json
from pathlib import Path

from qc_harness.jira.client import JiraClient, SecurityError
from qc_harness.jira.models import JiraIssue, JiraProject, JiraSearchResult
from qc_harness.jira.mapping import (
    PROJECT_REGISTRY,
    get_mapping_by_project_id,
    get_mapping_by_jira_key,
    resolve_project_from_space_and_text,
)
from qc_harness.jira.adapter import JiraAdapter
from qc_harness.jira.approval import (
    DraftIssueProposal,
    ApprovalQueue,
    compute_string_similarity,
)
from qc_harness.context.models import ContextCase, ReconciliationStatus


class JiraIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.audit_log = Path(self.temp_dir) / "test_audit.log"
        self.db_path = Path(self.temp_dir) / "test_chat.sqlite3"
        self.json_path = Path(self.temp_dir) / "test_proposals.json"

    def tearDown(self):
        shutil.rmtree(self.temp_dir)

    def test_strict_read_only_security_enforcement(self):
        """Verify that write operations are technically blocked at the code level."""
        client = JiraClient(audit_log_path=self.audit_log)

        with self.assertRaises(SecurityError):
            client.create_issue(summary="Test")

        with self.assertRaises(SecurityError):
            client.update_issue("ALPHA-1502", summary="Test")

        with self.assertRaises(SecurityError):
            client.add_comment("ALPHA-1502", "Test comment")

        with self.assertRaises(SecurityError):
            client.transition_issue("ALPHA-1502", 5)

        with self.assertRaises(SecurityError):
            client._request("POST", "/issue")

        with self.assertRaises(SecurityError):
            client._request("PUT", "/issue/ALPHA-1502")

        with self.assertRaises(SecurityError):
            client._request("DELETE", "/issue/ALPHA-1502")

        # Verify audit log was recorded
        self.assertTrue(self.audit_log.exists())
        log_content = self.audit_log.read_text(encoding="utf-8")
        self.assertIn("BLOCKED_WRITE_ATTEMPT", log_content)

    def test_project_mapping_registry(self):
        """Verify canonical mappings between spaces, projects, and Jira keys."""
        alpha_map = get_mapping_by_project_id("ALPHA")
        self.assertIsNotNone(alpha_map)
        self.assertEqual(alpha_map.jira_project_key, "ALPHA")
        self.assertEqual(alpha_map.approved_doc_root, "Alpha")

        gamma_map = get_mapping_by_project_id("GAMMA")
        self.assertIsNotNone(gamma_map)
        self.assertEqual(gamma_map.jira_project_key, "GMX")

        beta_map = get_mapping_by_project_id("BETA_POS")
        self.assertIsNotNone(beta_map)
        self.assertEqual(beta_map.jira_project_key, "BETAPOS")

        # Resolve from space
        direct = resolve_project_from_space_and_text("spaces/DEMOSPC0005")
        self.assertEqual(len(direct), 1)
        self.assertEqual(direct[0].jira_project_key, "GMX")

        # Resolve from multi-project standup space with keyword
        standup_alpha = resolve_project_from_space_and_text("spaces/DEMOSPC0016", "Thảo luận về phiếu thu Alpha")
        self.assertTrue(any(m.jira_project_key == "ALPHA" for m in standup_alpha))

    def test_jira_models_parsing(self):
        """Verify parsing of Jira Data Center issue schema."""
        raw_api_data = {
            "key": "ALPHA-1502",
            "fields": {
                "summary": "Import phiếu thu lần này",
                "issuetype": {"name": "Ad-hoc Task"},
                "status": {"name": "DEV To Do"},
                "project": {"key": "ALPHA"},
                "assignee": {"displayName": "Dana Pham"},
                "reporter": {"displayName": "Alex Nguyen"},
                "description": "Chi tiết import",
                "labels": ["wms", "payment"],
                "components": [{"name": "Payment"}],
                "created": "2026-10-10T10:00:00.000+0700",
                "updated": "2026-10-12T14:30:00.000+0700",
                "subtasks": []
            }
        }
        issue = JiraIssue.from_api_dict(raw_api_data)
        self.assertEqual(issue.key, "ALPHA-1502")
        self.assertEqual(issue.issue_type, "Ad-hoc Task")
        self.assertEqual(issue.status, "DEV To Do")
        self.assertEqual(issue.assignee, "Dana Pham")
        self.assertEqual(issue.components, ["Payment"])
        self.assertIn("wms", issue.labels)

        as_dict = issue.to_dict()
        self.assertEqual(as_dict["key"], "ALPHA-1502")

    def test_jira_adapter_reconciliation_offline(self):
        """Verify JiraAdapter behavior under offline fallback mode."""
        adapter = JiraAdapter(allow_live=False)

        # 1. Existing ticket from cache
        rec = adapter.reconcile_candidate(
            title="Import phiếu thu",
            text="Trao đổi về ALPHA-1502 với Dana",
            project_id="ALPHA"
        )
        self.assertIn(rec["status"], (ReconciliationStatus.EXISTING_ISSUE.value, ReconciliationStatus.FOLLOW_UP.value))
        self.assertEqual(rec["project_key"], "ALPHA")
        self.assertTrue(any(m["key"] == "ALPHA-1502" for m in rec["matched_issues"]))

        # 2. Completed ticket from cache
        rec_closed = adapter.reconcile_candidate(
            title="Phiếu chuyển kho",
            text="Vé BETAPOS-302 đã chuyển kho xong",
            project_id="BETA_POS"
        )
        self.assertEqual(rec_closed["status"], ReconciliationStatus.COMPLETED.value)

        # 3. New Task detection
        rec_new = adapter.reconcile_candidate(
            title="Sửa footer",
            text="Dana đang xin card để làm footer cho kế toán",
            project_id="ALPHA"
        )
        self.assertEqual(rec_new["status"], ReconciliationStatus.NEW_TASK.value)
        self.assertLess(rec_new["duplicate_risk"], 0.3)

    def test_approval_queue_and_human_signoff(self):
        """Verify draft proposal creation, duplicate detection, and human approval gate."""
        queue = ApprovalQueue(db_path=self.db_path, json_export_path=self.json_path)

        case = ContextCase(
            case_id="case_footer_01",
            canonical_title="Alpha Footer Setup",
            project_id="ALPHA",
            source_conversations=["spaces/DEMOSPC0022"],
            source_messages=["msg_test_1"],
            business_background="Hỗ trợ kế toán đối soát nhanh",
            problem_statement="Chuẩn hóa 10 cột footer mặc định",
            expected_behavior="Hiển thị đủ 10 cột tổng hợp",
            confirmed_owner="Dana Pham"
        )

        candidate_issue = JiraIssue(
            key="ALPHA-1501",
            summary="Phiếu thu tạm - Giới hạn số lượng đơn thu là 500",
            issue_type="Task",
            status="In Progress",
            project_key="ALPHA"
        )

        proposal = queue.build_proposal_from_case(
            case,
            suggested_type="Task",
            duplicate_candidates=[candidate_issue]
        )

        self.assertEqual(proposal.candidate_id, "case_footer_01")
        self.assertEqual(proposal.project_key, "ALPHA")
        self.assertEqual(proposal.suggested_assignee, "Dana Pham")
        self.assertEqual(proposal.status, "PENDING_REVIEW")
        self.assertIn("Hỗ trợ kế toán đối soát nhanh", proposal.description)

        # Save to queue
        queue.submit_proposal(proposal)

        # Retrieve and verify
        saved = queue.get_proposal(proposal.proposal_id)
        self.assertIsNotNone(saved)
        self.assertEqual(saved.summary, "Alpha Footer Setup")

        # Human Approval Gate
        approved = queue.approve_proposal(proposal.proposal_id, reviewer="alex.nguyen")
        self.assertEqual(approved.status, "APPROVED")
        self.assertEqual(approved.approved_by, "alex.nguyen")
        self.assertIsNotNone(approved.approved_at)

        # Verify list filter
        approved_list = queue.list_proposals(status="APPROVED")
        self.assertEqual(len(approved_list), 1)

    def test_similarity_scoring(self):
        """Verify token Jaccard similarity scoring."""
        s1 = "Phiếu thu tạm giới hạn 500 đơn"
        s2 = "Phiếu thu tạm giới hạn 500 đơn hàng"
        score = compute_string_similarity(s1, s2)
        self.assertGreater(score, 0.7)

        s3 = "Tối ưu hóa tải trang POS"
        score_diff = compute_string_similarity(s1, s3)
        self.assertLess(score_diff, 0.2)


if __name__ == "__main__":
    unittest.main()
