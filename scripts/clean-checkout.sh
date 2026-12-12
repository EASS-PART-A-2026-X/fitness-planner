#!/usr/bin/env bash
# Do what a grader does, on a fresh clone of the current commit: start the stack
# with the documented settings, smoke-test it, and run every test suite.
#   scripts/clean-checkout.sh                     clone this folder
#   CLONE_FROM=origin scripts/clean-checkout.sh   clone GitHub, like a grader
# Ports taken? BACKEND_PORT=18000 FRONTEND_PORT=18501 scripts/clean-checkout.sh
set -euo pipefail

# Untracked personal files (an editor's folder) are only a warning.
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "FAIL: uncommitted changes. The grader cannot see them; commit first."
  git status --short
  exit 1
fi
untracked="$(git ls-files --others --exclude-standard)"
[ -z "$untracked" ] || printf 'WARNING: not in Git, so the grader will not get:\n%s\n' "$untracked"

sha="$(git rev-parse HEAD)"
echo "Testing commit $sha"
source="$(git rev-parse --show-toplevel)"
if [ "${CLONE_FROM:-}" = "origin" ]; then
  source="$(git remote get-url origin)"
fi
work="$(mktemp -d)"
project="clean-checkout-$$" # own name: own containers, own empty volume
export BACKEND_PORT="${BACKEND_PORT:-8000}" FRONTEND_PORT="${FRONTEND_PORT:-8501}"
trap 'rm -rf "$work"' EXIT

git clone --quiet "$source" "$work"
cd "$work"
git checkout --quiet --detach "$sha" || {
  echo "FAIL: $sha is not in $source. Push it first."
  exit 1
}
if [ -e .env ]; then
  echo "FAIL: .env is committed. Replace every key in it, then remove it."
  exit 1
fi
cp .env.example .env

cleanup() {
  status=$?
  if [ "$status" -ne 0 ]; then
    echo "FAILED (exit $status). Last log lines from each service:"
    docker compose -p "$project" logs --tail 80 || true
  fi
  docker compose -p "$project" down -v --rmi local
  cd /
  rm -rf "$work"
}
trap cleanup EXIT

docker compose -p "$project" up --build --wait --wait-timeout 300
bash scripts/smoke.sh
for service in ai-service backend frontend; do
  (cd "$service" && uv sync --locked --quiet && uv run pytest)
done
echo "Clean checkout OK: $sha"
