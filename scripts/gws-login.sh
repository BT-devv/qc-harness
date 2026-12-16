#!/bin/bash
# ==============================================================================
# gws-login.sh — dang nhap lai Google Workspace cho Pam, DU scope, mot lan.
#
# VI SAO CAN SCRIPT NAY:
#   `gws auth login --scopes ...` THAY tap scope dang luu chu khong cong them.
#   Mot lan login thieu scope se cuon di scope cua tich hop khac. Da xay ra 2 lan:
#     - giua 2026-10-29 va 2026-11-02: mat scope Chat -> sync AUTH loi 12/12 space
#     - 2026-11-03: login chi voi 3 scope Chat -> mat drive/spreadsheets/documents/...
#
# LUAT: agent KHONG BAO GIO tu chay `gws auth login`. Agent chi huong dan owner
#       chay script nay. Script IN lenh ra va CHO owner go `y` moi chay.
#
# Dung:
#   ./scripts/gws-login.sh            # in lenh, hoi y/N, roi login + kiem scope
#   ./scripts/gws-login.sh --check    # CHI kiem scope dang luu, khong login
#   ./scripts/gws-login.sh --print    # CHI in lenh, khong chay gi
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SCOPES_JSON="${ROOT}/config/google-workspace-scopes.json"
GWS_BIN="/opt/homebrew/bin/gws"
[ -x "${GWS_BIN}" ] || GWS_BIN="gws"

MODE="${1:-login}"

if [ ! -f "${SCOPES_JSON}" ]; then
    echo "LOI: khong thay ${SCOPES_JSON}" >&2
    exit 2
fi

read_json() { python3 -c "$1" "${SCOPES_JSON}"; }

PROJECT_ID="$(read_json '
import json,sys
print(json.load(open(sys.argv[1]))["expected_project_id"])')"
BACKEND="$(read_json '
import json,sys
print(json.load(open(sys.argv[1]))["expected_keyring_backend"])')"
SCOPES_CSV="$(read_json '
import json,sys
d=json.load(open(sys.argv[1]))
out=[]
for g in d["required"].values():
    out.extend(g["scopes"])
print(",".join(out))')"
SCOPE_COUNT="$(printf "%s" "${SCOPES_CSV}" | tr "," "\n" | grep -c .)"

export GOOGLE_WORKSPACE_PROJECT_ID="${PROJECT_ID}"
export GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND="${BACKEND}"

# -------- kiem scope dang luu --------
check_scopes() {
    local out
    if ! out="$("${GWS_BIN}" auth status 2>/dev/null)"; then
        echo "  KHONG chay duoc 'gws auth status'. Chua dang nhap?"
        return 1
    fi
    printf "%s" "${out}" | python3 -c '
import json,sys
status=json.load(sys.stdin)
spec=json.load(open(sys.argv[1]))
have=set(status.get("scopes") or [])
auto=set(spec.get("auto_added_by_cli") or [])
missing_by_group={}
required=[]
for name,g in spec["required"].items():
    required.extend(g["scopes"])
    gone=[s for s in g["scopes"] if s not in have]
    if gone:
        missing_by_group[name]=(gone, g.get("breaks_if_missing",""))
extra=sorted(s for s in have if s not in set(required)|auto|{"email","profile"})
print("  account        : %s" % status.get("user","?"))
print("  project_id     : %s" % status.get("project_id","?"))
print("  keyring_backend: %s" % status.get("keyring_backend","?"))
print("  token_valid    : %s" % status.get("token_valid"))
print("  scope da cap   : %d" % len(have))
print("  scope can      : %d" % len(required))
if missing_by_group:
    print("")
    print("  THIEU scope:")
    for name,(gone,why) in missing_by_group.items():
        print("    nhom %s — %s" % (name, why))
        for s in gone: print("      - %s" % s)
else:
    print("  -> DU scope can.")
if extra:
    print("")
    print("  Scope THUA (khong co trong config, khong phai do CLI tu them):")
    for s in extra: print("      + %s" % s)
    print("    Neu con dung thi them vao config/google-workspace-scopes.json,")
    print("    vi lan login sau theo config se cuon chung di.")
sys.exit(1 if missing_by_group else 0)
' "${SCOPES_JSON}"
}

LOGIN_CMD="${GWS_BIN} auth login --scopes '${SCOPES_CSV}'"

print_cmd() {
    echo "Lenh se chay (${SCOPE_COUNT} scope, doc tu config/google-workspace-scopes.json):"
    echo ""
    echo "  export GOOGLE_WORKSPACE_PROJECT_ID=\"${PROJECT_ID}\""
    echo "  export GOOGLE_WORKSPACE_CLI_KEYRING_BACKEND=\"${BACKEND}\""
    echo "  ${LOGIN_CMD}"
    echo ""
}

case "${MODE}" in
    --check)
        echo "=== Scope dang luu ==="
        check_scopes || exit 1
        exit 0
        ;;
    --print)
        print_cmd
        echo "(che do --print: khong chay gi)"
        exit 0
        ;;
    login) ;;
    *)
        echo "Dung: $0 [--check|--print]" >&2
        exit 2
        ;;
esac

echo "=== Scope dang luu TRUOC khi login ==="
check_scopes || true
echo ""
print_cmd
cat <<'WARN'
CANH BAO: lenh nay THAY tap scope dang luu, khong cong them.
Moi scope khong co trong danh sach tren se MAT sau khi chay.
Neu ban dang dung scope nao ngoai danh sach, huy bo (go bat ky ky tu khac 'y'),
them scope do vao config/google-workspace-scopes.json, roi chay lai.

WARN
printf "Chay lenh login tren? [y/N] "
read -r ANSWER
if [ "${ANSWER}" != "y" ]; then
    echo "Da HUY. Khong chay login, khong doi gi."
    exit 0
fi

echo ""
echo "=== Dang login (mo URL trong trinh duyet va duyet consent) ==="
"${GWS_BIN}" auth login --scopes "${SCOPES_CSV}"

echo ""
echo "=== Scope dang luu SAU khi login ==="
if check_scopes; then
    echo ""
    echo "OK. Buoc tiep theo — kiem sync, KHONG gui tin nao ra ngoai:"
    echo "  ${ROOT}/scripts/pam-sync.sh --force --sync-only"
    exit 0
else
    echo ""
    echo "VAN THIEU scope. Kiem lai config/google-workspace-scopes.json va consent."
    exit 1
fi
