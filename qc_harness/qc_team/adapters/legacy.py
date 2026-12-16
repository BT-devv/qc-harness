"""Reuse legacy router decisions. This adapter never executes generated scripts."""
from qc_harness.qc_team.storage import read_legacy


def route_existing(registry, **query):
    from qc_harness.qc_engine.router import SmartReuseRouter
    decision = SmartReuseRouter(registry).route(**query)
    return {'action': decision.action.value, 'reason': decision.reason,
            'category': 'AUTOMATION_CODE_VALIDATION', 'application_status': 'NOT_RUN',
            'live_action_policy_required': True}


def import_result(data):
    return read_legacy(data)
