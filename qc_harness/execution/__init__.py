"""Gated QC execution: gate, runners (Playwright UI, HTTP API), local fixture runs, evidence records."""
from .evidence import EvidenceError, RunRecord
from .gate import GateResult, RunRequest, evaluate
from .local import check_no_internal_stacktrace, run_local_fixture
from .runner import http_transport, run_external_request

__all__ = ["EvidenceError", "RunRecord", "GateResult", "RunRequest", "evaluate",
           "check_no_internal_stacktrace", "run_local_fixture", "http_transport", "run_external_request"]
