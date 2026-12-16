"""Skill and workflow packs: a folder with pack.json, shipped in pam/packs or added under <QC_HARNESS_HOME>/packs."""
import json
from pathlib import Path
from typing import Any, Dict, List

from qc_harness import paths
from qc_harness.qc_team import routing

BUILTIN = Path(__file__).resolve().parent.parent / 'packs'
_REGISTERED = set()


def pack_dirs() -> List[Path]:
    roots = [BUILTIN, paths.home() / 'packs']
    return [p.parent for root in roots if root.is_dir() for p in sorted(root.glob('*/pack.json'))]


def load_packs() -> Dict[str, Dict[str, Any]]:
    packs = {}
    for directory in pack_dirs():
        manifest = json.loads((directory / 'pack.json').read_text(encoding='utf-8'))
        manifest['path'] = str(directory)
        packs[manifest['id']] = manifest
    for pack in packs.values():
        missing = [r for r in pack.get('requires', ()) if r not in packs]
        if missing:
            raise ValueError(f"PACK_DEPENDENCY_MISSING: {pack['id']} needs {missing}")
    return packs


def register_workflows() -> Dict[str, Dict[str, Any]]:
    """Make every pack's task types routable. Safe to call repeatedly."""
    packs = load_packs()
    for pack in packs.values():
        for task_type, spec in pack.get('task_types', {}).items():
            if task_type in _REGISTERED:
                continue
            steps = [routing.Step(s['id'], s['kind'], tuple(tuple(w) for w in s.get('when', ())), s.get('skill', ''))
                     for s in spec['steps']]
            routing.register_task_type(task_type, steps, spec['outcomes'], spec.get('signals', ()),
                                       spec.get('required_inputs', ()), spec.get('reassess_from'))
            _REGISTERED.add(task_type)
    return packs


def skill_sources() -> Dict[str, Path]:
    """Skill name -> folder for every installed pack; a later pack never replaces an earlier one."""
    found: Dict[str, Path] = {}
    for directory in pack_dirs():
        for skill in sorted((directory / 'skills').glob('*/SKILL.md')):
            found.setdefault(skill.parent.name, skill.parent)
    return found


def agent_sources() -> Dict[str, Path]:
    """Subagent name -> definition file (<pack>/agents/<name>.md); a later pack never replaces an earlier one."""
    found: Dict[str, Path] = {}
    for directory in pack_dirs():
        for agent in sorted((directory / 'agents').glob('*.md')):
            found.setdefault(agent.stem, agent)
    return found


def pack_knowledge() -> List[Dict[str, Any]]:
    rows = []
    for name, pack in load_packs().items():
        relative = pack.get('knowledge')
        if relative:
            path = Path(pack['path']) / relative
            for line in path.read_text(encoding='utf-8').splitlines():
                if line.strip():
                    rows.append({**json.loads(line), 'pack': name, 'pack_version': pack['version']})
    return rows
