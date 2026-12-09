#!/usr/bin/env sh
# Smoke test a deployed TrioPlan instance: ./scripts/smoke_test.sh https://your-service.run.app
set -eu
BASE="${1:?usage: smoke_test.sh <base-url>}"
DATE=$(date -d "+30 days" +%F 2>/dev/null || date -v+30d +%F)
fail() { echo "FAIL: $1"; exit 1; }

curl -fsS "$BASE/api/health" | grep -q '"status":"ok"' || fail "health check"
echo "ok   health check"

curl -fsS "$BASE/" | grep -q 'TrioPlan' || fail "home page"
echo "ok   home page"

HEADERS=$(curl -fsS -D - -o /dev/null "$BASE/api/health")
for h in content-security-policy strict-transport-security x-content-type-options x-frame-options; do
  echo "$HEADERS" | grep -qi "^$h:" || fail "missing header $h"
done
echo "ok   security headers"

PLAN=$(curl -fsS -X POST "$BASE/api/plan" -H 'content-type: application/json' \
  -d "{\"event_type\":\"workshop\",\"event_date\":\"$DATE\",\"budget\":30000,\"guests\":40}")
echo "$PLAN" | grep -q '"verdict":"approved"\|"repairs"' || fail "plan request"
echo "ok   plan request"

CODE=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$BASE/api/plan" \
  -H 'content-type: application/json' -d '{"event_type":"rave","budget":-1}')
[ "$CODE" = "422" ] || fail "invalid input returned $CODE, expected 422"
echo "ok   invalid input rejected"

echo "All smoke tests passed."
