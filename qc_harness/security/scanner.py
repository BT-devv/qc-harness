"""Shared credential / PII detector. Reports kinds and locations, never values.

Credentials are high-confidence findings that block every export/ingest path.
PII is a separate category whose handling depends on destination and scope
(see qc_harness.security.gate). Formats that cannot be read are reported as
UNSCANNABLE so callers apply a fail-safe policy instead of assuming clean.
"""
import base64
import binascii
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from qc_harness.paths import config_dir
from qc_harness.workspace import load as load_workspace

CREDENTIAL = "CREDENTIAL"
PII = "PII"

TEXT_SUFFIXES = {
    ".md", ".txt", ".csv", ".tsv", ".json", ".ndjson", ".yaml", ".yml", ".toml", ".ini", ".cfg",
    ".env", ".html", ".htm", ".xml", ".py", ".js", ".cjs", ".mjs", ".ts", ".tsx", ".sh", ".zsh",
    ".plist", ".sql", ".feature", ".gitignore", ".rules", ".lock", ".css", "",
}
OFFICE_SUFFIXES = {".docx", ".xlsx", ".pptx"}
MAX_BYTES = 20_000_000

_V = r"[A-Za-z0-9._~+/=-]"
CREDENTIAL_PATTERNS: List[Tuple[str, "re.Pattern"]] = [
    ("PRIVATE_KEY", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("ATLASSIAN_TOKEN", re.compile(r"\bATATT[A-Za-z0-9_=-]{20,}")),
    ("GOOGLE_OAUTH_TOKEN", re.compile(r"\bya29\.[A-Za-z0-9_-]{20,}")),
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("GITHUB_TOKEN", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("SLACK_TOKEN", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("URL_CREDENTIALS", re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s:/@]+:(?P<v>[^\s@/]{3,})@")),
    ("BEARER_TOKEN", re.compile(r"(?i)\bbearer\s+(?P<v>" + _V + r"{20,})")),
    ("SECRET_ASSIGNMENT", re.compile(
        r"(?i)\b(?:api[_-]?key|api[_-]?token|access[_-]?token|refresh[_-]?token|id[_-]?token|client[_-]?secret|"
        r"secret[_-]?key|auth[_-]?token|jira[_-]?api[_-]?token|jira[_-]?token|private[_-]?key|pat)"
        r"[\"'`]?\s*[:=]\s*[\"'`]?(?P<v>" + _V + r"{16,})")),
    ("PASSWORD_ASSIGNMENT", re.compile(
        r"(?i)(?<![\w-])(?:password|passwd|pwd|portal_pass|mật khẩu|mat khau|mat_khau)(?![\w-])"
        r"[\"'`*]*\s*[:=]\s*[*\"'`]*\s*(?P<v>[^\s\"'`,;|)(<>\]\[{}]{3,})")),
    ("CREDENTIAL_PAIR", re.compile(
        r"(?i)(?:tài khoản|tai khoan|account|login|đăng nhập|dang nhap|username|user|credentials?)"
        r"[^\n`]{0,40}`(?P<u>[^`\s]{2,})`\s*/\s*`(?P<v>[^`\s]{3,})`")),
    ("PHONE_PASSWORD_PAIR", re.compile(
        r"(?<![\w.+-])(?:\+?84|0)[35789]\d{8}`?\s*/\s*`?(?P<v>(?=[^\s`|,]*[^\w\s])[^\s`|,]{4,})")),
]

PII_PATTERNS: List[Tuple[str, "re.Pattern"]] = [
    ("PHONE_VN", re.compile(r"(?<![\w.+-])(?:\+?84|0)[35789]\d{8}(?![\w])")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@(?P<d>[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)\b")),
    ("NATIONAL_ID", re.compile(r"(?i)(?:cccd|cmnd|căn cước|can cuoc)\D{0,15}(?<!\d)(?:\d{9}|\d{12})(?!\d)")),
    ("BANK_ACCOUNT", re.compile(r"(?i)(?:stk|số tài khoản|so tai khoan)\D{0,10}(?<!\d)\d{6,19}(?!\d)")),
]

NON_PERSONAL_EMAIL = re.compile(
    r"(?i)(?:^|\.)(?:" + "".join(re.escape(d) + "|" for d in load_workspace().internal_domains) +
    r"example\.(?:com|org|net)|test|invalid|local|localhost|internal|"
    r"meeting\.bot|users\.noreply\.github\.com|anthropic\.com)$")
SYNTHETIC_PHONE = re.compile(
    r"^(?:\+?84|0)(?:[35789](\d)\1{7}|[35789]12345678|[35789]00000\d{3}|900000001|987654321|912345678|901234567)$")
# Structural placeholders: apply to every kind, including passwords.
PLACEHOLDER = re.compile(
    r"(?i)^(?:[<{$%]|\*+$|x{3,}|\.{3}|…)|\$\{|<[^>]*>|\{\{|your[_-]?|placeholder|changeme|change_me|"
    r"redacted|masked|xxxx|process\.env|os\.environ|getenv|keychain|"
    r"^(?:true|false|null|none|undefined|string|str|pass|password|passwd|pwd|secret|token|user|username|value|"
    r"required|optional|empty|n/?a|tbd|todo|hidden|synthetic)$|^pass(?:word)?\d{0,4}$")
# Fixture markers: only for token-like kinds. Real staging passwords such as "Test@123" must still block.
FAKE_TOKEN = re.compile(r"(?i)example|dummy|fake|sample|synthetic|mock|test|secret|1234567890|abcdef")
TOKEN_KINDS = {"BEARER_TOKEN", "SECRET_ASSIGNMENT", "URL_CREDENTIALS"}
IDENTIFIER = re.compile(r"^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$")  # account ids like WH_PICKER_01


def _synthetic_digits(digits: str) -> bool:
    d = re.sub(r"\D", "", digits)
    asc = "01234567890123456789"
    return len(set(d)) <= 2 or d in asc or d in asc[::-1]


@dataclass(frozen=True)
class Finding:
    kind: str
    category: str
    location: str  # "line N" or "<office part>"

    def as_dict(self):
        return {"kind": self.kind, "category": self.category, "location": self.location}


@dataclass(frozen=True)
class ScanResult:
    scannable: bool
    findings: Tuple[Finding, ...] = ()
    reason: str = ""

    @property
    def credentials(self):
        return [f for f in self.findings if f.category == CREDENTIAL]

    @property
    def pii(self):
        return [f for f in self.findings if f.category == PII]


def _is_placeholder(value: str) -> bool:
    if not value or PLACEHOLDER.search(value):
        return True
    if len(set(value)) <= 2:
        return True
    return _is_fake_pat(value)


def _is_fake_pat(value: str) -> bool:
    """Jira PAT = base64("<numeric id>:<random>"). An all-zero id is never issued: synthetic fixture."""
    try:
        decoded = base64.b64decode(value + "=" * (-len(value) % 4), validate=False)
    except (binascii.Error, ValueError):
        return False
    head = decoded.split(b":", 1)[0]
    return len(head) >= 6 and set(head) == {ord("0")}


def _code_reference(line: str, match: "re.Match") -> bool:
    """`password = page.getByLabel(...)`, `password=password` and similar are code, not secrets."""
    value = match.group("v")
    tail = line[match.end():match.end() + 1]
    if tail in ("(", "[", "."):
        return True
    if re.fullmatch(r"(?:self|this|page|args|cfg|config|env|os|request|form|data|row|user|item)\.[\w.]+", value):
        return True
    key = re.match(r"(?i)\W*([a-z_]+)", match.group(0))
    return bool(key and value.lower() == key.group(1).lower())


def _denylist():
    """HMAC-SHA256 digests of credentials known to be leaked (config/security-denylist.json).

    Lets the owner block a known value anywhere (e.g. a shared dev password in a table
    with no keyword) without storing it in plaintext. Populated by the owner only.
    """
    import hashlib
    import hmac
    import json
    import os
    path = Path(os.environ.get("PAM_SECURITY_DENYLIST") or config_dir() / "security-denylist.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    digests = {d for d in data.get("hmac_sha256", []) if isinstance(d, str)}
    if not digests or not data.get("salt"):
        return None
    salt = data["salt"].encode()
    return lambda token: hmac.new(salt, token.encode(), hashlib.sha256).hexdigest() in digests


TOKEN_SPLIT = re.compile(r"[\s`'\"|,;()\[\]{}<>]+")


def scan_text(text: str, location_prefix: str = "") -> List[Finding]:
    findings: List[Finding] = []
    seen = set()
    denied = _denylist()
    for lineno, line in enumerate(text.splitlines(), 1):
        if denied is not None:
            loc = location_prefix or f"line {lineno}"
            if any(len(t) >= 4 and denied(t) for t in TOKEN_SPLIT.split(line[:20000])) and ("KNOWN_LEAKED", loc) not in seen:
                seen.add(("KNOWN_LEAKED", loc))
                findings.append(Finding("KNOWN_LEAKED_CREDENTIAL", CREDENTIAL, loc))
        if len(line) > 20000:
            line = line[:20000]
        loc = location_prefix or f"line {lineno}"
        for kind, pattern in CREDENTIAL_PATTERNS:
            for m in pattern.finditer(line):
                if "v" in pattern.groupindex:
                    value = m.group("v")
                    if _is_placeholder(value) or (kind in TOKEN_KINDS and FAKE_TOKEN.search(value)):
                        continue
                    if kind == "CREDENTIAL_PAIR" and IDENTIFIER.match(value):
                        continue
                    if kind == "PASSWORD_ASSIGNMENT" and _code_reference(line, m):
                        continue
                    if kind == "CREDENTIAL_PAIR" and _is_placeholder(m.group("u")):
                        continue
                key = (kind, loc)
                if key not in seen:
                    seen.add(key)
                    findings.append(Finding(kind, CREDENTIAL, loc))
        for kind, pattern in PII_PATTERNS:
            for m in pattern.finditer(line):
                if kind == "PHONE_VN" and SYNTHETIC_PHONE.match(m.group(0)):
                    continue
                if kind == "EMAIL" and NON_PERSONAL_EMAIL.search(m.group("d")):
                    continue
                if kind in ("NATIONAL_ID", "BANK_ACCOUNT") and _synthetic_digits(m.group(0)[-12:]):
                    continue
                key = (kind, loc)
                if key not in seen:
                    seen.add(key)
                    findings.append(Finding(kind, PII, loc))
    return findings


def _office_text(data: bytes) -> Iterable[Tuple[str, str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if name.endswith(".xml") and not name.startswith(("[Content_Types]", "_rels/", "docProps/")):
                xml = z.read(name).decode("utf-8", "ignore")
                text = re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n").replace("</a:p>", "\n").replace("</row>", "\n"))
                yield name, text


def scan_bytes(data: bytes, suffix: str) -> ScanResult:
    suffix = suffix.lower()
    if len(data) > MAX_BYTES:
        return ScanResult(False, reason="TOO_LARGE")
    if suffix in OFFICE_SUFFIXES:
        try:
            findings = []
            for part, text in _office_text(data):
                findings.extend(scan_text(text, location_prefix=part))
            return ScanResult(True, tuple(findings))
        except (zipfile.BadZipFile, KeyError, RuntimeError):
            return ScanResult(False, reason="UNREADABLE_OFFICE")
    if suffix in TEXT_SUFFIXES or b"\x00" not in data[:8192]:
        if b"\x00" in data[:8192]:
            return ScanResult(False, reason="BINARY")
        return ScanResult(True, tuple(scan_text(data.decode("utf-8", "ignore"))))
    return ScanResult(False, reason="UNSUPPORTED_FORMAT")


def scan_file(path: Path) -> ScanResult:
    path = Path(path)
    try:
        if path.stat().st_size > MAX_BYTES:
            return ScanResult(False, reason="TOO_LARGE")
        data = path.read_bytes()
    except OSError:
        return ScanResult(False, reason="UNREADABLE")
    suffix = path.suffix if path.suffix else ("." + path.name.lstrip(".") if path.name.startswith(".") else "")
    if path.suffix.lower() in {".pdf", ".doc", ".xls", ".ppt", ".zip", ".png", ".jpg", ".jpeg", ".gif",
                               ".webp", ".mp4", ".mov", ".apk", ".ipa", ".bin", ".sqlite3", ".db"}:
        return ScanResult(False, reason="UNSUPPORTED_FORMAT")
    return scan_bytes(data, suffix)
