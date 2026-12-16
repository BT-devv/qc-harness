#!/bin/sh
# Turn on the repository's commit gate (.githooks/pre-commit): secret scan + private-data check.
set -e
cd "$(dirname "$0")/.."
git config core.hooksPath .githooks
echo "hooks enabled: $(git config core.hooksPath)"
echo "owner check: export QC_HARNESS_LEAK_DENYLIST=<private denylist kept outside this repo>"
