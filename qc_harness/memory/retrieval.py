"""Selective retrieval: a small, scoped, still-valid set of guidance, never the whole memory.

An entry must be PROMOTED, belong to the task's project or the shared scope, match the query, and still have
valid evidence. Everything left out for a reason is reported as withheld, so silence is never mistaken for
absence. Results are guidance only: they do not define expected behaviour for a test.
"""
import json
import math
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence

from qc_harness.knowledge.index import normalize

from .store import ExperienceStore, MemoryStoreError, now

# Words every QC task shares say nothing about which lesson applies.
STOPWORDS = frozenset('va la cua cho cac mot nhung voi trong the and for with from that this retest test bug loi'.split())
MIN_COVERAGE = 0.4  # share of the query's terms an entry must contain; one common word is not a match
_PUBLIC = ('entry_id', 'project', 'scope', 'layer', 'kind', 'epistemic', 'status', 'title', 'claim', 'root_cause',
           'resolution', 'applies_when', 'avoid_when', 'confidence', 'approver', 'verified_at')


def terms(text: str) -> List[str]:
    return [t for t in re.findall(r'[\w-]+', normalize(text)) if len(t) > 1 and t not in STOPWORDS][:30]


def _score(query: Sequence[str], text: str, document_frequency: Counter, total: int) -> float:
    counts = Counter(re.findall(r'[\w-]+', text))
    if sum(term in counts for term in query) < max(1, math.ceil(len(set(query)) * MIN_COVERAGE)):
        return 0.0
    score = 0.0
    for term in query:
        hits = counts.get(term, 0)
        if hits:
            rarity = math.log(1 + total / (1 + document_frequency[term]))
            score += rarity * hits / (hits + 1.5)
    return score


def retrieve(store: ExperienceStore, project: str, query: str, task_type: Optional[str] = None, limit: int = 5,
             budget_chars: int = 3000, include_unverified: bool = False, task_id: Optional[str] = None) -> Dict[str, Any]:
    if not 1 <= limit <= 20 or not 200 <= budget_chars <= 20000:
        raise MemoryStoreError('RETRIEVAL_BOUNDS')
    wanted = terms(query)
    scope_project = store._project(project)
    if not wanted:
        raise MemoryStoreError('QUERY_TERMS_REQUIRED')
    clause, args = store.visible_clause(project)
    statuses = ('PROMOTED', 'VERIFIED', 'CANDIDATE') if include_unverified else ('PROMOTED',)
    # Disputed and outdated guidance is searched too, so that its absence can be explained.
    searched = statuses + ('CONFLICTED', 'OUTDATED')
    marks = ','.join('?' * len(searched))
    with store._read() as db:
        rows = db.execute(f'''SELECT e.*,
              (SELECT COUNT(*) FROM uses u WHERE u.entry_id=e.entry_id AND u.verdict='HELPED') AS helped,
              (SELECT COUNT(*) FROM uses u WHERE u.entry_id=e.entry_id AND u.verdict='MISLEADING') AS misleading
              FROM entries e WHERE {clause} AND e.status IN ({marks})''', (*args, *searched)).fetchall()
    frequency = Counter(t for row in rows for t in set(re.findall(r'[\w-]+', row['normalized'])))
    ranked = []
    for row in rows:
        score = _score(wanted, row['normalized'], frequency, len(rows))
        if not score:
            continue
        types = json.loads(row['task_types'])
        if task_type and types:
            score += 1.5 if task_type in types else -1.0
        score += 0.5 * min(row['helped'], 3) - 1.5 * row['misleading']
        score += {'HIGH': 0.4, 'MEDIUM': 0.2}.get(row['confidence'], 0)
        ranked.append((score, row))
    ranked.sort(key=lambda item: (-item[0], item[1]['entry_id']))
    selected, withheld, used = [], [], 0
    for score, row in ranked:
        reason = ''
        if row['status'] in ('CONFLICTED', 'OUTDATED'):
            reason = row['status']
        elif row['expires_at'] and row['expires_at'] <= now():
            reason = 'EXPIRED'
        elif len(selected) >= limit:
            reason = 'LIMIT'
        else:
            entry = store.get(row['entry_id'])
            stale = [r['state'] for r in entry['sources'] if r['role'] != 'COUNTER_EVIDENCE' and r['state'] in ('CHANGED', 'MISSING')]
            if stale:
                reason = 'SOURCE_' + stale[0]
            else:
                item = {k: entry[k] for k in _PUBLIC if entry.get(k)}
                size = len(json.dumps(item, ensure_ascii=False))
                if used + size > budget_chars:
                    reason = 'CONTEXT_BUDGET'
                else:
                    used += size
                    item.update(score=round(score, 2), guidance_only=True, usable_as_test_oracle=False,
                                unverified=row['status'] != 'PROMOTED',
                                sources=[{'uri': r['uri'], 'locator': r['locator'], 'role': r['role'], 'trust': r['trust'],
                                          'state': r['state']} for r in entry['sources'] if r['project'] in (scope_project, '*')])
                    selected.append(item)
        if reason:
            withheld.append({'entry_id': row['entry_id'], 'reason': reason})
    if task_id and selected:
        for item in selected:
            store.record_use(item['entry_id'], 'RETRIEVED', task_id)
    return {'project': scope_project, 'query_terms': wanted, 'items': selected, 'withheld': withheld[:limit],
            'matched': len(ranked), 'context_chars': used, 'notice': 'Guidance only. Read the cited sources; memory is never a test oracle.'}
