"""Phan loai host cho browser automation (Webwright/CUAWright) — ban Python cua guard trong du an.

Luat goc: chi DEV/STG da khai; PRODUCTION CAM TUYET DOI.
Mau host Production: khoa "production" trong config/webwright-hosts.json.

Ba ket qua:
  PROD     -> host Production, cam tuyet doi, dung ngay.
  UNKNOWN  -> host la, chua khai trong config/webwright-hosts.json, dung ngay.
  ALLOWED  -> host DEV/STG da khai.

Deny-by-default: chi ALLOWED moi di duoc. Host Production tuong lai va host la
deu bi chan ma khong can cap nhat blacklist.
"""
import json
import os
import re
from pathlib import Path

PROD = "PROD"
ALLOWED = "ALLOWED"
UNKNOWN = "UNKNOWN"

# Mau host Production doc tu config (khoa "production" trong webwright-hosts.json), khong viet cung
# trong code: moi deployment co ten mien rieng. Thieu khoa => khong co mau PROD nao, nhung guard van
# deny-by-default (host chua khai => UNKNOWN => dung), nen thieu cau hinh khong mo duong toi PROD.
#   absolute        : khop la PROD, khong ngoai le.
#   unless_labelled : ten mien dung chung PROD va DEV/STG — chi PROD khi host KHONG mang nhan
#                     .dev./.stg. ('pos.app.x.com' = PROD, 'pos.dev.app.x.com' = DEV).
_PATTERNS = {}


def _patterns(config_path=None):
    path = Path(config_path or os.environ.get("PAM_WW_HOSTS") or _CONFIG)
    key = str(path)
    if key not in _PATTERNS:
        try:
            prod = json.loads(path.read_text(encoding="utf-8")).get("production", {})
        except (OSError, ValueError):
            prod = {}
        _PATTERNS[key] = (tuple(re.compile(rx, re.I) for rx in prod.get("absolute", ())),
                          tuple(re.compile(rx, re.I) for rx in prod.get("unless_labelled", ())))
    return _PATTERNS[key]


# Nhan moi truong co the la nhan DAU TIEN: 'stg.kappa.clinic.example.net' (khong co dau cham truoc).
ENV_LABEL = re.compile(r"(^|\.)(dev|stg)\.", re.I)

_CONFIG = Path(__file__).resolve().parents[2] / "config" / "webwright-hosts.json"


class ProdBlocked(Exception):
    """Host Production — cam tuyet doi."""


class HostNotAllowed(Exception):
    """Host la hoac thieu bien moi truong."""


def is_prod_host(host, config_path=None):
    h = (host or "").strip().lower()
    if not h:
        return False
    absolute, unless_labelled = _patterns(config_path)
    if any(rx.search(h) for rx in absolute):
        return True
    if ENV_LABEL.search(h):
        return False
    return any(rx.search(h) for rx in unless_labelled)


def load_allowlist(project, env, config_path=None):
    """Doc allowlist cua mot du an + moi truong tu config/webwright-hosts.json."""
    path = Path(config_path or os.environ.get("PAM_WW_HOSTS") or _CONFIG)
    data = json.loads(path.read_text(encoding="utf-8"))
    proj = data.get("projects", {}).get(project.lower())
    if proj is None:
        raise HostNotAllowed(
            "[MOI TRUONG] du an '%s' chua khai trong %s. Khai truoc, khong tu noi guard."
            % (project, path)
        )
    hosts = proj.get(env.lower())
    if hosts is None:
        raise HostNotAllowed(
            "[MOI TRUONG] du an '%s' chua khai moi truong '%s' trong %s (chi co: %s)."
            % (project, env, path, ", ".join(k for k in proj if k != "envguard"))
        )
    return [h.strip().lower() for h in hosts]


def classify_host(host, allowlist):
    h = (host or "").strip().lower()
    if is_prod_host(h):
        return PROD
    return ALLOWED if h in set(allowlist) else UNKNOWN


def host_of(url):
    """Lay hostname tu URL. Khong parse duoc => chuoi rong (se thanh UNKNOWN)."""
    try:
        from urllib.parse import urlsplit
        return (urlsplit(url).hostname or "").lower()
    except Exception:
        return ""


def require_url(name, raw, allowlist):
    """Kiem mot URL truoc khi dung. Tra ve URL nguyen van, hoac nem loi dung ca run."""
    raw = (raw or "").strip()
    if not raw:
        raise HostNotAllowed(
            "[MOI TRUONG] Thieu %s. Host la BAT BUOC, khong co mac dinh.\n"
            "  Chi dung DEV/STG da khai:\n%s"
            % (name, "\n".join("    - https://" + h for h in allowlist))
        )
    host = host_of(raw)
    if not host:
        raise HostNotAllowed('[MOI TRUONG] %s khong phai URL hop le: "%s"' % (name, raw))
    kind = classify_host(host, allowlist)
    if kind == PROD:
        raise ProdBlocked(
            '[CHAN PRODUCTION] %s="%s" tro host Production ("%s").\n'
            "  Luat: Production cam tuyet doi — khong goi API, khong chay script, khong test."
            % (name, raw, host)
        )
    if kind == UNKNOWN:
        raise HostNotAllowed(
            '[MOI TRUONG] %s="%s" tro host la ("%s") — chua khai trong config/webwright-hosts.json.\n'
            "  Neu la host DEV/STG hop le: khai vao envGuard.ts + webwright-hosts.json + README du an.\n"
            "  Khong tu noi guard de cho qua mot lan chay."
            % (name, raw, host)
        )
    return raw
