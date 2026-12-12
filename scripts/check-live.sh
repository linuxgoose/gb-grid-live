#!/usr/bin/env bash
# Check the deployed site: data is fresh, and nothing outside site/ is served.
#   scripts/check-live.sh https://grid.example.org
set -euo pipefail
url="${1%/}"
fail=0

status() { curl -s -o /dev/null -w '%{http_code}' --max-time 20 "$url$1"; }

for path in / /canada.html /api-docs.html /api/index.json; do
  code=$(status "$path")
  [ "$code" = 200 ] || { echo "::error::$path returned $code"; fail=1; }
done

# These must never be public. A 200 here means the web server's root is the repository, not site/.
for path in /.git/HEAD /.git/config /fetch_data.py /.github/workflows/deploy.yml; do
  code=$(status "$path")
  [ "$code" != 200 ] || { echo "::error::$path is publicly readable (HTTP 200). Only site/ should be published."; fail=1; }
done

check_age() { # path, max minutes, JSON field holding an ISO time
  local body age
  body=$(curl -sf --max-time 20 "$url$1") || { echo "::error::couldn't fetch $1"; fail=1; return; }
  # Pass the body on stdin: Linux caps a single argument at 128 KB and canada.json outgrows that.
  age=$(python3 -c '
import json, sys
from datetime import datetime, timezone
t = json.load(sys.stdin).get(sys.argv[1])
print(int((datetime.now(timezone.utc) - datetime.fromisoformat(t.replace("Z", "+00:00"))).total_seconds() // 60) if t else 99999)
' "$3" <<<"$body")
  if [ "$age" -gt "$2" ]; then
    echo "::error::$1 is $age minutes old (limit $2). Is the \"Update data and publish\" workflow running?"
    fail=1
  else
    echo "$1: $age minutes old"
  fi
}
check_age /data.json 30 generated_at
check_age /canada.json 60 generated_at

exit $fail
