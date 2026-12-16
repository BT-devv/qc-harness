"""Explicitly invoked local-only discovery; enforces existing context.json policy."""
from qc_harness.knowledge.index import KnowledgeIndex
from qc_harness.qc_team.provenance import ProjectRegistry


def discover(alias, topic, category=None, index=None, registry=None):
    project = (registry or ProjectRegistry()).resolve(alias)
    # Uses the existing local refresh/permissions/parser; does not broaden formats.
    dossier = (index or KnowledgeIndex()).dossier(project['project_id'], topic, category)
    return {'project': project, 'dossier': dossier, 'external_transfer': 'PROHIBITED',
            'limitations': ['Markdown/TXT only; unsupported formats are not read', 'Jira/thread readback requires separately configured read-only adapter']}
