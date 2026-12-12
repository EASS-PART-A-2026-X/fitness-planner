#!/usr/bin/env bash
# Check a running stack from outside: health, sign-up, and one AI draft that
# goes backend -> ai-service and back. Creates one throwaway account.
set -euo pipefail

backend="http://localhost:${BACKEND_PORT:-8000}"
frontend="http://localhost:${FRONTEND_PORT:-8501}"
request() { curl --fail --silent --show-error --max-time 100 "$@"; }

request "$backend/health" >/dev/null
request "$frontend/_stcore/health" >/dev/null

token="$(request -X POST "$backend/auth/register" \
  -H "Content-Type: application/json" \
  -d "{\"username\": \"smoke-$RANDOM$RANDOM\", \"password\": \"throwaway-$RANDOM$RANDOM\"}" |
  sed -n 's/.*"access_token": *"\([^"]*\)".*/\1/p')"
[ -n "$token" ] || { echo "FAIL: sign-up returned no token"; exit 1; }

draft="$(request -X POST "$backend/workouts/draft" \
  -H "Authorization: Bearer $token" -H "Content-Type: application/json" \
  -d '{"goal": "Build strength", "experience_level": "beginner", "frequency_per_week": 3, "minutes_per_session": 45}')"
case "$draft" in
  *'"exercises":[{'*) echo "Smoke test OK" ;;
  *) echo "FAIL: the draft has no exercises: $draft"; exit 1 ;;
esac
