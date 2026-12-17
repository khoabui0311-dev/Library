#!/usr/bin/env bash
# Full regression: every pytest file under tests/ plus every Node test script.
# Usage: tools/run_tests.sh [extra pytest args]. Set CHROMIUM_PATH if Chromium is not at /usr/bin/chromium.
set -u
cd "$(dirname "$0")/.."
PYTHONPATH="$(find components examples -type d -not -name __pycache__ | paste -sd:)"
export PYTHONPATH PYTHONDONTWRITEBYTECODE=1
status=0
python -m pytest -q -p no:cacheprovider tests "$@" || status=1
for t in tests/*.mjs tests/*.cjs; do
  if node "$t" >/dev/null; then echo "node ok   $t"; else echo "node FAIL $t"; status=1; fi
done
exit $status
