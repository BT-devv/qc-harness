"""CLI for the shared security gate. Output never contains detected values.

  python -m qc_harness.security scan <path>... [--destination drive] [--project-root DIR]
  python -m qc_harness.security git-staged          # pre-commit: scan staged blobs (destination git)
  python -m qc_harness.security repo-check          # scan every tracked file (hook bypass safety net)
  python -m qc_harness.security exception-propose --path P --kind K --reason R
  python -m qc_harness.security check-instructions  # shared security rules present and identical
  python -m qc_harness.security denylist-add        # owner: block a known-leaked value by HMAC (prompted, not echoed)
"""
import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from .gate import EXCEPTIONS, ROOT, SecurityGate

RULES_BEGIN = "<!-- PAM-SECURITY-RULES:BEGIN v1 -->"
RULES_END = "<!-- PAM-SECURITY-RULES:END v1 -->"


def _workspace() -> Path:
    """Workspace chua Pam. Lay tu config/context.json ("workspace") vi Pam co the nam
    sau nhieu cap thu muc; chi fallback ve ROOT.parent khi registry khong doc duoc."""
    try:
        import json
        value = json.loads((ROOT / "config" / "context.json").read_text(encoding="utf-8")).get("workspace")
        if value:
            return Path(value).expanduser().resolve()
    except Exception:
        pass
    return ROOT.parent


WORKSPACE = _workspace()
INSTRUCTION_FILES = [
    WORKSPACE / "CLAUDE.md",
    WORKSPACE / "AGENTS.md",
    ROOT / "AGENTS.md",
    Path.home() / ".codex" / "AGENTS.md",
    Path.home() / ".gemini" / "GEMINI.md",
]


def _git(*args, cwd=ROOT):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=True).stdout


def _report(decisions):
    blocked = [d for d in decisions if not d.allowed]
    print(json.dumps({"checked": len(decisions), "blocked": len(blocked),
                      "results": [d.as_dict() for d in decisions if d.status != "CLEAN" or d.excepted]},
                     ensure_ascii=False, indent=2))
    return 1 if blocked else 0


def cmd_scan(args):
    gate = SecurityGate()
    root = Path(args.project_root) if args.project_root else None
    return _report([gate.evaluate(Path(p), args.destination, project_root=root) for p in args.paths])


def _scan_git_paths(paths, staged):
    gate = SecurityGate(base=ROOT)
    decisions = []
    for rel in paths:
        data = _git("show", ":" + rel) if staged else (ROOT / rel).read_bytes()
        decisions.append(gate.evaluate(ROOT / rel, "git", data=data, display_path=rel))
    return decisions


def cmd_git_staged(_):
    paths = [p for p in _git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").decode().split("\0") if p]
    code = _report(_scan_git_paths(paths, staged=True))
    if code:
        print("qc_harness.security: commit blocked. Remove the secret/PII, or ask the owner to approve an exception "
              "(python -m qc_harness.security exception-propose ...).", file=sys.stderr)
    return code


def tracked_paths():
    """Paths in .git/index (v2/v3), read directly so the check also runs where subprocesses are barred."""
    import struct
    data = (ROOT / ".git" / "index").read_bytes()
    sig, version, count = data[:4], *struct.unpack(">II", data[4:12])
    if sig != b"DIRC" or version not in (2, 3):
        return [p for p in _git("ls-files", "-z").decode().split("\0") if p]
    pos, paths = 12, []
    for _ in range(count):
        flags = struct.unpack(">H", data[pos + 60:pos + 62])[0]
        extended = version == 3 and flags & 0x4000
        start = pos + 62 + (2 if extended else 0)
        end = data.index(b"\0", start)
        paths.append(data[start:end].decode("utf-8"))
        entry_len = end - pos + 1
        pos += entry_len + (-entry_len % 8)
    return paths


def repo_findings():
    paths = [p for p in tracked_paths() if (ROOT / p).is_file()]
    return _scan_git_paths(paths, staged=False)


def cmd_repo_check(_):
    return _report(repo_findings())


def cmd_exception_propose(args):
    target = (WORKSPACE / args.path) if not Path(args.path).is_absolute() else Path(args.path)
    data = json.loads(EXCEPTIONS.read_text(encoding="utf-8"))
    entry = {
        "id": f"EXC-{len(data['exceptions']) + 1:04d}",
        "path": args.path, "kind": args.kind, "reason": args.reason,
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "status": "PENDING_REVIEW", "proposed_at": datetime.now(timezone.utc).isoformat(),
        "approved_by": None, "approved_at": None,
    }
    data["exceptions"].append(entry)
    EXCEPTIONS.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"proposed": entry["id"], "status": entry["status"]}))
    return 0


def cmd_denylist_add(_):
    """Owner-only: register a known-leaked credential by HMAC (value read without echo, never stored)."""
    import getpass
    import hmac
    import secrets
    path = ROOT / "config" / "security-denylist.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {"schema_version": 1, "salt": secrets.token_hex(16), "hmac_sha256": []}
    value = getpass.getpass("Leaked credential value (not echoed, not stored): ")
    if len(value) < 4:
        print("rejected: value too short", file=sys.stderr)
        return 1
    digest = hmac.new(data["salt"].encode(), value.encode(), hashlib.sha256).hexdigest()
    if digest not in data["hmac_sha256"]:
        data["hmac_sha256"].append(digest)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"denylist_entries": len(data["hmac_sha256"])}))
    return 0


def rules_block(text):
    if RULES_BEGIN not in text or RULES_END not in text:
        return None
    return text.split(RULES_BEGIN, 1)[1].split(RULES_END, 1)[0].strip()


def instruction_status(files=None):
    blocks, out = {}, []
    for f in files or INSTRUCTION_FILES:
        try:
            block = rules_block(Path(f).read_text(encoding="utf-8"))
        except OSError:
            block = None
        out.append({"file": str(f), "present": block is not None})
        if block is not None:
            blocks[str(f)] = hashlib.sha256(block.encode()).hexdigest()[:16]
    for row in out:
        row["sha256"] = blocks.get(row["file"])
    return {"files": out, "identical": len(set(blocks.values())) <= 1,
            "all_present": all(r["present"] for r in out)}


def cmd_check_instructions(_):
    status = instruction_status()
    print(json.dumps(status, indent=2))
    return 0 if status["identical"] and status["all_present"] else 1


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m qc_harness.security")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("paths", nargs="+")
    s.add_argument("--destination", default="git", choices=["git", "drive", "knowledge", "dataset"])
    s.add_argument("--project-root")
    s.set_defaults(fn=cmd_scan)
    sub.add_parser("git-staged").set_defaults(fn=cmd_git_staged)
    sub.add_parser("repo-check").set_defaults(fn=cmd_repo_check)
    e = sub.add_parser("exception-propose")
    e.add_argument("--path", required=True)
    e.add_argument("--kind", required=True)
    e.add_argument("--reason", required=True)
    e.set_defaults(fn=cmd_exception_propose)
    sub.add_parser("check-instructions").set_defaults(fn=cmd_check_instructions)
    sub.add_parser("denylist-add").set_defaults(fn=cmd_denylist_add)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
