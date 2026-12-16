"""Backup and restore of a deployment. Restore only fills an empty home, so it can never overwrite history."""
import hashlib
import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

from qc_harness import __version__, paths
from qc_harness.security.scanner import scan_file
from qc_harness.workspace import load as load_workspace

MANIFEST = 'BACKUP.json'
STATE_TREES = ('pilots',)


class BackupError(RuntimeError):
    pass


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def create(destination: Path) -> Dict[str, Any]:
    target = Path(destination).expanduser().resolve()
    home = paths.home().resolve()
    if target.exists():
        raise BackupError('BACKUP_TARGET_EXISTS')
    if target == home or home in target.parents:
        raise BackupError('BACKUP_INSIDE_HOME')
    config = paths.config_dir()
    leaked = [p.name for p in config.glob('*') if p.is_file() and scan_file(p).credentials]
    if leaked:
        raise BackupError('BACKUP_BLOCKED_CREDENTIAL_IN_CONFIG: ' + ','.join(sorted(leaked)))
    target.mkdir(parents=True, mode=0o700)
    (target / 'config').mkdir()
    for item in sorted(config.glob('*')):
        if item.is_file():
            shutil.copy2(item, target / 'config' / item.name)
    state = target / '.pam'
    state.mkdir(mode=0o700)
    for database in sorted(paths.state_dir().glob('*.sqlite3')):
        source = sqlite3.connect(f'file:{database}?mode=ro', uri=True)
        copy = sqlite3.connect(str(state / database.name))
        try:
            source.backup(copy)
        finally:
            copy.close()
            source.close()
        (state / database.name).chmod(0o600)
    for tree in STATE_TREES:
        if (paths.state_dir() / tree).is_dir():
            shutil.copytree(paths.state_dir() / tree, state / tree, symlinks=True)
    files = {str(p.relative_to(target)): _sha(p) for p in sorted(target.rglob('*')) if p.is_file()}
    manifest = {'pam_version': __version__, 'workspace_id': load_workspace().workspace_id,
                'created_at': datetime.now(timezone.utc).isoformat(), 'files': files}
    (target / MANIFEST).write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    (target / MANIFEST).chmod(0o600)
    return {'status': 'CREATED', 'path': str(target), 'files': len(files), 'workspace_id': manifest['workspace_id']}


def verify(source: Path) -> Dict[str, Any]:
    root = Path(source).expanduser().resolve()
    manifest = json.loads((root / MANIFEST).read_text(encoding='utf-8'))
    present = {str(p.relative_to(root)) for p in root.rglob('*') if p.is_file() and p.name != MANIFEST}
    problems = sorted(set(manifest['files']) ^ present)
    problems += [name for name, digest in manifest['files'].items() if (root / name).is_file() and _sha(root / name) != digest]
    return {'status': 'VALID' if not problems else 'CORRUPT', 'problems': problems[:20], 'files': len(manifest['files']),
            'workspace_id': manifest['workspace_id'], 'pam_version': manifest['pam_version']}


def restore(source: Path, home: Path) -> Dict[str, Any]:
    report = verify(source)
    if report['status'] != 'VALID':
        raise BackupError('BACKUP_CORRUPT')
    target = Path(home).expanduser().resolve()
    if target.exists() and any(target.iterdir()):
        raise BackupError('RESTORE_TARGET_NOT_EMPTY')
    root = Path(source).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    for tree in ('config', '.pam'):
        shutil.copytree(root / tree, target / tree, symlinks=True)
    (target / '.pam').chmod(0o700)
    return {'status': 'RESTORED', 'home': str(target), 'workspace_id': report['workspace_id']}
