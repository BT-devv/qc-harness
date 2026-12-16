"""Exclusive, append-only artifact revisions with hash chaining; no legacy DB writes."""
import hashlib
import json
import os
import tempfile
from pathlib import Path
from .models import require, digest, now
from qc_harness.knowledge.index import safe_path


class RunStore:
    def __init__(self, root):
        self.root = Path(root).absolute()
        # Reject symlinks in every ancestor; resolve alone would hide them.
        require(not any(p.is_symlink() for p in (self.root, *self.root.parents)), 'symlink store root')
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def create_run(self, project, task, run):
        import re
        require(all(re.fullmatch('[A-Za-z0-9_-]+', x) for x in (project, task, run)), 'unsafe run identity')
        relative = f'{project}/{task}/{run}'
        target = safe_path(self.root, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.mkdir(mode=0o700)  # Duplicate run fails, never truncates.
        return target

    def append(self, run_relative, artifact, payload, revision=1, previous_hash=''):
        require(revision > 0 and artifact.isidentifier(), 'invalid artifact revision/name')
        run = safe_path(self.root, run_relative)
        require(run.is_dir(), 'run missing')
        if revision > 1:
            old = safe_path(run, f'{artifact}.v{revision - 1}.json')
            require(old.is_file(), 'missing prior revision')
            require(digest(json.loads(old.read_text())) == previous_hash, 'prior history changed')
        else:
            require(not previous_hash, 'first revision cannot link unknown history')
        body = {'schema_version': 3, 'artifact': artifact, 'revision': revision, 'previous_hash': previous_hash, 'observed_at': now(), 'payload': payload}
        path = safe_path(run, f'{artifact}.v{revision}.json')
        # Serialize before publication. Link is atomic and refuses existing names.
        encoded = json.dumps(body, indent=2, sort_keys=True).encode('utf-8')
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=run, prefix='.revision-', delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, path, follow_symlinks=False)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return digest(body)

    def read(self, run_relative, artifact, revision):
        require(artifact.isidentifier() and revision > 0, 'invalid artifact revision/name')
        path = safe_path(self.root, f'{run_relative}/{artifact}.v{revision}.json')
        body = json.loads(path.read_text())
        require(body['schema_version'] == 3 and body['artifact'] == artifact and body['revision'] == revision, 'corrupt revision metadata')
        if revision > 1:
            previous = self.read(run_relative, artifact, revision - 1)
            require(digest(previous) == body['previous_hash'], 'history hash mismatch')
        return body

    def rollback_view(self, run_relative, artifact, revision):
        """Read a historical revision. Never delete or rewrite audit history."""
        return self.read(run_relative, artifact, revision)


def read_legacy(data):
    """Preserve raw legacy payload; unknown execution claims remain unverified."""
    return {'schema_version': 3, 'legacy_payload': data, 'legacy_hash': digest(data),
            'status': 'NEEDS_RECONCILIATION', 'application_status': 'NOT_RUN', 'migration': 'READ_ONLY_ADAPTER'}
