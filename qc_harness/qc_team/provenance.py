"""Scope-aware reconciliation: explicit supersession, never mtime/title precedence."""
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path, PurePosixPath
from .models import require, timestamp, digest
from qc_harness.quality.safety.policy import parse_simple_yaml
from qc_harness.paths import HOME

ROOT = HOME


class ProjectRegistry:
    def __init__(self, context_path=ROOT / 'config/context.json', sources_path=ROOT / 'config/project-sources.yaml'):
        self.context_path = Path(context_path)
        self.sources_path = Path(sources_path)

    def resolve(self, alias):
        context = json.loads(self.context_path.read_text())
        require(context.get('enabled') is True, 'context disabled')
        sources = parse_simple_yaml(self.sources_path.read_text())['projects']
        matches = []
        for project, cfg in context['projects'].items():
            meta = sources.get(project, {})
            # root/approved_root co the la duong dan nhieu doan (vd "<group>/<root>")
            # sau khi workspace duoc tai cau truc; nhan ca ten thu muc tran de alias
            # dang ten-thu-muc-tran van phan giai duoc.
            roots = [cfg['root'], meta.get('approved_root')]
            aliases = {project, meta.get('jira_key')}
            for r in roots:
                if r:
                    aliases.add(r)
                    aliases.add(PurePosixPath(str(r)).name)
            if alias and alias.casefold() in {str(a).casefold() for a in aliases if a}:
                matches.append((project, cfg, meta))
        require(len(matches) == 1, 'unknown or ambiguous project; discovery/clarification required')
        project, cfg, meta = matches[0]
        require(cfg['root'] in context['approved_roots'], 'project root unapproved')
        from qc_harness.knowledge.index import safe_path
        root = safe_path(Path(context['workspace']).resolve(), cfg['root'])
        require(root.is_dir(), 'project root unavailable')
        return {'project_id': project, 'project_root': str(root), 'jira_project_key': meta.get('jira_key') or '',
                'external_ai_allowed': context.get('external_ai_allowed') is True,
                'subtrees': cfg.get('subtrees', []), 'baseline_files': cfg.get('baseline_files', []),
                'governance_files': cfg.get('governance_files', [])}


def reconcile(project, rule_id, scope, sources, as_is='UNKNOWN', to_be_by_source=None, at=None):
    at = at or datetime.now(timezone.utc)
    require(at.tzinfo is not None, 'aware reconciliation time required')
    require(len({s.source_id for s in sources}) == len(sources), 'duplicate source IDs')
    candidates = [s for s in sources if s.project_id == project and scope in s.scope and rule_id in (s.rule_ids or (s.source_id,))]
    eligible = [s for s in candidates if s.kind in {'REQUIREMENT', 'CR', 'PO_DECISION'}
                and s.approval_status == 'APPROVED' and s.effective_at
                and timestamp(s.effective_at) <= at and timestamp(s.observed_at) <= at and s.label == 'VERIFIED_FACT']
    superseded = {old for s in eligible for old in s.supersedes}
    active = [s for s in eligible if s.source_id not in superseded]
    values = to_be_by_source or {}
    ready = len(active) == 1 and active[0].source_id in values
    return {'rule_id': rule_id, 'as_is': as_is,
            'to_be': values[active[0].source_id] if ready else 'UNKNOWN',
            'source_refs': [s.source_id for s in candidates],
            'selected_source': active[0].source_id if ready else None,
            'conflict': len(candidates) > 1, 'superseded': sorted(superseded),
            'oracle_status': 'CONFIRMED' if ready else 'NEEDS_RECONCILIATION', 'last_verified_at': at.isoformat()}


def cache_key(project, source_hash, topic, permission_scope):
    return digest([project, source_hash, topic, sorted(permission_scope)])


def duplicate_candidates(issue_key, corrections, jira_readback=None):
    """No creation decision from absence of text. Corrections trigger read-only check."""
    refs = [c for c in corrections if c.get('issue_key') == issue_key]
    return {'issue_key': issue_key, 'correction_refs': refs,
            'status': 'JIRA_READBACK_REQUIRED' if jira_readback is None else 'READBACK_AVAILABLE',
            'creation_allowed': False, 'jira_readback': jira_readback}
