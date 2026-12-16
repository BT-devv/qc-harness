#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

VENV_PYTHON="${WORKSPACE_ROOT}/.venv/bin/python3"
if [ ! -x "${VENV_PYTHON}" ]; then
    VENV_PYTHON="python3"
fi

exec "${VENV_PYTHON}" "${SCRIPT_DIR}/run-offline-tests.py" "$@"
