"""Mask credential values in run artifacts before they are stored.

Why this exists: Playwright traces and network logs record request headers verbatim, so a run that
touches an authenticated API writes `Authorization: Bearer <jwt>` into its own evidence. The gate's
credential scanner caught that correctly and quarantined the files, which marked every such run
ERROR - so the run reported nothing, and the fix of "stop keeping traces" would have thrown away the
evidence instead of cleaning it.

The oracle here is the scanner itself, not a second pattern list: a line is rewritten only when
`scan_text` reports a credential on it, and the rewrite is kept only when a re-scan of the new line
comes back clean. So this can never weaken detection - at worst it declines to mask, and the file
goes to quarantine exactly as before. It also means a false positive gets masked rather than
quarantining the whole run; that costs one word of an error message and is reported in the count.

Values are never logged, returned or stored anywhere by this module: only how many lines changed.
"""
import io
import re
import zipfile
from pathlib import Path
from typing import Dict, Tuple

from qc_harness.security.scanner import CREDENTIAL, CREDENTIAL_PATTERNS, scan_text

MASK = "<redacted>"
# Kinds whose match is only the FIRST LINE of a multi-line secret. Masking that line removes the
# header and nothing else - the key material stays in the file and the re-scan comes back clean,
# which would turn "quarantine this" into "looks fine now". These are never masked: the file goes
# to quarantine, as it did before.
NEVER_MASK = ("PRIVATE_KEY",)
# Text that lives inside a Playwright trace archive. Resources are response bodies - a login response
# carries the token - so they are rewritten too.
ZIP_TEXT_SUFFIXES = (".trace", ".network", ".json", ".txt", ".md", ".jsonl", "")
MAX_BYTES = 20_000_000


def _mask_line(line: str) -> str:
    """Replace the value of every credential pattern that matches this line."""
    spans = []
    for kind, pattern in CREDENTIAL_PATTERNS:
        if kind in NEVER_MASK:
            continue
        for m in pattern.finditer(line):
            spans.append(m.span("v") if "v" in pattern.groupindex else m.span())
    if not spans:
        return line
    out, last = [], 0
    for start, end in sorted(spans):
        if start < last:            # overlapping matches: the first mask already covers it
            continue
        out.append(line[last:start])
        out.append(MASK)
        last = end
    out.append(line[last:])
    return "".join(out)


def redact_text(text: str) -> Tuple[str, int]:
    """Return the text with credential values masked, and how many lines were rewritten."""
    changed = 0
    lines = text.splitlines(keepends=True)
    for i, raw in enumerate(lines):
        body = raw.rstrip("\r\n")
        found = [f for f in scan_text(body) if f.category == CREDENTIAL]
        if not body or not found:
            continue
        if any(f.kind in NEVER_MASK for f in found):
            continue                # multi-line secret: masking one line would hide it, not remove it
        masked = _mask_line(body)
        if masked == body or [f for f in scan_text(masked) if f.category == CREDENTIAL]:
            continue                # could not clean it: leave it for quarantine, do not pretend
        lines[i] = masked + raw[len(body):]
        changed += 1
    return ("".join(lines), changed) if changed else (text, 0)


def _redact_zip(path: Path) -> int:
    """Rewrite the text members of an archive in place. A zip is not scanned, so a token inside one
    would otherwise stay stored forever without anyone being told."""
    try:
        with zipfile.ZipFile(path) as z:
            members = [(i, z.read(i.filename)) for i in z.infolist() if not i.is_dir()]
    except (zipfile.BadZipFile, OSError, RuntimeError):
        return 0
    changed, rebuilt = 0, []
    for info, data in members:
        suffix = Path(info.filename).suffix.lower()
        if suffix in ZIP_TEXT_SUFFIXES and b"\x00" not in data[:8192] and len(data) <= MAX_BYTES:
            text, n = redact_text(data.decode("utf-8", "ignore"))
            if n:
                data, changed = text.encode("utf-8"), changed + n
        rebuilt.append((info, data))
    if not changed:
        return 0
    tmp = path.with_suffix(path.suffix + ".redacting")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as out:
            for info, data in rebuilt:
                out.writestr(info.filename, data)
        tmp.replace(path)
    except OSError:
        tmp.unlink(missing_ok=True)
        return 0
    return changed


def redact_file(path: Path) -> int:
    """Mask credential values in one file in place. Returns the number of lines rewritten."""
    path = Path(path)
    try:
        if not path.is_file() or path.stat().st_size > MAX_BYTES:
            return 0
        data = path.read_bytes()
    except OSError:
        return 0
    if path.suffix.lower() == ".zip":
        return _redact_zip(path)
    if b"\x00" in data[:8192]:
        return 0                     # binary: nothing to rewrite safely
    text, changed = redact_text(data.decode("utf-8", "ignore"))
    if not changed:
        return 0
    try:
        path.write_text(text, encoding="utf-8")
    except OSError:
        return 0
    return changed


def redact_tree(root: Path) -> Dict[str, int]:
    """Mask credential values everywhere under `root`. Reports counts only, never values."""
    files = lines = 0
    for path in sorted(Path(root).rglob("*")):
        if not path.is_file():
            continue
        n = redact_file(path)
        if n:
            files += 1
            lines += n
    return {"files": files, "lines": lines}
