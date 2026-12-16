"""Finite workflow with required gate decisions, explicit rollback and resume."""
from dataclasses import dataclass, field
from .models import State, require, now
from .gates import GateDecision

MAIN = list(State)[:14]
BRANCHES = {State.BLOCKED, State.PARTIALLY_READY, State.AWAITING_APPROVAL, State.STALE, State.NEEDS_RECONCILIATION}
GATE_NAMES = {State.SCOPE_READY: 'INTAKE', State.IMPACT_ANALYZED: 'IMPACT', State.PLAN_REVIEWED: 'PLAN', State.CASES_REVIEWED: 'CASES', State.EXECUTION_READY: 'PREFLIGHT', State.RUNNING: 'PREFLIGHT', State.RESULT_REVIEW: 'RESULT', State.REPORTED: 'REPORT', State.HANDOFF: 'HANDOFF'}
GATED = {State.SCOPE_READY, State.IMPACT_ANALYZED, State.PLAN_REVIEWED, State.CASES_REVIEWED, State.EXECUTION_READY, State.RUNNING, State.RESULT_REVIEW, State.REPORTED, State.HANDOFF}


@dataclass
class Workflow:
    task_id: str
    state: State = State.NEW
    history: list = field(default_factory=list)
    task_type: str = 'FEATURE_TEST'

    def transition(self, target, decision=None, reason=''):
        target = State(target)
        require(target != self.state, 'duplicate transition')
        require(self.state != State.CANCELLED, 'cancelled is terminal')
        if target == State.CANCELLED:
            require(bool(reason), 'cancellation reason required')
        elif target in BRANCHES:
            require(bool(reason), 'branch reason required')
        elif self.state in BRANCHES or self.state == State.HANDOFF:
            require(target in {State.DISCOVERY, State.SOURCE_RECONCILIATION, State.CLARIFICATION}, 'resume must revalidate')
            require(bool(reason), 'resume reason required')
        elif self.state in MAIN:
            index = MAIN.index(self.state)
            forward = index + 1 < len(MAIN) and target == MAIN[index + 1]
            skip_runtime = self.state == State.SOURCE_RECONCILIATION and target == State.CLARIFICATION
            back = target in MAIN and MAIN.index(target) < index and bool(reason)
            design_report = self.task_type == 'TEST_DESIGN_ONLY' and self.state == State.CASES_REVIEWED and target == State.RESULT_REVIEW
            require(forward or skip_runtime or back or design_report, 'illegal state transition')
        else:
            require(False, 'unsupported state')
        if target in GATED:
            require(isinstance(decision, GateDecision) and decision.allowed and decision.gate == GATE_NAMES[target] and decision.task_id == self.task_id and bool(decision.artifact_hash), 'target/task/artifact bound ready gate required')
        self.history.append({'from': self.state.value, 'to': target.value, 'reason': reason, 'observed_at': now(), 'gate': decision.status if decision else None})
        self.state = target

    def resume(self):
        self.transition(State.STALE, reason='new session: previous evidence requires revalidation')
